"""The Saffron Table — restaurant & food ordering platform (Flask + SQLite)."""
import re
from datetime import datetime, timedelta

from flask import (Flask, abort, g, jsonify, redirect, render_template,
                   request, session, url_for)

from admin import admin_bp
from db import close_db, get_db, init_db, now, now_str, seed_if_empty

app = Flask(__name__)
app.secret_key = "saffron-table-secret-key-2026"
app.register_blueprint(admin_bp)
app.teardown_appcontext(close_db)

TAX_RATE = 0.05
DELIVERY_FEE = 40.0

ORDER_FLOW = ["pending", "confirmed", "preparing", "ready", "out_for_delivery", "completed"]
STATUS_LABELS = {
    "pending": "Received",
    "confirmed": "Confirmed",
    "preparing": "Preparing",
    "ready": "Ready",
    "out_for_delivery": "Out for delivery",
    "completed": "Completed",
    "cancelled": "Cancelled",
}
CATEGORY_EMOJI = {
    "Starters": "🍢", "Main Course": "🍛", "Breads & Rice": "🍚",
    "Beverages": "🥤", "Desserts": "🍮",
}

# ---------------------------------------------------------------- helpers


def _indian(digits: str) -> str:
    if len(digits) <= 3:
        return digits
    last3 = digits[-3:]
    rest = digits[:-3]
    pairs = ",".join(rest[i:i + 2] for i in range(0, len(rest), 2))
    return pairs + "," + last3


def fmt_money(v) -> str:
    v = float(v or 0)
    if abs(v - round(v)) < 0.005:
        return "₹" + _indian(str(int(round(v))))
    intpart, dec = f"{v:.2f}".split(".")
    return "₹" + _indian(intpart) + "." + dec


app.jinja_env.globals["money"] = fmt_money
app.jinja_env.globals["STATUS_LABELS"] = STATUS_LABELS
app.jinja_env.globals["CATEGORY_EMOJI"] = CATEGORY_EMOJI
app.jinja_env.globals["year"] = now().year


@app.template_filter("dt")
def dt_filter(value, fmt="%d %b, %I:%M %p"):
    if not value:
        return ""
    try:
        d = datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return str(value)
    return d.strftime(fmt).replace(" 0", " ").lstrip("0")


@app.template_filter("dayfmt")
def dayfmt(value, fmt="%a, %d %b %Y"):
    if not value:
        return ""
    try:
        d = datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return str(value)
    return d.strftime(fmt).replace(" 0", " ").lstrip("0")


def timeline_steps(order_type: str, status: str):
    keys = ["pending", "confirmed", "preparing", "ready"]
    labels = ["Received", "Confirmed", "Preparing", "Ready"]
    if order_type == "delivery":
        keys.append("out_for_delivery")
        labels.append("Out for delivery")
    keys.append("completed")
    labels.append("Completed")
    try:
        idx = keys.index(status)
    except ValueError:
        idx = -1
    steps = []
    for i, (k, l) in enumerate(zip(keys, labels)):
        if status == "cancelled":
            state = "todo"
        elif i < idx:
            state = "done"
        elif i == idx:
            state = "current"
        else:
            state = "todo"
        steps.append({"key": k, "label": l, "state": state})
    return steps


def valid_phone(p) -> bool:
    return bool(re.sub(r"\D", "", p or "") and re.match(r"^\d{10}$", re.sub(r"\D", "", p)))


# ---------------------------------------------------------------- pages


@app.route("/")
def index():
    db = get_db()
    featured = db.execute(
        """SELECT m.*, c.name AS category FROM menu_items m
           JOIN categories c ON c.id = m.category_id
           WHERE m.is_featured = 1 AND m.is_available = 1"""
    ).fetchall()
    categories = db.execute(
        """SELECT c.*, COUNT(m.id) AS items FROM categories c
           LEFT JOIN menu_items m ON m.category_id = c.id AND m.is_available = 1
           GROUP BY c.id ORDER BY c.sort_order"""
    ).fetchall()
    stats = {
        "dishes": db.execute("SELECT COUNT(*) c FROM menu_items WHERE is_available=1").fetchone()["c"],
        "orders": db.execute("SELECT COUNT(*) c FROM orders WHERE status='completed'").fetchone()["c"],
        "customers": db.execute("SELECT COUNT(*) c FROM customers").fetchone()["c"],
    }
    return render_template("index.html", featured=featured, categories=categories, stats=stats)


@app.route("/menu")
def menu():
    db = get_db()
    items = db.execute(
        """SELECT m.*, c.name AS category FROM menu_items m
           JOIN categories c ON c.id = m.category_id
           WHERE m.is_available = 1 ORDER BY c.sort_order, m.name"""
    ).fetchall()
    categories = db.execute("SELECT * FROM categories ORDER BY sort_order").fetchall()
    return render_template("menu.html", items=items, categories=categories)


@app.route("/checkout")
def checkout():
    return render_template("checkout.html")


