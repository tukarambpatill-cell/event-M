import os
import sqlite3
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "event-management-secret-key"

DB = "db.sqlite"
PER_PAGE = 5
EVENT_TYPES = ["Wedding", "Birthday", "Corporate", "Conference", "Concert",
               "Engagement", "Baby Shower", "Other"]
STATUSES = ["Pending", "Costed", "Approved", "Declined"]
CATEGORIES = ["Venue", "Catering", "Decoration", "Photography",
              "Entertainment", "Transport", "Staff", "Other"]

# ------------------------- Shared layout (injected) -------------------------
HEAD = """
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css" rel="stylesheet">
<style>
  :root { --brand:#4f46e5; --brand-dark:#3730a3; --ink:#1e293b; }
  body { background:#f4f6fb; font-family:'Segoe UI',system-ui,sans-serif; color:var(--ink);
         min-height:100vh; display:flex; flex-direction:column; }
  main { flex:1; }
  .app-nav { background:linear-gradient(90deg,#1e1b4b,#4338ca); box-shadow:0 2px 10px rgba(0,0,0,.2); }
  .app-nav .navbar-brand { font-weight:700; letter-spacing:.5px; color:#fff; }
  .app-nav .nav-link { color:rgba(255,255,255,.8); font-size:.88rem; border-radius:8px; padding:.45rem .65rem !important; }
  .app-nav .nav-link:hover, .app-nav .nav-link.active { color:#fff; background:rgba(255,255,255,.16); }
  .card { border:0; border-radius:14px; box-shadow:0 4px 18px rgba(30,41,59,.07); }
  .hero { background:linear-gradient(135deg,#312e81,#6366f1 60%,#8b5cf6); color:#fff; border-radius:20px; padding:4rem 2rem; }
  .stat-card .icon { width:52px; height:52px; border-radius:12px; display:flex; align-items:center; justify-content:center; font-size:1.5rem; }
  .page-title { font-weight:700; }
  .table thead th { background:#eef2ff; color:#3730a3; font-weight:600; border:0; white-space:nowrap; }
  .table td { vertical-align:middle; }
  .btn-primary { background:var(--brand); border-color:var(--brand); }
  .btn-primary:hover { background:var(--brand-dark); border-color:var(--brand-dark); }
  .form-control:focus, .form-select:focus { border-color:var(--brand); box-shadow:0 0 0 .2rem rgba(79,70,229,.15); }
  .page-link { color:var(--brand); }
  .page-item.active .page-link { background:var(--brand); border-color:var(--brand); color:#fff; }
  .app-footer { text-align:center; color:#64748b; font-size:.85rem; padding:1.2rem 0; }
</style>
"""

NAV_HTML = """
<nav class="navbar navbar-expand-lg navbar-dark app-nav sticky-top">
  <div class="container-xxl">
    <a class="navbar-brand" href="/"><i class="bi bi-calendar-event-fill me-2"></i>EventPro</a>
    <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#mainNav">
      <span class="navbar-toggler-icon"></span>
    </button>
    <div class="collapse navbar-collapse" id="mainNav">
      <ul class="navbar-nav ms-auto align-items-lg-center">
        {% for label, href, icon in links %}
        <li class="nav-item">
          <a class="nav-link {{ 'active' if path == href else '' }}" href="{{ href }}">
            <i class="bi {{ icon }}"></i> {{ label }}</a>
        </li>
        {% endfor %}
        {% if name %}
        <li class="nav-item ms-lg-2"><span class="badge bg-light text-dark">{{ name }} &middot; {{ role|capitalize }}</span></li>
        {% endif %}
      </ul>
    </div>
  </div>
</nav>
<div class="container-xxl mt-3">
  {% with msgs = get_flashed_messages(with_categories=true) %}
    {% for cat, msg in msgs %}
      <div class="alert alert-{{ cat }} alert-dismissible fade show shadow-sm">{{ msg }}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button></div>
    {% endfor %}
  {% endwith %}
</div>
"""

