"""Database layer for The Saffron Table — schema, connection helpers, seed data."""
import os
import random
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from flask import g

TZ = ZoneInfo("Asia/Kolkata")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "restaurant.db")


def now():
    return datetime.now(TZ)


def now_str():
    return now().strftime("%Y-%m-%d %H:%M:%S")


SCHEMA = """
CREATE TABLE IF NOT EXISTS admins (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  password TEXT NOT NULL,
  name TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  sort_order INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS menu_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  category_id INTEGER NOT NULL REFERENCES categories(id),
  name TEXT NOT NULL,
  description TEXT DEFAULT '',
  price REAL NOT NULL,
  image TEXT,
  is_veg INTEGER NOT NULL DEFAULT 1,
  is_available INTEGER NOT NULL DEFAULT 1,
  is_featured INTEGER NOT NULL DEFAULT 0,
  prep_time_min INTEGER NOT NULL DEFAULT 15
);

CREATE TABLE IF NOT EXISTS customers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  phone TEXT NOT NULL,
  email TEXT DEFAULT '',
  address TEXT DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tables (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  number INTEGER NOT NULL UNIQUE,
  seats INTEGER NOT NULL DEFAULT 4,
  zone TEXT DEFAULT 'Main Hall',
  status TEXT NOT NULL DEFAULT 'available'
);

CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  customer_id INTEGER NOT NULL REFERENCES customers(id),
  order_type TEXT NOT NULL DEFAULT 'delivery',
  table_id INTEGER REFERENCES tables(id),
  status TEXT NOT NULL DEFAULT 'pending',
  payment_method TEXT NOT NULL DEFAULT 'cash',
  payment_status TEXT NOT NULL DEFAULT 'unpaid',
  subtotal REAL NOT NULL,
  tax REAL NOT NULL DEFAULT 0,
  delivery_fee REAL NOT NULL DEFAULT 0,
  total REAL NOT NULL,
  delivery_address TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  menu_item_id INTEGER REFERENCES menu_items(id),
  name TEXT NOT NULL,
  price REAL NOT NULL,
  quantity INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS reservations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  phone TEXT NOT NULL,
  party_size INTEGER NOT NULL,
  reserved_at TEXT NOT NULL,
  table_id INTEGER REFERENCES tables(id),
  status TEXT NOT NULL DEFAULT 'pending',
  notes TEXT DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  unit TEXT NOT NULL,
  quantity REAL NOT NULL,
  reorder_level REAL NOT NULL,
  cost_per_unit REAL NOT NULL,
  supplier TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS deliveries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL UNIQUE REFERENCES orders(id),
  driver_name TEXT DEFAULT '',
  driver_phone TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'assigned',
  assigned_at TEXT,
  delivered_at TEXT
);
"""

CATEGORIES = [
    ("Starters", 1),
    ("Main Course", 2),
    ("Breads & Rice", 3),
    ("Beverages", 4),
    ("Desserts", 5),
]