@app.route("/order/<int:order_id>")
def order_tracking(order_id):
    db = get_db()
    order = db.execute(
        """SELECT o.*, c.name AS customer_name, c.phone, t.number AS table_number
           FROM orders o JOIN customers c ON c.id = o.customer_id
           LEFT JOIN tables t ON t.id = o.table_id WHERE o.id = ?""",
        (order_id,),
    ).fetchone()
    if not order:
        abort(404)
    items = db.execute(
        "SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (order_id,)
    ).fetchall()
    steps = timeline_steps(order["order_type"], order["status"])
    return render_template("tracking.html", order=order, items=items, steps=steps)


@app.route("/track")
def track():
    return render_template("track.html")


@app.route("/reservations")
def reservations_page():
    return render_template("reservations.html")


# ---------------------------------------------------------------- public APIs


@app.get("/api/menu")
def api_menu():
    db = get_db()
    rows = db.execute(
        """SELECT m.*, c.name AS category FROM menu_items m
           JOIN categories c ON c.id = m.category_id WHERE m.is_available = 1"""
    ).fetchall()
    return jsonify({"ok": True, "items": [dict(r) for r in rows]})


@app.get("/api/tables/available")
def api_tables_available():
    db = get_db()
    rows = db.execute(
        "SELECT id, number, seats, zone FROM tables WHERE status='available' ORDER BY number"
    ).fetchall()
    return jsonify({"ok": True, "tables": [dict(r) for r in rows]})


@app.post("/api/orders")
def api_create_order():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    phone = re.sub(r"\D", "", data.get("phone") or "")
    email = (data.get("email") or "").strip()
    otype = data.get("order_type")
    address = (data.get("address") or "").strip()
    notes = (data.get("notes") or "").strip()[:500]
    method = data.get("payment_method", "cash")
    table_id = data.get("table_id")
    cart = data.get("cart") or []

    if len(name) < 2:
        return jsonify({"ok": False, "error": "Please enter your name."}), 400
    if not re.match(r"^\d{10}$", phone):
        return jsonify({"ok": False, "error": "Please enter a valid 10-digit mobile number."}), 400
    if otype not in ("delivery", "pickup", "dine-in"):
        return jsonify({"ok": False, "error": "Choose an order type."}), 400
    if method not in ("cash", "card", "upi"):
        method = "cash"
    if otype == "delivery" and len(address) < 8:
        return jsonify({"ok": False, "error": "Please enter a delivery address."}), 400
    if not cart:
        return jsonify({"ok": False, "error": "Your cart is empty."}), 400

    db = get_db()
    table = None
    if otype == "dine-in":
        if not table_id:
            return jsonify({"ok": False, "error": "Please choose a table."}), 400
        table = db.execute("SELECT * FROM tables WHERE id=?", (table_id,)).fetchone()
        if not table:
            return jsonify({"ok": False, "error": "Invalid table."}), 400
        if table["status"] != "available":
            return jsonify({"ok": False, "error": f"Table {table['number']} is not available right now."}), 400

    # Build order lines from DB prices (never trust client prices)
    lines, subtotal = [], 0.0
    for line in cart:
        try:
            mid = int(line.get("id"))
            qty = int(line.get("qty"))
        except (TypeError, ValueError, AttributeError):
            return jsonify({"ok": False, "error": "Invalid cart item."}), 400
        if qty < 1 or qty > 20:
            return jsonify({"ok": False, "error": "Quantity must be between 1 and 20."}), 400
        item = db.execute(
            """SELECT m.*, c.name AS category FROM menu_items m
               JOIN categories c ON c.id = m.category_id WHERE m.id = ?""",
            (mid,),
        ).fetchone()
        if not item or not item["is_available"]:
            return jsonify({"ok": False, "error": "An item in your cart is no longer available."}), 400
        lines.append((item, qty))
        subtotal += item["price"] * qty

    subtotal = round(subtotal, 2)
    tax = round(subtotal * TAX_RATE, 2)
    fee = DELIVERY_FEE if otype == "delivery" else 0.0
    total = round(subtotal + tax + fee, 2)

    # Upsert customer by phone
    cust = db.execute("SELECT * FROM customers WHERE phone=?", (phone,)).fetchone()
    ts = now_str()
    if cust:
        db.execute(
            "UPDATE customers SET name=?, email=CASE WHEN ? != '' THEN ? ELSE email END,"
            " address=CASE WHEN ? != '' THEN ? ELSE address END WHERE id=?",
            (name, email, email, address, address, cust["id"]),
        )
        cust_id = cust["id"]
    else:
        cur = db.execute(
            "INSERT INTO customers (name, phone, email, address, created_at) VALUES (?,?,?,?,?)",
            (name, phone, email, address, ts),
        )
        cust_id = cur.lastrowid

    cur = db.execute(
        """INSERT INTO orders (customer_id, order_type, table_id, status, payment_method, payment_status,
               subtotal, tax, delivery_fee, total, delivery_address, notes, created_at, updated_at)
           VALUES (?,?,?,?,?,'unpaid',?,?,?,?,?,?,?,?)""",
        (cust_id, otype, table["id"] if table else None, "pending", method,
         subtotal, tax, fee, total, address, notes, ts, ts),
    )
    order_id = cur.lastrowid
    for item, qty in lines:
        db.execute(
            "INSERT INTO order_items (order_id, menu_item_id, name, price, quantity) VALUES (?,?,?,?,?)",
            (order_id, item["id"], item["name"], item["price"], qty),
        )
    if table:
        db.execute("UPDATE tables SET status='occupied' WHERE id=?", (table["id"],))
    db.commit()
    return jsonify({"ok": True, "order_id": order_id, "total": total})