FOOTER = """
<footer class="app-footer">&copy; EventPro &middot; Event Management Software</footer>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
"""


def nav_links():
    role = session.get("role")
    links = [("Home", "/", "bi-house"), ("About", "/about", "bi-info-circle")]
    if role == "guest":
        links += [("Dashboard", "/dashboard", "bi-graph-up"),
                  ("Add Event", "/add_event", "bi-plus-circle"),
                  ("My Events", "/view_event", "bi-calendar-event"),
                  ("Add Budget", "/add_budget", "bi-wallet2"),
                  ("Budgets", "/view_budgets", "bi-cash-stack"),
                  ("Chatbot", "/chatbot", "bi-robot"),
                  ("Profile", "/profile", "bi-person-circle"),
                  ("Logout", "/logout", "bi-box-arrow-right")]
    elif role == "manager":
        links += [("Dashboard", "/dashboard", "bi-graph-up"),
                  ("Events", "/view_event", "bi-calendar-event"),
                  ("Cost Management", "/cost_management", "bi-calculator"),
                  ("Budgets", "/view_budgets", "bi-cash-stack"),
                  ("Chatbot", "/chatbot", "bi-robot"),
                  ("Profile", "/profile", "bi-person-circle"),
                  ("Logout", "/logout", "bi-box-arrow-right")]
    else:
        links += [("Guest Login", "/guest_login", "bi-person"),
                  ("Manager Login", "/manager_login", "bi-person-badge"),
                  ("Register", "/register", "bi-person-plus")]
    return links


@app.context_processor
def inject_layout():
    # jinja_env is used directly so context processors are not re-triggered (no recursion)
    navbar = app.jinja_env.from_string(NAV_HTML).render(
        links=nav_links(), path=request.path,
        name=session.get("name"), role=session.get("role") or "")
    return {"head": HEAD, "navbar": navbar, "footer": FOOTER}


@app.template_filter("money")
def money(v):
    return "₹{:,.2f}".format(v or 0)


@app.template_filter("badge")
def badge(status):
    return {"Pending": "warning text-dark", "Costed": "info text-dark",
            "Approved": "success", "Declined": "danger"}.get(status, "secondary")


# ------------------------------ Database ------------------------------
def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    if os.path.exists(DB):
        os.remove(DB)
    conn = get_db()
    conn.executescript("""
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            name TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            email TEXT,
            phone TEXT
        );
        CREATE TABLE events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guest_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            event_type TEXT,
            event_date TEXT,
            venue TEXT,
            guests_count INTEGER,
            description TEXT,
            budget REAL DEFAULT 0,
            final_cost REAL DEFAULT 0,
            status TEXT DEFAULT 'Pending',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (guest_id) REFERENCES users(id)
        );
        CREATE TABLE budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            note TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (event_id) REFERENCES events(id)
        );
        CREATE TABLE costs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            item TEXT NOT NULL,
            category TEXT,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            FOREIGN KEY (event_id) REFERENCES events(id)
        );
    """)
    conn.commit()
    conn.close()


