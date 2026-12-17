# The Saffron Table — Restaurant & Food Ordering Database Management

A fully working restaurant ordering platform + database management console built with
**Python Flask** and **SQLite**. Warm restaurant design, seeded with realistic data.

## Run it

```bash
cd restaurant-app
python3 app.py          # serves on http://0.0.0.0:5000
```

The database (`restaurant.db`) is created and seeded automatically on first run.

- **Public site:** `/` (home, menu, checkout, live order tracking, reservations)
- **Admin console:** `/admin/login` — use your configured admin credentials.

## What's inside

### Customer-facing site
| Page | Path | Features |
|---|---|---|
| Home | `/` | Hero, featured dishes, categories, stats |
| Menu | `/menu` | 23 dishes · search, category chips, veg-only filter, add to cart |
| Cart | slide-over drawer | qty controls, persists in localStorage |
| Checkout | `/checkout` | delivery / pickup / dine-in (live table availability), UPI·card·cash, GST + delivery fee calculated server-side |
| Order tracking | `/order/<id>` | live status timeline, auto-polls every 5s |
| Order lookup | `/track` | find orders by mobile number |
| Reservations | `/reservations` | book a table (auto-assigns a free table), check booking status |

### Admin console (`/admin`)
- **Dashboard** — today's orders/revenue, active orders, reservations, tables, stock alerts, 7-day revenue chart, top dishes, recent orders
- **Orders** — filter by status, search by id/name/phone, live status dropdown (Received → Confirmed → Preparing → Ready → Out for delivery → Completed/Cancelled), payment capture, full detail modal
- **Menu** — create/edit/delete dishes, availability toggles, feature flag, veg/non-veg (items with order history are archived, not deleted)
- **Customers** — search, lifetime spend, order history + reservations modal
- **Reservations** — confirm / seat / complete / cancel, create bookings, table linkage
- **Tables** — live floor grid, add/remove tables, set available/reserved/occupied
- **Deliveries** — dispatch board: assign riders, picked-up → delivered (marks order completed)
- **Inventory** — stock levels, low-stock alerts, restock, CRUD, supplier & cost tracking
- **Reports** — 30-day KPIs, 14-day revenue chart, top dishes, status mix, channel split, category revenue, busiest hours, top customers

### Database schema (SQLite, 10 tables)
`admins` · `categories` · `menu_items` · `customers` · `tables` · `orders` ·
`order_items` · `reservations` · `inventory_items` · `deliveries`

Seeded with ~80 orders across 14 days, 17 customers, 13 reservations, 29 deliveries
and 11 inventory items so every report and chart has real data.

## Architecture

```
restaurant-app/
├── app.py              # Flask app: public pages + JSON APIs
├── admin.py            # admin blueprint: console pages + management APIs
├── db.py               # schema, connection handling, seed data
├── restaurant.db       # SQLite database (auto-created)
├── templates/          # Jinja2 (public + admin/)
└── static/
    ├── css/            # style.css (public), admin.css (console)
    ├── js/             # cart.js, pages.js, admin.js
    └── images/         # AI-generated food photography
```

Server-side price calculation, session-based admin auth, and status side-effects
(dining tables free up on completion, delivery rows auto-create on dispatch,
payment auto-marks paid on completion).

## Verified

33-check Playwright E2E suite passes with zero console errors: full order journey,
menu filters, cart, checkout, tracking, reservations, admin login, live status
changes, CRUD modals, and all report charts.