@app.get("/api/orders/<int:order_id>")
def api_order(order_id):
    db = get_db()
    order = db.execute(
        """SELECT o.*, c.name AS customer_name, c.phone FROM orders o
           JOIN customers c ON c.id = o.customer_id WHERE o.id = ?""",
        (order_id,),
    ).fetchone()
    if not order:
        return jsonify({"ok": False, "error": "Order not found"}), 404
    items = db.execute(
        "SELECT name, price, quantity FROM order_items WHERE order_id=?", (order_id,)
    ).fetchall()
    return jsonify({
        "ok": True,
        "id": order["id"],
        "status": order["status"],
        "status_label": STATUS_LABELS.get(order["status"], order["status"]),
        "payment_status": order["payment_status"],
        "updated_at": order["updated_at"],
        "steps": timeline_steps(order["order_type"], order["status"]),
        "items": [dict(i) for i in items],
    })


@app.get("/api/orders/lookup")
def api_orders_lookup():
    phone = re.sub(r"\D", "", request.args.get("phone", ""))
    if not re.match(r"^\d{10}$", phone):
        return jsonify({"ok": False, "error": "Enter a valid 10-digit mobile number."}), 400
    db = get_db()
    rows = db.execute(
        """SELECT o.id, o.status, o.order_type, o.total, o.created_at, c.name
           FROM orders o JOIN customers c ON c.id = o.customer_id
           WHERE c.phone = ? ORDER BY o.created_at DESC LIMIT 8""",
        (phone,),
    ).fetchall()
    return jsonify({"ok": True, "orders": [dict(r) for r in rows]})


@app.post("/api/reservations")
def api_create_reservation():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    phone = re.sub(r"\D", "", data.get("phone") or "")
    try:
        party = int(data.get("party_size"))
    except (TypeError, ValueError):
        party = 0
    date = data.get("date") or ""
    time = data.get("time") or ""
    notes = (data.get("notes") or "").strip()[:300]

    if len(name) < 2:
        return jsonify({"ok": False, "error": "Please enter your name."}), 400
    if not re.match(r"^\d{10}$", phone):
        return jsonify({"ok": False, "error": "Please enter a valid 10-digit mobile number."}), 400
    if party < 1 or party > 20:
        return jsonify({"ok": False, "error": "Party size must be between 1 and 20."}), 400
    try:
        when = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M")
    except ValueError:
        return jsonify({"ok": False, "error": "Please choose a valid date and time."}), 400
    if when < now().replace(tzinfo=None, second=0, microsecond=0):
        return jsonify({"ok": False, "error": "Reservation time must be in the future."}), 400

    db = get_db()
    ts = now_str()
    table_id = None
    fit = db.execute(
        "SELECT id FROM tables WHERE seats >= ? AND status = 'available' ORDER BY seats LIMIT 1",
        (party,),
    ).fetchone()
    if fit:
        table_id = fit["id"]
        if when.date() == now().date():
            db.execute("UPDATE tables SET status='reserved' WHERE id=?", (table_id,))

    cur = db.execute(
        """INSERT INTO reservations (name, phone, party_size, reserved_at, table_id, status, notes, created_at)
           VALUES (?,?,?,? ,?, 'pending', ?, ?)""",
        (name, phone, party, when.strftime("%Y-%m-%d %H:%M:%S"), table_id, notes, ts),
    )
    db.commit()
    res_id = cur.lastrowid
    table_no = None
    if table_id:
        table_no = db.execute("SELECT number FROM tables WHERE id=?", (table_id,)).fetchone()["number"]
    return jsonify({"ok": True, "id": res_id, "table_number": table_no})


@app.get("/api/reservations/lookup")
def api_reservations_lookup():
    phone = re.sub(r"\D", "", request.args.get("phone", ""))
    if not re.match(r"^\d{10}$", phone):
        return jsonify({"ok": False, "error": "Enter a valid 10-digit mobile number."}), 400
    db = get_db()
    rows = db.execute(
        """SELECT r.*, t.number AS table_number FROM reservations r
           LEFT JOIN tables t ON t.id = r.table_id
           WHERE r.phone = ? ORDER BY r.reserved_at DESC LIMIT 8""",
        (phone,),
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["when_h"] = datetime.strptime(r["reserved_at"][:19], "%Y-%m-%d %H:%M:%S").strftime("%a, %d %b · %I:%M %p").replace(" 0", " ").lstrip("0")
        out.append(d)
    return jsonify({"ok": True, "reservations": out})


# ---------------------------------------------------------------- errors


@app.errorhandler(404)
def not_found(_e):
    return render_template("404.html"), 404


with app.app_context():
    init_db()
    seed_if_empty()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)