# ------------------------------ Helpers ------------------------------
def login_required(role=None):
    def deco(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                flash("Please login to continue.", "warning")
                return redirect(url_for("index"))
            if role and session.get("role") != role:
                flash("You are not allowed to access that page.", "danger")
                return redirect(url_for("dashboard"))
            return f(*args, **kwargs)
        return wrapper
    return deco


def paginate(conn, select, body, params, order):
    total = conn.execute("SELECT COUNT(*) " + body, params).fetchone()[0]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    rows = conn.execute(f"{select} {body} {order} LIMIT ? OFFSET ?",
                        list(params) + [PER_PAGE, (page - 1) * PER_PAGE]).fetchall()
    return rows, page, pages, total


def recalc(conn, event_id):
    """Final cost = sum of cost items. Any cost change needs the guest's (re)approval."""
    total = conn.execute("SELECT COALESCE(SUM(quantity*unit_price),0) FROM costs WHERE event_id=?",
                         (event_id,)).fetchone()[0]
    conn.execute("UPDATE events SET final_cost=?, status=? WHERE id=?",
                 (total, "Costed" if total > 0 else "Pending", event_id))


def scope():
    if session.get("role") == "guest":
        return "WHERE e.guest_id=?", (session["user_id"],)
    return "", ()


# ------------------------------ Public pages ------------------------------
@app.route("/")
def index():
    conn = get_db()
    stats = {
        "events": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
        "guests": conn.execute("SELECT COUNT(*) FROM users WHERE role='guest'").fetchone()[0],
        "approved": conn.execute("SELECT COUNT(*) FROM events WHERE status='Approved'").fetchone()[0],
    }
    conn.close()
    return render_template("index.html", stats=stats)


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        role = f["role"] if f["role"] in ("guest", "manager") else "guest"
        conn = get_db()
        try:
            conn.execute("INSERT INTO users (role,name,username,password,email,phone) VALUES (?,?,?,?,?,?)",
                         (role, f["name"], f["username"], generate_password_hash(f["password"]),
                          f["email"], f["phone"]))
            conn.commit()
            flash("Registration successful. Please login.", "success")
            return redirect(url_for("guest_login" if role == "guest" else "manager_login"))
        except sqlite3.IntegrityError:
            flash("Username already exists.", "danger")
        finally:
            conn.close()
    return render_template("manager_guest_registration.html")


def do_login(role, template):
    if request.method == "POST":
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username=? AND role=?",
                            (request.form["username"], role)).fetchone()
        conn.close()
        if user and check_password_hash(user["password"], request.form["password"]):
            session.clear()
            session["user_id"] = user["id"]
            session["role"] = role
            session["name"] = user["name"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template(template)


@app.route("/guest_login", methods=["GET", "POST"])
def guest_login():
    return do_login("guest", "guest_login.html")


@app.route("/manager_login", methods=["GET", "POST"])
def manager_login():
    return do_login("manager", "manager_login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


@app.route("/profile", methods=["GET", "POST"])
@login_required()
def profile():
    conn = get_db()
    if request.method == "POST":
        f = request.form
        conn.execute("UPDATE users SET name=?, email=?, phone=? WHERE id=?",
                     (f["name"], f["email"], f["phone"], session["user_id"]))
        if f.get("password"):
            conn.execute("UPDATE users SET password=? WHERE id=?",
                         (generate_password_hash(f["password"]), session["user_id"]))
        conn.commit()
        session["name"] = f["name"]
        flash("Profile updated successfully.", "success")
    user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    conn.close()
    return render_template("profile.html", user=user)


# ------------------------------ Guest: events ------------------------------
@app.route("/add_event", methods=["GET", "POST"])
@login_required("guest")
def add_event():
    conn = get_db()
    event_id = request.values.get("id", type=int)
    event = None
    if event_id:
        event = conn.execute("SELECT * FROM events WHERE id=? AND guest_id=?",
                             (event_id, session["user_id"])).fetchone()
        if not event:
            conn.close()
            flash("Event not found.", "danger")
            return redirect(url_for("view_event"))
        if event["status"] == "Approved":
            conn.close()
            flash("Approved events are locked and cannot be edited.", "warning")
            return redirect(url_for("view_event"))
    if request.method == "POST":
        f = request.form
        try:
            guests = int(f["guests_count"])
            if guests < 1:
                raise ValueError
        except ValueError:
            conn.close()
            flash("Enter a valid number of guests.", "danger")
            return redirect(url_for("add_event", id=event_id))
        values = (f["title"], f["event_type"], f["event_date"], f["venue"], guests, f["description"])
        if event:
            conn.execute("""UPDATE events SET title=?, event_type=?, event_date=?, venue=?,
                            guests_count=?, description=? WHERE id=?""", values + (event["id"],))
            flash("Event updated successfully.", "success")
        else:
            conn.execute("""INSERT INTO events (title,event_type,event_date,venue,guests_count,description,guest_id)
                            VALUES (?,?,?,?,?,?,?)""", values + (session["user_id"],))
            flash("Event created. Add your budget so the manager can prepare the costs.", "success")
        conn.commit()
        conn.close()
        return redirect(url_for("view_event"))
    conn.close()
    return render_template("add_event.html", event=event, types=EVENT_TYPES)


@app.route("/delete_event/<int:event_id>", methods=["POST"])
@login_required("guest")
def delete_event(event_id):
    conn = get_db()
    ev = conn.execute("SELECT * FROM events WHERE id=? AND guest_id=?",
                      (event_id, session["user_id"])).fetchone()
    if not ev:
        flash("Event not found.", "danger")
    elif ev["status"] == "Approved":
        flash("Approved events cannot be deleted.", "warning")
    else:
        conn.execute("DELETE FROM budgets WHERE event_id=?", (event_id,))
        conn.execute("DELETE FROM costs WHERE event_id=?", (event_id,))
        conn.execute("DELETE FROM events WHERE id=?", (event_id,))
        conn.commit()
        flash("Event deleted.", "success")
    conn.close()
    return redirect(url_for("view_event"))


@app.route("/event_decision/<int:event_id>", methods=["POST"])
@login_required("guest")
def event_decision(event_id):
    decision = request.form.get("decision")
    conn = get_db()
    ev = conn.execute("SELECT * FROM events WHERE id=? AND guest_id=? AND status='Costed'",
                      (event_id, session["user_id"])).fetchone()
    if ev and decision in ("Approved", "Declined"):
        conn.execute("UPDATE events SET status=? WHERE id=?", (decision, event_id))
        conn.commit()
        flash(f"Event {decision.lower()} with the final cost of {money(ev['final_cost'])}.",
              "success" if decision == "Approved" else "warning")
    else:
        flash("This event is not waiting for your approval.", "danger")
    conn.close()
    return redirect(url_for("view_event"))


@app.route("/view_event")
@login_required()
def view_event():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    etype = request.args.get("type", "")
    where, params = ["1=1"], []
    if session["role"] == "guest":
        where.append("e.guest_id=?")
        params.append(session["user_id"])
    if q:
        where.append("(e.title LIKE ? OR e.venue LIKE ? OR g.name LIKE ?)")
        params += [f"%{q}%"] * 3
    if status:
        where.append("e.status=?")
        params.append(status)
    if etype:
        where.append("e.event_type=?")
        params.append(etype)
    conn = get_db()
    body = "FROM events e JOIN users g ON g.id=e.guest_id WHERE " + " AND ".join(where)
    rows, page, pages, total = paginate(conn, "SELECT e.*, g.name AS guest_name", body, params,
                                        "ORDER BY e.event_date DESC, e.id DESC")
    costs = {}
    if rows:
        ids = [r["id"] for r in rows]
        marks = ",".join("?" * len(ids))
        for c in conn.execute(f"SELECT * FROM costs WHERE event_id IN ({marks}) ORDER BY id", ids):
            costs.setdefault(c["event_id"], []).append(c)
    conn.close()
    return render_template("view_event.html", rows=rows, page=page, pages=pages, total=total,
                           q=q, status=status, etype=etype, statuses=STATUSES,
                           types=EVENT_TYPES, costs=costs)


# ------------------------------ Budgets ------------------------------
@app.route("/add_budget", methods=["GET", "POST"])
@login_required("guest")
def add_budget():
    conn = get_db()
    if request.method == "POST":
        f = request.form
        try:
            amount = float(f["amount"])
            if amount <= 0:
                raise ValueError
        except ValueError:
            conn.close()
            flash("Enter a valid budget amount.", "danger")
            return redirect(url_for("add_budget"))
        ev = conn.execute("SELECT id FROM events WHERE id=? AND guest_id=?",
                          (f["event_id"], session["user_id"])).fetchone()
        if not ev:
            conn.close()
            flash("Event not found.", "danger")
            return redirect(url_for("add_budget"))
        conn.execute("INSERT INTO budgets (event_id, amount, note) VALUES (?,?,?)",
                     (ev["id"], amount, f["note"]))
        conn.execute("UPDATE events SET budget=? WHERE id=?", (amount, ev["id"]))
        conn.commit()
        conn.close()
        flash("Current budget informed successfully.", "success")
        return redirect(url_for("view_budgets"))
    events = conn.execute("SELECT id, title, budget FROM events WHERE guest_id=? ORDER BY event_date",
                          (session["user_id"],)).fetchall()
    conn.close()
    return render_template("add_budget.html", events=events)


@app.route("/view_budgets")
@login_required()
def view_budgets():
    q = request.args.get("q", "").strip()
    ev = request.args.get("event", type=int)
    where, params = ["1=1"], []
    if session["role"] == "guest":
        where.append("e.guest_id=?")
        params.append(session["user_id"])
    if q:
        where.append("(e.title LIKE ? OR g.name LIKE ? OR b.note LIKE ?)")
        params += [f"%{q}%"] * 3
    if ev:
        where.append("b.event_id=?")
        params.append(ev)
    conn = get_db()
    body = ("FROM budgets b JOIN events e ON e.id=b.event_id JOIN users g ON g.id=e.guest_id WHERE "
            + " AND ".join(where))
    rows, page, pages, total = paginate(
        conn, "SELECT b.*, e.title, e.final_cost, e.status, g.name AS guest_name", body, params,
        "ORDER BY b.id DESC")
    if session["role"] == "guest":
        events = conn.execute("SELECT id, title FROM events WHERE guest_id=? ORDER BY title",
                              (session["user_id"],)).fetchall()
    else:
        events = conn.execute("SELECT id, title FROM events ORDER BY title").fetchall()
    conn.close()
    return render_template("view_budgets.html", rows=rows, page=page, pages=pages, total=total,
                           q=q, ev=ev, events=events)


# ------------------------------ Manager: costs ------------------------------
@app.route("/cost_management", methods=["GET", "POST"])
@login_required("manager")
def cost_management():
    conn = get_db()
    if request.method == "POST":
        f = request.form
        event_id = int(f["event_id"])
        try:
            qty = int(f["quantity"])
            price = float(f["unit_price"])
            if qty < 1 or price < 0:
                raise ValueError
        except ValueError:
            conn.close()
            flash("Enter a valid quantity and price.", "danger")
            return redirect(url_for("cost_management", event_id=event_id))
        if f.get("cost_id"):
            conn.execute("""UPDATE costs SET item=?, category=?, quantity=?, unit_price=?
                            WHERE id=? AND event_id=?""",
                         (f["item"], f["category"], qty, price, f["cost_id"], event_id))
            flash("Cost updated. The guest must approve the new final cost.", "success")
        else:
            conn.execute("INSERT INTO costs (event_id,item,category,quantity,unit_price) VALUES (?,?,?,?,?)",
                         (event_id, f["item"], f["category"], qty, price))
            flash("Cost added. The guest must approve the final cost.", "success")
        recalc(conn, event_id)
        conn.commit()
        conn.close()
        return redirect(url_for("cost_management", event_id=event_id))

    events = conn.execute("""SELECT e.id, e.title, e.event_date, g.name AS guest_name
                             FROM events e JOIN users g ON g.id=e.guest_id
                             ORDER BY e.event_date DESC""").fetchall()
    event_id = request.args.get("event_id", type=int)
    selected, costs, edit = None, [], None
    if event_id:
        selected = conn.execute("""SELECT e.*, g.name AS guest_name FROM events e
                                   JOIN users g ON g.id=e.guest_id WHERE e.id=?""", (event_id,)).fetchone()
        if selected:
            costs = conn.execute("SELECT * FROM costs WHERE event_id=? ORDER BY id", (event_id,)).fetchall()
            edit_id = request.args.get("edit", type=int)
            if edit_id:
                edit = conn.execute("SELECT * FROM costs WHERE id=? AND event_id=?",
                                    (edit_id, event_id)).fetchone()
    conn.close()
    return render_template("cost_management.html", events=events, selected=selected, costs=costs,
                           edit=edit, categories=CATEGORIES)


@app.route("/delete_cost/<int:cost_id>", methods=["POST"])
@login_required("manager")
def delete_cost(cost_id):
    conn = get_db()
    c = conn.execute("SELECT * FROM costs WHERE id=?", (cost_id,)).fetchone()
    if not c:
        conn.close()
        flash("Cost not found.", "danger")
        return redirect(url_for("cost_management"))
    conn.execute("DELETE FROM costs WHERE id=?", (cost_id,))
    recalc(conn, c["event_id"])
    conn.commit()
    conn.close()
    flash("Cost deleted.", "success")
    return redirect(url_for("cost_management", event_id=c["event_id"]))


# ------------------------------ Dashboard ------------------------------
@app.route("/dashboard")
@login_required()
def dashboard():
    w, p = scope()
    conn = get_db()
    k = conn.execute(f"""SELECT COUNT(*) AS n,
                                COALESCE(SUM(status='Approved'),0) AS approved,
                                COALESCE(SUM(status='Costed'),0) AS awaiting,
                                COALESCE(SUM(budget),0) AS budget,
                                COALESCE(SUM(final_cost),0) AS cost
                         FROM events e {w}""", p).fetchone()
    status = conn.execute(f"SELECT status, COUNT(*) AS c FROM events e {w} GROUP BY status", p).fetchall()
    per_event = conn.execute(f"""SELECT title, budget, final_cost FROM events e {w}
                                 ORDER BY id DESC LIMIT 8""", p).fetchall()[::-1]
    category = conn.execute(f"""SELECT c.category, SUM(c.quantity*c.unit_price) AS t
                                FROM costs c JOIN events e ON e.id=c.event_id {w}
                                GROUP BY c.category""", p).fetchall()
    monthly = conn.execute(f"""SELECT substr(event_date,1,7) AS m, COUNT(*) AS c FROM events e {w}
                               GROUP BY m ORDER BY m""", p).fetchall()
    guests = conn.execute("SELECT COUNT(*) FROM users WHERE role='guest'").fetchone()[0]
    conn.close()
    data = {
        "status_labels": [r["status"] for r in status], "status_counts": [r["c"] for r in status],
        "event_labels": [r["title"] for r in per_event],
        "event_budget": [r["budget"] for r in per_event],
        "event_cost": [r["final_cost"] for r in per_event],
        "cat_labels": [r["category"] for r in category], "cat_values": [r["t"] for r in category],
        "month_labels": [r["m"] for r in monthly], "month_counts": [r["c"] for r in monthly],
    }
    return render_template("dashboard.html", k=k, data=data, guests=guests)


# ------------------------------ Chatbot (select-response) ------------------------------
BOTH = ("guest", "manager")
CHAT_QUERIES = {
    "total_events": ("How many events are there?",
        "SELECT COUNT(*) AS Total_Events FROM events e WHERE {w}", BOTH),
    "status_count": ("How many events are in each status?",
        "SELECT e.status AS Status, COUNT(*) AS Events FROM events e WHERE {w} GROUP BY e.status", BOTH),
    "upcoming": ("Which events are upcoming?",
        "SELECT e.title AS Event, e.event_date AS Date, e.venue AS Venue, e.status AS Status "
        "FROM events e WHERE {w} AND e.event_date >= date('now') ORDER BY e.event_date", BOTH),
    "awaiting": ("Which events are waiting for guest approval?",
        "SELECT e.title AS Event, e.event_date AS Date, e.final_cost AS Final_Cost "
        "FROM events e WHERE {w} AND e.status='Costed'", BOTH),
    "pending_cost": ("Which events are still waiting for costs?",
        "SELECT e.title AS Event, e.event_date AS Date, e.budget AS Budget "
        "FROM events e WHERE {w} AND e.status='Pending'", BOTH),
    "approved": ("Which events are approved and what is the final cost?",
        "SELECT e.title AS Event, e.event_date AS Date, e.final_cost AS Final_Cost "
        "FROM events e WHERE {w} AND e.status='Approved'", BOTH),
    "total_budget": ("What is the total budget informed?",
        "SELECT COALESCE(SUM(e.budget),0) AS Total_Budget FROM events e WHERE {w}", BOTH),
    "total_cost": ("What is the total final cost?",
        "SELECT COALESCE(SUM(e.final_cost),0) AS Total_Final_Cost FROM events e WHERE {w}", BOTH),
    "budget_vs_cost": ("What is the budget vs final cost of each event?",
        "SELECT e.title AS Event, e.budget AS Budget, e.final_cost AS Final_Cost, "
        "(e.budget - e.final_cost) AS Balance FROM events e WHERE {w} ORDER BY e.id DESC", BOTH),
    "highest_cost": ("Which is the most expensive event?",
        "SELECT e.title AS Event, e.final_cost AS Final_Cost FROM events e WHERE {w} "
        "ORDER BY e.final_cost DESC LIMIT 1", BOTH),
    "over_budget": ("Which events are over budget?",
        "SELECT e.title AS Event, e.budget AS Budget, e.final_cost AS Final_Cost "
        "FROM events e WHERE {w} AND e.final_cost > e.budget", BOTH),
    "category": ("What is the cost by category?",
        "SELECT c.category AS Category, SUM(c.quantity*c.unit_price) AS Total FROM costs c "
        "JOIN events e ON e.id=c.event_id WHERE {w} GROUP BY c.category ORDER BY Total DESC", BOTH),
    "recent_budgets": ("What are the latest budget updates?",
        "SELECT e.title AS Event, b.amount AS Amount, b.note AS Note, b.created_at AS Date "
        "FROM budgets b JOIN events e ON e.id=b.event_id WHERE {w} ORDER BY b.id DESC LIMIT 5", BOTH),
    "guest_count": ("How many guests are registered?",
        "SELECT COUNT(*) AS Registered_Guests FROM users WHERE role='guest'", ("manager",)),
    "guest_events": ("How many events has each guest created?",
        "SELECT g.name AS Guest, COUNT(e.id) AS Events FROM users g "
        "LEFT JOIN events e ON e.guest_id=g.id WHERE g.role='guest' GROUP BY g.id ORDER BY Events DESC",
        ("manager",)),
}


@app.route("/chatbot", methods=["GET", "POST"])
@login_required()
def chatbot():
    role = session["role"]
    options = {k: v[0] for k, v in CHAT_QUERIES.items() if role in v[2]}
    selected = request.form.get("question")
    label, columns, rows = None, [], []
    if request.method == "POST" and selected in options:
        label = options[selected]
        sql = CHAT_QUERIES[selected][1]
        if role == "guest":
            w, params = "e.guest_id=?", (session["user_id"],)
        else:
            w, params = "1=1", ()
        if "{w}" not in sql:
            params = ()
        conn = get_db()
        cur = conn.execute(sql.format(w=w), params)
        columns = [d[0] for d in cur.description]
        rows = cur.fetchall()
        conn.close()
    return render_template("chatbot.html", options=options, selected=selected,
                           label=label, columns=columns, rows=rows)


if __name__ == "__main__":
    init_db()  # deletes and regenerates db.sqlite on every start
    app.run(debug=True, use_reloader=False)