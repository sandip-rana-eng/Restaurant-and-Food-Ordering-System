"""Admin back-office blueprint — dashboard, CRUD and management APIs."""
import re
from datetime import datetime, timedelta
from functools import wraps

from flask import (Blueprint, g, jsonify, redirect, render_template, request,
                   session, url_for)

from db import get_db, now, now_str

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

ORDER_FLOW = ["pending", "confirmed", "preparing", "ready", "out_for_delivery", "completed"]
ALL_STATUSES = ORDER_FLOW + ["cancelled"]
STATUS_LABELS = {
    "pending": "Received", "confirmed": "Confirmed", "preparing": "Preparing",
    "ready": "Ready", "out_for_delivery": "Out for delivery",
    "completed": "Completed", "cancelled": "Cancelled",
}


@admin_bp.before_request
def require_login():
    if request.endpoint in ("admin.login",):
        return None
    if not session.get("admin"):
        if request.path.startswith("/admin/api/"):
            return jsonify({"ok": False, "error": "Not logged in."}), 401
        nxt = request.path
        if request.query_string:
            nxt += "?" + request.query_string.decode()
        return redirect(url_for("admin.login", next=nxt))
    return None


def _today():
    return now().strftime("%Y-%m-%d")


# ---------------------------------------------------------------- auth


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        db = get_db()
        user = db.execute(
            "SELECT * FROM admins WHERE username=? AND password=?", (username, password)
        ).fetchone()
        if user:
            session["admin"] = user["username"]
            session["admin_name"] = user["name"] or user["username"]
            nxt = request.args.get("next") or url_for("admin.dashboard")
            if not nxt.startswith("/admin"):
                nxt = url_for("admin.dashboard")
            return redirect(nxt)
        error = "Invalid username or password."
    return render_template("admin/login.html", error=error)


@admin_bp.route("/logout")
def logout():
    session.pop("admin", None)
    session.pop("admin_name", None)
    return redirect(url_for("admin.login"))


# ---------------------------------------------------------------- dashboard