# (category, name, description, price, is_veg, prep_min, is_featured, image)
MENU = [
    ("Starters", "Paneer Tikka", "Char-grilled cottage cheese skewers with peppers & mint chutney", 280, 1, 15, 1, "dish-paneer-tikka.jpg"),
    ("Starters", "Chicken Tikka", "Succulent chicken chunks marinated in yogurt & spices, tandoor-roasted", 320, 0, 18, 0, None),
    ("Starters", "Samosa Platter", "Golden fried samosas with tamarind & mint dips (4 pcs)", 120, 1, 10, 0, None),
    ("Starters", "Crispy Corn Chat", "Sweet corn tossed with chaat masala, lime & curry leaves", 210, 1, 12, 0, None),
    ("Starters", "Tandoori Mushroom", "Button mushrooms marinated in smoked spices, char-grilled", 260, 1, 14, 0, None),
    ("Main Course", "Butter Chicken", "Classic murgh makhani in a silky tomato-butter cream gravy", 380, 0, 20, 1, "dish-butter-chicken.jpg"),
    ("Main Course", "Kadhai Paneer", "Cottage cheese tossed with bell peppers & crushed coriander seeds", 300, 1, 18, 0, None),
    ("Main Course", "Dal Makhani", "Black lentils simmered overnight with butter & cream", 260, 1, 20, 0, None),
    ("Main Course", "Bengali Fish Curry", "Rui fish in mustard-poppy seed gravy, a Kolkata classic", 420, 0, 22, 0, None),
    ("Main Course", "Chicken Korma", "Tender chicken in a rich cashew-yogurt gravy", 390, 0, 22, 0, None),
    ("Main Course", "Palak Paneer", "Cottage cheese in a velvety spinach gravy", 290, 1, 16, 0, None),
    ("Breads & Rice", "Saffron Dum Biryani", "Long-grain basmati layered with saffron, fried onions & raita", 350, 0, 25, 1, "dish-biryani.jpg"),
    ("Breads & Rice", "Garlic Naan", "Soft leavened bread brushed with garlic butter", 80, 1, 8, 0, None),
    ("Breads & Rice", "Butter Naan", "Classic tandoor-baked naan finished with butter", 60, 1, 8, 0, None),
    ("Breads & Rice", "Veg Pulao", "Basmati rice tossed with seasonal vegetables & whole spices", 220, 1, 15, 0, None),
    ("Breads & Rice", "Jeera Rice", "Aromatic cumin-tempered basmati rice", 180, 1, 12, 0, None),
    ("Beverages", "Mango Lassi", "Thick yogurt smoothie with alphonso mango pulp", 140, 1, 5, 0, None),
    ("Beverages", "Masala Chai", "Assam tea simmered with ginger & whole spices", 60, 1, 6, 0, None),
    ("Beverages", "Fresh Lime Soda", "Sweet, salted or masala — your call", 90, 1, 4, 0, None),
    ("Beverages", "Cold Coffee", "Chilled coffee blended with a scoop of ice cream", 150, 1, 5, 0, None),
    ("Desserts", "Gulab Jamun", "Warm milk dumplings in rose-cardamom syrup (2 pcs)", 120, 1, 6, 1, "dish-gulab-jamun.jpg"),
    ("Desserts", "Rasmalai", "Soft cheese discs soaked in saffron milk", 140, 1, 6, 0, None),
    ("Desserts", "Chocolate Brownie Sundae", "Fudgy brownie with vanilla ice cream & hot chocolate sauce", 190, 1, 8, 0, None),
]

CUSTOMERS = [
    ("Amit Sharma", "9830114455", "amit.sharma@example.com", "14B Hindustan Park, Gariahat, Kolkata"),
    ("Priya Das", "9874556622", "priya.das@example.com", "22/3 Ballygunge Circular Road, Kolkata"),
    ("Rahul Sen", "9903227788", "rahul.sen@example.com", "7 Lake Terrace, Ballygunge, Kolkata"),
    ("Sneha Roy", "9163445566", "sneha.roy@example.com", "41A Rashbehari Avenue, Kolkata"),
    ("Arjun Mehta", "9836778899", "arjun.mehta@example.com", "9 Park Street, Kolkata"),
    ("Kavita Iyer", "9900112233", "kavita.iyer@example.com", "31 EM Bypass, Salt Lake Sector II, Kolkata"),
    ("Deepak Chatterjee", "9831224466", "deepak.c@example.com", "18 Gariahat Road, Kolkata"),
    ("Rina Ghosh", "9123445577", "rina.ghosh@example.com", "56 AJC Bose Road, Kolkata"),
    ("Vikram Singh", "9875001122", "vikram.s@example.com", "2 Camac Street, Kolkata"),
    ("Ananya Bose", "9906554433", "ananya.bose@example.com", "12 Santosh Mitra Square, Kolkata"),
    ("Karan Malhotra", "9830998877", "karan.m@example.com", "8 Shakespeare Sarani, Kolkata"),
    ("Meera Paul", "9163001199", "meera.paul@example.com", "27 Deshapriya Park, Kolkata"),
    ("Tapan Mukherjee", "9903776655", "tapan.m@example.com", "6 BT Road, Kolkata"),
    ("Ishita Banerjee", "9874332211", "ishita.b@example.com", "45 Southern Avenue, Kolkata"),
]

TABLES = [
    (1, 2, "Window Side"),
    (2, 4, "Main Hall"),
    (3, 4, "Main Hall"),
    (4, 4, "Main Hall"),
    (5, 6, "Family Zone"),
    (6, 6, "Family Zone"),
    (7, 8, "Family Zone"),
    (8, 2, "Window Side"),
    (9, 4, "Terrace"),
    (10, 4, "Terrace"),
]

INVENTORY = [
    ("Paneer", "kg", 4.5, 5, 340, "Kolkata Dairy Co."),
    ("Chicken (whole)", "kg", 14, 8, 280, "Fresh Poultry Works"),
    ("Basmati Rice", "kg", 26, 10, 120, "Punjab Grains"),
    ("Tomatoes", "kg", 6, 5, 45, "Sabzi Mandi"),
    ("Fresh Cream", "L", 3, 5, 90, "Dairy Direct"),
    ("Butter", "kg", 6.5, 3, 520, "Amul Depot"),
    ("Cooking Oil", "L", 16, 8, 140, "Metro Wholesale"),
    ("Garam Masala", "kg", 1.8, 1.5, 600, "Everest Distributors"),
    ("Mango Pulp", "tin", 11, 6, 150, "Mother's Recipe"),
    ("Maida (flour)", "kg", 19, 10, 45, "Annapurna Mills"),
    ("Coffee Beans", "kg", 1.2, 2, 850, "Bean & Co."),
]