@admin_bp.route("/")
@admin_bp.route("/dashboard")
def dashboard():
    db = get_db()
    today = _today()
    q = db.execute
    stats = {
        "today_orders": q(
            "SELECT COUNT(*) c FROM orders WHERE substr(created_at,1,10)=? AND status!='cancelled'",
            (today,)).fetchone()["c"],
        "today_revenue": q(
            "SELECT COALESCE(SUM(total),0) s FROM orders WHERE substr(created_at,1,10)=? AND status!='cancelled'",
            (today,)).fetchone()["s"],
        "active_orders": q(
            "SELECT COUNT(*) c FROM orders WHERE status IN ('pending','confirmed','preparing','ready','out_for_delivery')"
        ).fetchone()["c"],
        "low_stock": q(
            "SELECT COUNT(*) c FROM inventory_items WHERE quantity <= reorder_level"
        ).fetchone()["c"],
        "today_reservations": q(
            "SELECT COUNT(*) c FROM reservations WHERE substr(reserved_at,1,10)=? AND status IN ('pending','confirmed','seated')",
            (today,)).fetchone()["c"],
        "tables_busy": q("SELECT COUNT(*) c FROM tables WHERE status!='available'").fetchone()["c"],
        "tables_total": q("SELECT COUNT(*) c FROM tables").fetchone()["c"],
        "pending_res": q("SELECT COUNT(*) c FROM reservations WHERE status='pending'").fetchone()["c"],
    }

    # last 7 days revenue
    base = now().date()
    chart = []
    for i in range(6, -1, -1):
        d = (base - timedelta(days=i)).isoformat()
        val = q(
            """SELECT COALESCE(SUM(total),0) s FROM orders
               WHERE substr(created_at,1,10)=? AND status!='cancelled'""",
            (d,)).fetchone()["s"]
        chart.append({
            "label": (base - timedelta(days=i)).strftime("%a"),
            "value": val,
            "pct": 0,
        })
    peak = max(c["value"] for c in chart) or 1
    for c in chart:
        c["pct"] = round(c["value"] * 100 / peak, 1)

    recent = q(
        """SELECT o.*, c.name AS customer_name,
                  (SELECT COUNT(*) FROM order_items oi WHERE oi.order_id=o.id) AS item_count
           FROM orders o JOIN customers c ON c.id=o.customer_id
           ORDER BY o.created_at DESC LIMIT 8""").fetchall()

    top_items = q(
        """SELECT oi.name, SUM(oi.quantity) qty FROM order_items oi
           JOIN orders o ON o.id=oi.order_id
           WHERE o.created_at >= ? AND o.status != 'cancelled'
           GROUP BY oi.name ORDER BY qty DESC LIMIT 5""",
        ((now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"),)).fetchall()

    low_stock = q(
        """SELECT * FROM inventory_items WHERE quantity <= reorder_level
           ORDER BY (quantity - reorder_level)""").fetchall()

    active_deliveries = q(
        """SELECT d.*, o.id AS order_id, o.total, c.name AS customer_name
           FROM deliveries d JOIN orders o ON o.id=d.order_id
           JOIN customers c ON c.id=o.customer_id
           WHERE d.status != 'delivered' ORDER BY d.assigned_at""").fetchall()

    return render_template(
        "admin/dashboard.html", stats=stats, chart=chart, recent=recent,
        top_items=top_items, low_stock=low_stock, active_deliveries=active_deliveries,
        status_labels=STATUS_LABELS)


# ---------------------------------------------------------------- orders


@admin_bp.route("/orders")
def orders():
    db = get_db()
    status = request.args.get("status", "")
    q = (request.args.get("q") or "").strip()
    sql = """SELECT o.*, c.name AS customer_name, c.phone,
                    (SELECT COUNT(*) FROM order_items oi WHERE oi.order_id=o.id) AS item_count
             FROM orders o JOIN customers c ON c.id=o.customer_id WHERE 1=1"""
    args = []
    if status in ALL_STATUSES:
        sql += " AND o.status = ?"
        args.append(status)
    if q:
        sql += " AND (CAST(o.id AS TEXT) LIKE ? OR c.name LIKE ? OR c.phone LIKE ?)"
        like = f"%{q}%"
        args += [like, like, like]
    sql += " ORDER BY o.created_at DESC LIMIT 300"
    rows = db.execute(sql, args).fetchall()
    counts = {r["status"]: r["c"] for r in db.execute(
        "SELECT status, COUNT(*) c FROM orders GROUP BY status").fetchall()}
    return render_template("admin/orders.html", orders=rows, status=status, q=q,
                           counts=counts, statuses=ALL_STATUSES,
                           status_labels=STATUS_LABELS)


@admin_bp.get("/order/<int:order_id>")
def order_detail(order_id):
    return render_template("admin/order_detail.html", order_id=order_id)


# ---------------------------------------------------------------- menu


@admin_bp.route("/menu")
def menu_admin():
    db = get_db()
    items = [dict(r) for r in db.execute(
        """SELECT m.*, c.name AS category FROM menu_items m
           JOIN categories c ON c.id=m.category_id
           ORDER BY c.sort_order, m.name""").fetchall()]
    categories = [dict(r) for r in db.execute(
        "SELECT * FROM categories ORDER BY sort_order").fetchall()]
    return render_template("admin/menu.html", items=items, categories=categories)


@admin_bp.post("/api/menu")
def api_menu_create():
    d = request.get_json(silent=True) or {}
    db = get_db()
    name = (d.get("name") or "").strip()
    try:
        price = float(d.get("price"))
        cat = int(d.get("category_id"))
        prep = int(d.get("prep_time_min") or 15)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid values."}), 400
    if len(name) < 2 or price <= 0:
        return jsonify({"ok": False, "error": "Name and a positive price are required."}), 400
    if not db.execute("SELECT 1 FROM categories WHERE id=?", (cat,)).fetchone():
        return jsonify({"ok": False, "error": "Invalid category."}), 400
    img = (d.get("image") or "").strip() or None
    cur = db.execute(
        """INSERT INTO menu_items (category_id, name, description, price, image, is_veg,
               is_available, is_featured, prep_time_min) VALUES (?,?,?,?,?,?,?,?,?)""",
        (cat, name, (d.get("description") or "").strip(), price, img,
         1 if d.get("is_veg") else 0, 1 if d.get("is_available", True) else 0,
         1 if d.get("is_featured") else 0, max(1, prep)),
    )
    db.commit()
    return jsonify({"ok": True, "id": cur.lastrowid})


@admin_bp.route("/api/menu/<int:item_id>", methods=["PUT", "DELETE"])
def api_menu_item(item_id):
    db = get_db()
    item = db.execute("SELECT * FROM menu_items WHERE id=?", (item_id,)).fetchone()
    if not item:
        return jsonify({"ok": False, "error": "Item not found."}), 404
    if request.method == "DELETE":
        used = db.execute("SELECT COUNT(*) c FROM order_items WHERE menu_item_id=?",
                          (item_id,)).fetchone()["c"]
        if used:
            db.execute("UPDATE menu_items SET is_available=0 WHERE id=?", (item_id,))
            db.commit()
            return jsonify({"ok": True, "archived": True,
                            "message": "Item has order history, so it was archived instead of deleted."})
        db.execute("DELETE FROM menu_items WHERE id=?", (item_id,))
        db.commit()
        return jsonify({"ok": True, "deleted": True})

    d = request.get_json(silent=True) or {}
    name = (d.get("name") or item["name"]).strip()
    try:
        price = float(d.get("price", item["price"]))
        cat = int(d.get("category_id", item["category_id"]))
        prep = int(d.get("prep_time_min", item["prep_time_min"]))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid values."}), 400
    if len(name) < 2 or price <= 0:
        return jsonify({"ok": False, "error": "Name and a positive price are required."}), 400
    # Partial updates must not wipe existing fields
    desc = d["description"].strip() if "description" in d else item["description"]
    image = (d["image"] or "").strip() if "image" in d else (item["image"] or "")
    is_veg = item["is_veg"] if "is_veg" not in d else (1 if d.get("is_veg") else 0)
    is_avail = item["is_available"] if "is_available" not in d else (1 if d.get("is_available") else 0)
    is_feat = item["is_featured"] if "is_featured" not in d else (1 if d.get("is_featured") else 0)
    db.execute(
        """UPDATE menu_items SET category_id=?, name=?, description=?, price=?, image=?,
               is_veg=?, is_available=?, is_featured=?, prep_time_min=? WHERE id=?""",
        (cat, name, desc, price, image or None,
         is_veg, is_avail, is_feat, max(1, prep), item_id),
    )
    db.commit()
    return jsonify({"ok": True})


@admin_bp.post("/api/menu/<int:item_id>/toggle")
def api_menu_toggle(item_id):
    db = get_db()
    item = db.execute("SELECT is_available FROM menu_items WHERE id=?", (item_id,)).fetchone()
    if not item:
        return jsonify({"ok": False, "error": "Item not found."}), 404
    db.execute("UPDATE menu_items SET is_available = 1 - is_available WHERE id=?", (item_id,))
    db.commit()
    row = db.execute("SELECT is_available FROM menu_items WHERE id=?", (item_id,)).fetchone()
    return jsonify({"ok": True, "is_available": row["is_available"]})


# ---------------------------------------------------------------- customers


@admin_bp.route("/customers")
def customers():
    db = get_db()
    q = (request.args.get("q") or "").strip()
    sql = """SELECT c.*,
                    COUNT(o.id) AS orders,
                    COALESCE(SUM(CASE WHEN o.status!='cancelled' THEN o.total END),0) AS spent,
                    MAX(o.created_at) AS last_order
             FROM customers c LEFT JOIN orders o ON o.customer_id=c.id WHERE 1=1"""
    args = []
    if q:
        sql += " AND (c.name LIKE ? OR c.phone LIKE ? OR c.email LIKE ?)"
        like = f"%{q}%"
        args += [like, like, like]
    sql += " GROUP BY c.id ORDER BY c.name"
    rows = db.execute(sql, args).fetchall()
    return render_template("admin/customers.html", customers=rows, q=q)


@admin_bp.get("/api/customers/<int:cust_id>")
def api_customer_detail(cust_id):
    db = get_db()
    c = db.execute("SELECT * FROM customers WHERE id=?", (cust_id,)).fetchone()
    if not c:
        return jsonify({"ok": False, "error": "Not found."}), 404
    orders = db.execute(
        """SELECT o.id, o.status, o.order_type, o.total, o.created_at,
                  (SELECT COUNT(*) FROM order_items oi WHERE oi.order_id=o.id) AS item_count
           FROM orders o WHERE o.customer_id=? ORDER BY o.created_at DESC LIMIT 20""",
        (cust_id,)).fetchall()
    res = db.execute(
        """SELECT r.*, t.number AS table_number FROM reservations r
           LEFT JOIN tables t ON t.id=r.table_id
           WHERE r.phone=? ORDER BY r.reserved_at DESC LIMIT 10""",
        (c["phone"],)).fetchall()
    return jsonify({"ok": True, "customer": dict(c),
                    "orders": [dict(o) for o in orders],
                    "reservations": [dict(r) for r in res],
                    "status_labels": STATUS_LABELS})


# ---------------------------------------------------------------- reservations


@admin_bp.route("/reservations")
def reservations():
    db = get_db()
    status = request.args.get("status", "")
    sql = """SELECT r.*, t.number AS table_number FROM reservations r
             LEFT JOIN tables t ON t.id=r.table_id WHERE 1=1"""
    args = []
    if status in ("pending", "confirmed", "seated", "cancelled", "completed"):
        sql += " AND r.status=?"
        args.append(status)
    sql += " ORDER BY r.reserved_at DESC LIMIT 300"
    rows = db.execute(sql, args).fetchall()
    counts = {r["status"]: r["c"] for r in db.execute(
        "SELECT status, COUNT(*) c FROM reservations GROUP BY status").fetchall()}
    tables = [dict(r) for r in db.execute("SELECT * FROM tables ORDER BY number").fetchall()]
    return render_template("admin/reservations.html", reservations=rows, status=status,
                           counts=counts, tables=tables)


@admin_bp.post("/api/reservations")
def api_admin_reservation_create():
    d = request.get_json(silent=True) or {}
    db = get_db()
    name = (d.get("name") or "").strip()
    phone = re.sub(r"\D", "", d.get("phone") or "")
    try:
        party = int(d.get("party_size"))
        table_id = int(d.get("table_id")) if d.get("table_id") else None
        when = datetime.strptime(f"{d.get('date','')} {d.get('time','')}", "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid date/time or party size."}), 400
    if len(name) < 2 or not re.match(r"^\d{10}$", phone):
        return jsonify({"ok": False, "error": "Name and a valid 10-digit phone are required."}), 400
    if table_id and not db.execute("SELECT 1 FROM tables WHERE id=?", (table_id,)).fetchone():
        return jsonify({"ok": False, "error": "Invalid table."}), 400
    cur = db.execute(
        """INSERT INTO reservations (name, phone, party_size, reserved_at, table_id, status, notes, created_at)
           VALUES (?,?,?,?,?, 'confirmed', ?, ?)""",
        (name, phone, party, when.strftime("%Y-%m-%d %H:%M:%S"), table_id,
         (d.get("notes") or "").strip()[:300], now_str()),
    )
    if table_id and when.date() == now().date():
        db.execute("UPDATE tables SET status='reserved' WHERE id=? AND status='available'",
                   (table_id,))
    db.commit()
    return jsonify({"ok": True, "id": cur.lastrowid})


@admin_bp.post("/api/reservations/<int:res_id>/status")
def api_reservation_status(res_id):
    d = request.get_json(silent=True) or {}
    status = d.get("status")
    if status not in ("pending", "confirmed", "seated", "completed", "cancelled"):
        return jsonify({"ok": False, "error": "Invalid status."}), 400
    db = get_db()
    res = db.execute("SELECT * FROM reservations WHERE id=?", (res_id,)).fetchone()
    if not res:
        return jsonify({"ok": False, "error": "Not found."}), 404
    db.execute("UPDATE reservations SET status=? WHERE id=?", (status, res_id))
    if res["table_id"]:
        if status in ("cancelled", "completed"):
            db.execute("UPDATE tables SET status='available' WHERE id=? AND status IN ('reserved','occupied')",
                       (res["table_id"],))
        elif status == "confirmed" and res["reserved_at"][:10] == now().strftime("%Y-%m-%d"):
            db.execute("UPDATE tables SET status='reserved' WHERE id=? AND status='available'",
                       (res["table_id"],))
        elif status == "seated":
            db.execute("UPDATE tables SET status='occupied' WHERE id=?", (res["table_id"],))
    db.commit()
    return jsonify({"ok": True, "status": status})


# ---------------------------------------------------------------- tables


@admin_bp.route("/tables")
def tables():
    db = get_db()
    tables = db.execute("SELECT * FROM tables ORDER BY number").fetchall()
    today = now().strftime("%Y-%m-%d")
    active = db.execute(
        """SELECT o.id, o.status, t.number, c.name FROM orders o
           JOIN tables t ON t.id=o.table_id JOIN customers c ON c.id=o.customer_id
           WHERE o.order_type='dine-in' AND o.status IN
             ('pending','confirmed','preparing','ready')""").fetchall()
    upcoming = db.execute(
        """SELECT r.*, t.number AS table_number FROM reservations r
           LEFT JOIN tables t ON t.id=r.table_id
           WHERE substr(r.reserved_at,1,10)=? AND r.status IN ('pending','confirmed')
           ORDER BY r.reserved_at""",
        (today,)).fetchall()
    return render_template("admin/tables.html", tables=tables, active=active,
                           upcoming=upcoming, now_time=now().strftime("%I:%M %p"))


@admin_bp.post("/api/tables")
def api_table_create():
    d = request.get_json(silent=True) or {}
    db = get_db()
    try:
        number = int(d.get("number"))
        seats = int(d.get("seats") or 4)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Number and seats must be numbers."}), 400
    if db.execute("SELECT 1 FROM tables WHERE number=?", (number,)).fetchone():
        return jsonify({"ok": False, "error": f"Table {number} already exists."}), 400
    cur = db.execute(
        "INSERT INTO tables (number, seats, zone, status) VALUES (?,?,?,'available')",
        (number, max(1, seats), (d.get("zone") or "Main Hall").strip()[:40]))
    db.commit()
    return jsonify({"ok": True, "id": cur.lastrowid})


@admin_bp.route("/api/tables/<int:table_id>", methods=["POST", "DELETE"])
def api_table_item(table_id):
    db = get_db()
    t = db.execute("SELECT * FROM tables WHERE id=?", (table_id,)).fetchone()
    if not t:
        return jsonify({"ok": False, "error": "Not found."}), 404
    if request.method == "DELETE":
        busy = db.execute(
            """SELECT COUNT(*) c FROM orders WHERE table_id=? AND status IN
               ('pending','confirmed','preparing','ready')""", (table_id,)).fetchone()["c"]
        if busy or t["status"] == "occupied":
            return jsonify({"ok": False,
                            "error": "Table has active orders — cannot delete."}), 400
        db.execute("DELETE FROM tables WHERE id=?", (table_id,))
        db.execute("UPDATE reservations SET table_id=NULL WHERE table_id=?", (table_id,))
        db.commit()
        return jsonify({"ok": True})
    d = request.get_json(silent=True) or {}
    if "status" in d:
        if d["status"] not in ("available", "reserved", "occupied"):
            return jsonify({"ok": False, "error": "Invalid status."}), 400
        db.execute("UPDATE tables SET status=? WHERE id=?", (d["status"], table_id))
    if "seats" in d:
        try:
            db.execute("UPDATE tables SET seats=? WHERE id=?",
                       (max(1, int(d["seats"])), table_id))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Seats must be a number."}), 400
    if "zone" in d:
        db.execute("UPDATE tables SET zone=? WHERE id=?",
                   ((d["zone"] or "").strip()[:40], table_id))
    db.commit()
    return jsonify({"ok": True})


# ---------------------------------------------------------------- deliveries


@admin_bp.route("/deliveries")
def deliveries():
    db = get_db()
    rows = db.execute(
        """SELECT d.*, o.id AS order_id, o.total, o.status AS order_status,
                  o.delivery_address, c.name AS customer_name, c.phone
           FROM deliveries d
           JOIN orders o ON o.id=d.order_id
           JOIN customers c ON c.id=o.customer_id
           ORDER BY CASE d.status WHEN 'assigned' THEN 0 WHEN 'picked_up' THEN 1 ELSE 2 END,
                    d.assigned_at DESC""").fetchall()
    ready_delivery = db.execute(
        """SELECT o.id, o.total, o.delivery_address, o.created_at, c.name, c.phone
           FROM orders o JOIN customers c ON c.id=o.customer_id
           WHERE o.order_type='delivery' AND o.status='ready'
           ORDER BY o.updated_at""").fetchall()
    drivers = ["Sourav Ghosh · 9830112244", "Imran Sheikh · 9874556611",
               "Ravi Kumar · 9903221155", "Amit Pal · 9163778822"]
    return render_template("admin/deliveries.html", deliveries=rows,
                           ready_delivery=ready_delivery, drivers=drivers,
                           status_labels=STATUS_LABELS)


@admin_bp.post("/api/deliveries/assign")
def api_delivery_assign():
    d = request.get_json(silent=True) or {}
    try:
        order_id = int(d.get("order_id"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Invalid order."}), 400
    driver = (d.get("driver") or "").strip()
    if not driver:
        return jsonify({"ok": False, "error": "Choose a driver."}), 400
    if " · " in driver:
        name, phone = [p.strip() for p in driver.split(" · ", 1)]
    else:
        name, phone = driver, ""
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order or order["order_type"] != "delivery":
        return jsonify({"ok": False, "error": "Order not found or not a delivery."}), 400
    if order["status"] not in ("ready", "out_for_delivery", "preparing", "confirmed"):
        return jsonify({"ok": False, "error": f"Order is {order['status']} and cannot be dispatched."}), 400
    existing = db.execute("SELECT id FROM deliveries WHERE order_id=?", (order_id,)).fetchone()
    ts = now_str()
    if existing:
        db.execute(
            "UPDATE deliveries SET driver_name=?, driver_phone=?, status='assigned', assigned_at=? WHERE order_id=?",
            (name, phone, ts, order_id))
    else:
        db.execute(
            "INSERT INTO deliveries (order_id, driver_name, driver_phone, status, assigned_at) VALUES (?,?,?,'assigned',?)",
            (order_id, name, phone, ts))
    if order["status"] != "out_for_delivery":
        db.execute("UPDATE orders SET status='out_for_delivery', updated_at=? WHERE id=?",
                   (ts, order_id))
    db.commit()
    return jsonify({"ok": True})


@admin_bp.post("/api/deliveries/<int:delivery_id>/status")
def api_delivery_status(delivery_id):
    d = request.get_json(silent=True) or {}
    status = d.get("status")
    if status not in ("assigned", "picked_up", "delivered"):
        return jsonify({"ok": False, "error": "Invalid status."}), 400
    db = get_db()
    row = db.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()
    if not row:
        return jsonify({"ok": False, "error": "Not found."}), 404
    ts = now_str()
    delivered_at = ts if status == "delivered" else None
    db.execute("UPDATE deliveries SET status=?, delivered_at=? WHERE id=?",
               (status, delivered_at, delivery_id))
    if status == "delivered":
        db.execute(
            """UPDATE orders SET status='completed', payment_status='paid', updated_at=?
               WHERE id=?""", (ts, row["order_id"]))
    else:
        db.execute("UPDATE orders SET status='out_for_delivery', updated_at=? WHERE id=?",
                   (ts, row["order_id"]))
    db.commit()
    return jsonify({"ok": True, "status": status})


# ---------------------------------------------------------------- inventory


@admin_bp.route("/inventory")
def inventory():
    db = get_db()
    rows = [dict(r) for r in db.execute(
        "SELECT * FROM inventory_items ORDER BY (quantity <= reorder_level) DESC, name"
    ).fetchall()]
    value = db.execute(
        "SELECT COALESCE(SUM(quantity*cost_per_unit),0) v FROM inventory_items"
    ).fetchone()["v"]
    low = sum(1 for r in rows if r["quantity"] <= r["reorder_level"])
    return render_template("admin/inventory.html", items=rows, value=value, low=low)


@admin_bp.post("/api/inventory")
def api_inventory_create():
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or "").strip()
    unit = (d.get("unit") or "unit").strip()[:15]
    try:
        qty = float(d.get("quantity"))
        reorder = float(d.get("reorder_level"))
        cost = float(d.get("cost_per_unit"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Numeric fields required."}), 400
    if not name:
        return jsonify({"ok": False, "error": "Name is required."}), 400
    db = get_db()
    cur = db.execute(
        """INSERT INTO inventory_items (name, unit, quantity, reorder_level, cost_per_unit, supplier)
           VALUES (?,?,?,?,?,?)""",
        (name, unit, max(0, qty), max(0, reorder), max(0, cost),
         (d.get("supplier") or "").strip()[:80]))
    db.commit()
    return jsonify({"ok": True, "id": cur.lastrowid})


@admin_bp.route("/api/inventory/<int:item_id>", methods=["PUT", "DELETE"])
def api_inventory_item(item_id):
    db = get_db()
    row = db.execute("SELECT * FROM inventory_items WHERE id=?", (item_id,)).fetchone()
    if not row:
        return jsonify({"ok": False, "error": "Not found."}), 404
    if request.method == "DELETE":
        db.execute("DELETE FROM inventory_items WHERE id=?", (item_id,))
        db.commit()
        return jsonify({"ok": True})
    d = request.get_json(silent=True) or {}
    try:
        qty = float(d.get("quantity", row["quantity"]))
        reorder = float(d.get("reorder_level", row["reorder_level"]))
        cost = float(d.get("cost_per_unit", row["cost_per_unit"]))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Numeric fields required."}), 400
    db.execute(
        """UPDATE inventory_items SET name=?, unit=?, quantity=?, reorder_level=?,
               cost_per_unit=?, supplier=? WHERE id=?""",
        ((d.get("name") or row["name"]).strip(),
         (d.get("unit") or row["unit"]).strip()[:15],
         max(0, qty), max(0, reorder), max(0, cost),
         (d.get("supplier") if d.get("supplier") is not None else row["supplier"] or "").strip()[:80],
         item_id))
    db.commit()
    return jsonify({"ok": True})


@admin_bp.post("/api/inventory/<int:item_id>/restock")
def api_inventory_restock(item_id):
    d = request.get_json(silent=True) or {}
    try:
        amount = float(d.get("amount"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Amount required."}), 400
    if amount <= 0 or amount > 100000:
        return jsonify({"ok": False, "error": "Enter a positive amount."}), 400
    db = get_db()
    row = db.execute("SELECT * FROM inventory_items WHERE id=?", (item_id,)).fetchone()
    if not row:
        return jsonify({"ok": False, "error": "Not found."}), 404
    db.execute("UPDATE inventory_items SET quantity = quantity + ? WHERE id=?",
               (amount, item_id))
    db.commit()
    new = db.execute("SELECT quantity FROM inventory_items WHERE id=?", (item_id,)).fetchone()
    return jsonify({"ok": True, "quantity": new["quantity"]})


# ---------------------------------------------------------------- order status APIs


@admin_bp.get("/api/orders/<int:order_id>")
def api_order_detail(order_id):
    db = get_db()
    o = db.execute(
        """SELECT o.*, c.name AS customer_name, c.phone, c.email, t.number AS table_number
           FROM orders o JOIN customers c ON c.id=o.customer_id
           LEFT JOIN tables t ON t.id=o.table_id WHERE o.id=?""",
        (order_id,)).fetchone()
    if not o:
        return jsonify({"ok": False, "error": "Not found."}), 404
    items = db.execute("SELECT * FROM order_items WHERE order_id=?", (order_id,)).fetchall()
    delivery = db.execute("SELECT * FROM deliveries WHERE order_id=?", (order_id,)).fetchone()
    return jsonify({"ok": True, "order": dict(o), "items": [dict(i) for i in items],
                    "delivery": dict(delivery) if delivery else None,
                    "status_labels": STATUS_LABELS})


@admin_bp.post("/api/orders/<int:order_id>/status")
def api_order_status(order_id):
    d = request.get_json(silent=True) or {}
    status = d.get("status")
    if status not in ALL_STATUSES:
        return jsonify({"ok": False, "error": "Invalid status."}), 400
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        return jsonify({"ok": False, "error": "Not found."}), 404
    ts = now_str()
    db.execute("UPDATE orders SET status=?, updated_at=? WHERE id=?", (status, ts, order_id))

    if status == "out_for_delivery" and order["order_type"] == "delivery":
        exists = db.execute("SELECT 1 FROM deliveries WHERE order_id=?", (order_id,)).fetchone()
        if not exists:
            db.execute(
                """INSERT INTO deliveries (order_id, driver_name, driver_phone, status, assigned_at)
                   VALUES (?,?,?, 'assigned', ?)""",
                (order_id, "Unassigned", "", ts))
    if status == "completed":
        db.execute("UPDATE orders SET payment_status='paid' WHERE id=?", (order_id,))
        db.execute(
            """UPDATE deliveries SET status='delivered', delivered_at=?
               WHERE order_id=? AND status!='delivered'""", (ts, order_id))
    if status == "cancelled":
        if order["payment_status"] == "paid":
            pass  # keep record of paid state
        exists = db.execute("SELECT 1 FROM deliveries WHERE order_id=?", (order_id,)).fetchone()
        if exists:
            db.execute("UPDATE deliveries SET status='delivered', delivered_at=? WHERE order_id=? AND status!='delivered'",
                       (ts, order_id))
    if status in ("completed", "cancelled") and order["table_id"]:
        db.execute("UPDATE tables SET status='available' WHERE id=? AND status='occupied'",
                   (order["table_id"],))
    db.commit()
    return jsonify({"ok": True, "status": status, "updated_at": ts,
                    "label": STATUS_LABELS.get(status, status)})


@admin_bp.post("/api/orders/<int:order_id>/payment")
def api_order_payment(order_id):
    d = request.get_json(silent=True) or {}
    pay = d.get("payment_status")
    if pay not in ("paid", "unpaid"):
        return jsonify({"ok": False, "error": "Invalid payment status."}), 400
    db = get_db()
    order = db.execute("SELECT id FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        return jsonify({"ok": False, "error": "Not found."}), 404
    db.execute("UPDATE orders SET payment_status=?, updated_at=? WHERE id=?",
               (pay, now_str(), order_id))
    db.commit()
    return jsonify({"ok": True, "payment_status": pay})


# ---------------------------------------------------------------- reports


@admin_bp.route("/reports")
def reports():
    db = get_db()
    q = db.execute
    base = now().date()

    # 14-day revenue chart
    chart = []
    for i in range(13, -1, -1):
        d = (base - timedelta(days=i)).isoformat()
        val = q("""SELECT COALESCE(SUM(total),0) s FROM orders
                   WHERE substr(created_at,1,10)=? AND status!='cancelled'""",
                (d,)).fetchone()["s"]
        cnt = q("""SELECT COUNT(*) c FROM orders
                   WHERE substr(created_at,1,10)=? AND status!='cancelled'""",
                (d,)).fetchone()["c"]
        chart.append({"label": (base - timedelta(days=i)).strftime("%d"),
                      "dow": (base - timedelta(days=i)).strftime("%a"),
                      "value": val, "orders": cnt, "pct": 0})
    peak = max(c["value"] for c in chart) or 1
    for c in chart:
        c["pct"] = round(c["value"] * 100 / peak, 1)

    since30 = (now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    rev30 = q("""SELECT COALESCE(SUM(total),0) s FROM orders
                 WHERE created_at>=? AND status!='cancelled'""", (since30,)).fetchone()["s"]
    ord30 = q("""SELECT COUNT(*) c FROM orders
                 WHERE created_at>=? AND status!='cancelled'""", (since30,)).fetchone()["c"]
    cust30 = q("""SELECT COUNT(DISTINCT customer_id) c FROM orders
                  WHERE created_at>=?""", (since30,)).fetchone()["c"]
    aov = round(rev30 / ord30, 2) if ord30 else 0

    top_items = q(
        """SELECT oi.name, SUM(oi.quantity) qty, SUM(oi.quantity*oi.price) revenue
           FROM order_items oi JOIN orders o ON o.id=oi.order_id
           WHERE o.created_at>=? AND o.status!='cancelled'
           GROUP BY oi.name ORDER BY qty DESC LIMIT 10""", (since30,)).fetchall()
    top_peak = max((t["qty"] for t in top_items), default=1) or 1
    top_items = [dict(t, pct=round(t["qty"] * 100 / top_peak, 1)) for t in top_items]

    status_rows = q(
        """SELECT status, COUNT(*) c FROM orders WHERE created_at>=?
           GROUP BY status""", (since30,)).fetchall()
    status_total = sum(r["c"] for r in status_rows) or 1
    status_split = [{"status": r["status"], "label": STATUS_LABELS.get(r["status"], r["status"]),
                     "count": r["c"], "pct": round(r["c"] * 100 / status_total, 1)}
                    for r in status_rows]
    order_worth = {"delivery": "🛵", "pickup": "🥡", "dine-in": "🍽️"}
    type_rows = q(
        """SELECT order_type, COUNT(*) c, COALESCE(SUM(total),0) s FROM orders
           WHERE created_at>=? AND status!='cancelled' GROUP BY order_type""",
        (since30,)).fetchall()
    type_total = sum(r["c"] for r in type_rows) or 1
    type_split = [{"type": r["order_type"], "count": r["c"], "revenue": r["s"],
                   "pct": round(r["c"] * 100 / type_total, 1),
                   "icon": order_worth.get(r["order_type"], "📦")} for r in type_rows]

    cat_rows = q(
        """SELECT c.name, SUM(oi.quantity*oi.price) revenue FROM order_items oi
           JOIN orders o ON o.id=oi.order_id
           JOIN menu_items m ON m.id=oi.menu_item_id
           JOIN categories c ON c.id=m.category_id
           WHERE o.created_at>=? AND o.status!='cancelled'
           GROUP BY c.name ORDER BY revenue DESC""", (since30,)).fetchall()
    cat_total = sum(r["revenue"] for r in cat_rows) or 1
    cat_split = [{"name": r["name"], "revenue": r["revenue"],
                  "pct": round(r["revenue"] * 100 / cat_total, 1)} for r in cat_rows]

    peak_hours = q(
        """SELECT substr(created_at,12,2) hour, COUNT(*) c FROM orders
           WHERE created_at>=? AND status!='cancelled'
           GROUP BY hour ORDER BY c DESC LIMIT 5""", (since30,)).fetchall()
    peak_total = max((h["c"] for h in peak_hours), default=1) or 1
    peak_hours = [dict(h, pct=round(h["c"] * 100 / peak_total, 1),
                       label=f"{int(h['hour']) % 12 or 12}{' AM' if int(h['hour']) < 12 else ' PM'}")
                  for h in peak_hours]

    top_custs = q(
        """SELECT c.name, c.phone, COUNT(o.id) orders, SUM(o.total) spent
           FROM orders o JOIN customers c ON c.id=o.customer_id
           WHERE o.created_at>=? AND o.status!='cancelled'
           GROUP BY c.id ORDER BY spent DESC LIMIT 5""", (since30,)).fetchall()

    kpis = {"revenue": rev30, "orders": ord30, "aov": aov, "customers": cust30,
            "top_item": top_items[0]["name"] if top_items else "—",
            "top_qty": top_items[0]["qty"] if top_items else 0}
    return render_template("admin/reports.html", chart=chart, kpis=kpis,
                           top_items=top_items, status_split=status_split,
                           type_split=type_split, cat_split=cat_split,
                           peak_hours=peak_hours, top_custs=top_custs,
                           status_labels=STATUS_LABELS)