DRIVERS = [
    ("Sourav Ghosh", "9830112244"),
    ("Imran Sheikh", "9874556611"),
    ("Ravi Kumar", "9903221155"),
    ("Amit Pal", "9163778822"),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(SCHEMA)
    db.commit()


def _seed_orders(db, rng):
    menu = db.execute("SELECT id, name, price FROM menu_items").fetchall()
    customers = [r["id"] for r in db.execute("SELECT id FROM customers").fetchall()]
    tables = [r["id"] for r in db.execute("SELECT id FROM tables").fetchall()]
    base = now()
    active_statuses = ["pending", "confirmed", "preparing", "ready", "out_for_delivery", "completed"]
    occupied_tables = set()

    for offset in range(14, -1, -1):
        day = base - timedelta(days=offset)
        n_orders = rng.randint(4, 9) if offset == 0 else rng.randint(3, 7)
        for _ in range(n_orders):
            if offset == 0:
                max_hour = max(11, min(21, base.hour))
                hour = rng.randint(11, max_hour)
                minute = rng.randint(0, base.minute) if hour == base.hour else rng.randint(0, 59)
            else:
                hour = rng.randint(11, 21)
                minute = rng.randint(0, 59)
            created = day.replace(hour=hour, minute=minute, second=rng.randint(0, 59), microsecond=0)
            if created > base:
                created = base - timedelta(minutes=rng.randint(5, 30))

            otype = rng.choices(["delivery", "pickup", "dine-in"], weights=[45, 25, 30])[0]
            if offset >= 1:
                status = "completed" if rng.random() < 0.9 else "cancelled"
            else:
                status = rng.choices(active_statuses, weights=[8, 7, 14, 8, 6, 30])[0]
                if status == "out_for_delivery" and otype != "delivery":
                    status = "preparing"

            k = rng.randint(1, 4)
            picks = rng.sample(menu, k)
            subtotal = 0.0
            items = []
            for m in picks:
                qty = rng.choice([1, 1, 1, 2])
                subtotal += m["price"] * qty
                items.append((m["id"], m["name"], m["price"], qty))
            subtotal = round(subtotal, 2)
            tax = round(subtotal * 0.05, 2)
            fee = 40.0 if otype == "delivery" else 0.0
            total = round(subtotal + tax + fee, 2)

            method = rng.choice(["cash", "card", "upi"])
            if status == "completed":
                payment = "paid"
            elif status == "cancelled":
                payment = "unpaid"
            else:
                payment = "paid" if method in ("card", "upi") and rng.random() < 0.7 else "unpaid"

            table_id = rng.choice(tables) if otype == "dine-in" else None
            cust = rng.choice(customers)
            addr = ""
            if otype == "delivery":
                addr = db.execute("SELECT address FROM customers WHERE id=?", (cust,)).fetchone()["address"]

            if status == "completed":
                updated = min(created + timedelta(minutes=rng.randint(20, 70)), base)
            elif status == "cancelled":
                updated = min(created + timedelta(minutes=rng.randint(2, 15)), base)
            else:
                updated = min(created + timedelta(minutes=rng.randint(3, 25)), base)

            cur = db.execute(
                """INSERT INTO orders (customer_id, order_type, table_id, status, payment_method,
                       payment_status, subtotal, tax, delivery_fee, total, delivery_address, notes,
                       created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (cust, otype, table_id, status, method, payment, subtotal, tax, fee, total, addr,
                 "", created.strftime("%Y-%m-%d %H:%M:%S"), updated.strftime("%Y-%m-%d %H:%M:%S")),
            )
            oid = cur.lastrowid
            for mid, name, price, qty in items:
                db.execute(
                    "INSERT INTO order_items (order_id, menu_item_id, name, price, quantity) VALUES (?,?,?,?,?)",
                    (oid, mid, name, price, qty),
                )

            if otype == "delivery" and status in ("out_for_delivery", "completed"):
                driver = rng.choice(DRIVERS)
                assigned = created + timedelta(minutes=rng.randint(15, 45))
                delivered = None
                dstatus = "assigned"
                if status == "completed":
                    dstatus = "delivered"
                    delivered = min(assigned + timedelta(minutes=rng.randint(15, 40)), base)
                db.execute(
                    """INSERT INTO deliveries (order_id, driver_name, driver_phone, status, assigned_at, delivered_at)
                       VALUES (?,?,?,?,?,?)""",
                    (oid, driver[0], driver[1], dstatus,
                     assigned.strftime("%Y-%m-%d %H:%M:%S"),
                     delivered.strftime("%Y-%m-%d %H:%M:%S") if delivered else None),
                )

            if otype == "dine-in" and status in ("pending", "confirmed", "preparing", "ready"):
                occupied_tables.add(table_id)

    for tid in occupied_tables:
        if tid:
            db.execute("UPDATE tables SET status='occupied' WHERE id=?", (tid,))


def _seed_reservations(db, rng):
    tables = db.execute("SELECT id, seats FROM tables ORDER BY seats").fetchall()
    base = now()
    statuses_today = []
    for offset in range(-3, 5):
        day = base + timedelta(days=offset)
        for _ in range(rng.randint(1, 2)):
            cust = rng.choice(CUSTOMERS)
            party = rng.choice([2, 2, 4, 4, 6, 8])
            hour = rng.choice([12, 13, 19, 19, 20, 21])
            minute = rng.choice([0, 30, 30, 15])
            when = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if when < base - timedelta(hours=3):
                status = rng.choice(["seated", "seated", "completed", "cancelled"])
            elif when.date() == base.date():
                status = rng.choices(["pending", "confirmed", "seated"], weights=[3, 4, 2])[0]
            else:
                status = rng.choices(["pending", "confirmed"], weights=[4, 6])[0]

            table_id = None
            if status in ("confirmed", "seated", "completed"):
                fit = [t for t in tables if t["seats"] >= party]
                if fit:
                    table_id = rng.choice(fit)["id"]

            db.execute(
                """INSERT INTO reservations (name, phone, party_size, reserved_at, table_id, status, notes, created_at)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (cust[0], cust[1], party, when.strftime("%Y-%m-%d %H:%M:%S"), table_id, status,
                 rng.choice(["", "", "Window table if possible", "Birthday celebration", "High chair needed"]),
                 (base - timedelta(days=rng.randint(0, 5))).strftime("%Y-%m-%d %H:%M:%S")),
            )
            if status in ("pending", "confirmed", "seated") and when.date() == base.date() and table_id:
                statuses_today.append((table_id, "reserved" if status != "seated" else "occupied"))

    for tid, st in statuses_today:
        cur = db.execute("SELECT status FROM tables WHERE id=?", (tid,)).fetchone()
        if cur and cur["status"] == "available":
            db.execute("UPDATE tables SET status=? WHERE id=?", (st, tid))


def seed_if_empty():
    db = get_db()
    if db.execute("SELECT COUNT(*) AS c FROM admins").fetchone()["c"]:
        return
    rng = random.Random(42)

    db.execute("INSERT INTO admins (username, password, name) VALUES (?,?,?)",
               ("admin", "admin123", "Restaurant Manager"))
    for name, order in CATEGORIES:
        db.execute("INSERT INTO categories (name, sort_order) VALUES (?,?)", (name, order))
    cat_ids = {r["name"]: r["id"] for r in db.execute("SELECT id, name FROM categories").fetchall()}

    for cat, name, desc, price, veg, prep, feat, img in MENU:
        db.execute(
            """INSERT INTO menu_items (category_id, name, description, price, image, is_veg,
                   is_available, is_featured, prep_time_min) VALUES (?,?,?,?,?,?,?,?,?)""",
            (cat_ids[cat], name, desc, price, img, veg, 1, feat, prep),
        )

    base = now()
    for name, phone, email, addr in CUSTOMERS:
        db.execute(
            "INSERT INTO customers (name, phone, email, address, created_at) VALUES (?,?,?,?,?)",
            (name, phone, email, addr,
             (base - timedelta(days=rng.randint(5, 90))).strftime("%Y-%m-%d %H:%M:%S")),
        )

    for num, seats, zone in TABLES:
        db.execute("INSERT INTO tables (number, seats, zone, status) VALUES (?,?,?,'available')",
                   (num, seats, zone))

    for name, unit, qty, reorder, cost, supplier in INVENTORY:
        db.execute(
            """INSERT INTO inventory_items (name, unit, quantity, reorder_level, cost_per_unit, supplier)
               VALUES (?,?,?,?,?,?)""",
            (name, unit, qty, reorder, cost, supplier),
        )

    _seed_orders(db, rng)
    _seed_reservations(db, rng)
    db.commit()