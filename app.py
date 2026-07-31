"""
HostelHub - Smart Hostel Management System
Flask + SQLite backend, HTML/CSS frontend (Jinja2 templates)

Two core modules:
  1. Parcel Management  - peer students receive parcels for each other and earn points
  2. Hostel Visitor Management - students request visitor entry, warden approves/declines

Run:
    pip install -r requirements.txt
    python app.py
Then open http://127.0.0.1:5000
"""

import os
import sqlite3
import random
import string
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, g, jsonify
)
from werkzeug.security import generate_password_hash, check_password_hash

# --------------------------------------------------------------------------- #
# App config
# --------------------------------------------------------------------------- #
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "hostelhub.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = "hostelhub-dev-secret-change-in-production"

STARTER_POINTS = 2          # points a new student starts with
POINTS_PER_DELIVERY = 2     # points earned for successfully receiving a parcel
POINTS_COST_PER_REQUEST = 1 # points spent when you ask someone else to receive for you
DAILY_EARN_CAP = 6          # anti-gaming: max points a student can earn per day


# --------------------------------------------------------------------------- #
# Database helpers
# --------------------------------------------------------------------------- #
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            hostel_id TEXT UNIQUE NOT NULL,
            room_no TEXT,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('student','warden')),
            points INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS parcel_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL,
            receiver_id INTEGER,
            description TEXT NOT NULL,
            courier TEXT,
            status TEXT NOT NULL DEFAULT 'open'
                CHECK(status IN ('open','accepted','delivered','cancelled')),
            otp_code TEXT,
            created_at TEXT NOT NULL,
            accepted_at TEXT,
            delivered_at TEXT,
            FOREIGN KEY(owner_id) REFERENCES users(id),
            FOREIGN KEY(receiver_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS visitor_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            visitor_name TEXT NOT NULL,
            relation TEXT NOT NULL,
            expected_time TEXT NOT NULL,
            purpose TEXT,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending','approved','declined')),
            warden_id INTEGER,
            created_at TEXT NOT NULL,
            decided_at TEXT,
            FOREIGN KEY(student_id) REFERENCES users(id),
            FOREIGN KEY(warden_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            details TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        """
    )
    # Seed a default warden account so the demo is usable immediately
    cur = db.execute("SELECT COUNT(*) AS c FROM users WHERE role='warden'")
    if cur.fetchone()["c"] == 0:
        db.execute(
            "INSERT INTO users (name, hostel_id, room_no, password_hash, role, points, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                "Warden Office",
                "WARDEN01",
                "-",
                generate_password_hash("warden123"),
                "warden",
                0,
                datetime.now().isoformat(),
            ),
        )
        db.commit()
    db.close()


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def gen_otp():
    return "".join(random.choices(string.digits, k=4))


def log_activity(user_id, action, details=""):
    get_db().execute(
        "INSERT INTO activity_log (user_id, action, details, created_at) VALUES (?,?,?,?)",
        (user_id, action, details, now_str()),
    )


def notify(user_id, message):
    get_db().execute(
        "INSERT INTO notifications (user_id, message, is_read, created_at) VALUES (?,?,0,?)",
        (user_id, message, now_str()),
    )


def current_user():
    if "user_id" not in session:
        return None
    return get_db().execute(
        "SELECT * FROM users WHERE id = ?", (session["user_id"],)
    ).fetchone()


def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                flash("Please log in to continue.", "error")
                return redirect(url_for("login"))
            if role and user["role"] != role:
                flash("You don't have access to that page.", "error")
                return redirect(url_for("dashboard"))
            return f(*args, **kwargs)
        return wrapped
    return decorator


def points_earned_today(user_id):
    row = get_db().execute(
        """SELECT COUNT(*) AS c FROM parcel_requests
           WHERE receiver_id = ? AND status = 'delivered'
           AND date(delivered_at) = date('now','localtime')""",
        (user_id,),
    ).fetchone()
    return row["c"] * POINTS_PER_DELIVERY


@app.context_processor
def inject_globals():
    user = current_user()
    unread = 0
    if user:
        row = get_db().execute(
            "SELECT COUNT(*) AS c FROM notifications WHERE user_id=? AND is_read=0",
            (user["id"],),
        ).fetchone()
        unread = row["c"]
    return dict(current_user=user, unread_count=unread, app_name="HostelHub")


# --------------------------------------------------------------------------- #
# Public pages
# --------------------------------------------------------------------------- #
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        hostel_id = request.form["hostel_id"].strip().upper()
        room_no = request.form.get("room_no", "").strip()
        password = request.form["password"]
        role = request.form.get("role", "student")

        db = get_db()
        existing = db.execute(
            "SELECT id FROM users WHERE hostel_id = ?", (hostel_id,)
        ).fetchone()
        if existing:
            flash("That Hostel ID is already registered. Try logging in.", "error")
            return redirect(url_for("register"))

        db.execute(
            "INSERT INTO users (name, hostel_id, room_no, password_hash, role, points, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (name, hostel_id, room_no, generate_password_hash(password),
             role, STARTER_POINTS if role == "student" else 0, now_str()),
        )
        db.commit()
        flash("Account created! You can now log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        hostel_id = request.form["hostel_id"].strip().upper()
        password = request.form["password"]
        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE hostel_id = ?", (hostel_id,)
        ).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid Hostel ID or password.", "error")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# --------------------------------------------------------------------------- #
# Dashboard (role-aware)
# --------------------------------------------------------------------------- #
@app.route("/dashboard")
@login_required()
def dashboard():
    user = current_user()
    if user["role"] == "warden":
        return redirect(url_for("warden_dashboard"))

    db = get_db()
    my_open_requests = db.execute(
        "SELECT * FROM parcel_requests WHERE owner_id=? AND status IN ('open','accepted') ORDER BY created_at DESC",
        (user["id"],),
    ).fetchall()
    available_to_help = db.execute(
        "SELECT pr.*, u.name AS owner_name, u.room_no AS owner_room FROM parcel_requests pr "
        "JOIN users u ON u.id = pr.owner_id "
        "WHERE pr.status='open' AND pr.owner_id != ? ORDER BY pr.created_at DESC LIMIT 5",
        (user["id"],),
    ).fetchall()
    my_visitor_requests = db.execute(
        "SELECT * FROM visitor_requests WHERE student_id=? ORDER BY created_at DESC LIMIT 5",
        (user["id"],),
    ).fetchall()
    notifications = db.execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 5",
        (user["id"],),
    ).fetchall()

    return render_template(
        "student_dashboard.html",
        my_open_requests=my_open_requests,
        available_to_help=available_to_help,
        my_visitor_requests=my_visitor_requests,
        notifications=notifications,
        points_today=points_earned_today(user["id"]),
        daily_cap=DAILY_EARN_CAP,
    )


# --------------------------------------------------------------------------- #
# MODULE 1: Parcel Management
# --------------------------------------------------------------------------- #
@app.route("/parcels")
@login_required("student")
def parcel_list():
    db = get_db()
    user = current_user()
    open_requests = db.execute(
        "SELECT pr.*, u.name AS owner_name, u.room_no AS owner_room FROM parcel_requests pr "
        "JOIN users u ON u.id = pr.owner_id "
        "WHERE pr.status='open' AND pr.owner_id != ? ORDER BY pr.created_at DESC",
        (user["id"],),
    ).fetchall()
    return render_template("parcel_list.html", open_requests=open_requests)


@app.route("/parcels/new", methods=["GET", "POST"])
@login_required("student")
def parcel_new():
    user = current_user()
    if request.method == "POST":
        if user["points"] < POINTS_COST_PER_REQUEST:
            flash(
                f"You need at least {POINTS_COST_PER_REQUEST} point to request a receiver. "
                "Help someone else receive a parcel first to earn points!",
                "error",
            )
            return redirect(url_for("parcel_new"))

        description = request.form["description"].strip()
        courier = request.form.get("courier", "").strip()
        db = get_db()
        db.execute(
            "INSERT INTO parcel_requests (owner_id, description, courier, status, created_at) "
            "VALUES (?,?,?,?,?)",
            (user["id"], description, courier, "open", now_str()),
        )
        log_activity(user["id"], "Posted parcel request", description)
        db.commit()
        flash("Parcel request posted. Nearby students will be able to accept it.", "success")
        return redirect(url_for("parcel_list"))

    return render_template("parcel_new.html")


@app.route("/parcels/<int:req_id>/accept", methods=["POST"])
@login_required("student")
def parcel_accept(req_id):
    user = current_user()
    db = get_db()
    req = db.execute("SELECT * FROM parcel_requests WHERE id=?", (req_id,)).fetchone()

    if not req or req["status"] != "open":
        flash("That request is no longer available.", "error")
        return redirect(url_for("parcel_list"))
    if req["owner_id"] == user["id"]:
        flash("You can't accept your own request.", "error")
        return redirect(url_for("parcel_list"))

    otp = gen_otp()
    db.execute(
        "UPDATE parcel_requests SET status='accepted', receiver_id=?, otp_code=?, accepted_at=? WHERE id=?",
        (user["id"], otp, now_str(), req_id),
    )
    notify(req["owner_id"], f"{user['name']} (Room {user['room_no']}) will receive your parcel. "
                             f"Delivery code: {otp} — share it with them once you collect it back.")
    log_activity(user["id"], "Accepted parcel request", f"Request #{req_id}")
    db.commit()
    flash("You accepted this request. Collect the parcel and hand it to the owner using the delivery code.", "success")
    return redirect(url_for("my_requests"))


@app.route("/parcels/mine")
@login_required("student")
def my_requests():
    user = current_user()
    db = get_db()
    posted = db.execute(
        "SELECT pr.*, u.name AS receiver_name, u.room_no AS receiver_room FROM parcel_requests pr "
        "LEFT JOIN users u ON u.id = pr.receiver_id WHERE pr.owner_id=? ORDER BY pr.created_at DESC",
        (user["id"],),
    ).fetchall()
    helping = db.execute(
        "SELECT pr.*, u.name AS owner_name, u.room_no AS owner_room FROM parcel_requests pr "
        "JOIN users u ON u.id = pr.owner_id WHERE pr.receiver_id=? ORDER BY pr.created_at DESC",
        (user["id"],),
    ).fetchall()
    return render_template("my_requests.html", posted=posted, helping=helping)


@app.route("/parcels/<int:req_id>/confirm", methods=["POST"])
@login_required("student")
def parcel_confirm(req_id):
    """Owner enters the OTP the receiver gave them -> receiver earns points."""
    user = current_user()
    db = get_db()
    req = db.execute("SELECT * FROM parcel_requests WHERE id=?", (req_id,)).fetchone()

    if not req or req["owner_id"] != user["id"] or req["status"] != "accepted":
        flash("Invalid request.", "error")
        return redirect(url_for("my_requests"))

    entered_otp = request.form.get("otp", "").strip()
    if entered_otp != req["otp_code"]:
        flash("Incorrect delivery code. Ask your receiver to confirm the code.", "error")
        return redirect(url_for("my_requests"))

    # Anti-gaming: cap points a receiver can earn per day
    earned_today = points_earned_today(req["receiver_id"])
    award = POINTS_PER_DELIVERY if earned_today < DAILY_EARN_CAP else 0

    db.execute(
        "UPDATE parcel_requests SET status='delivered', delivered_at=? WHERE id=?",
        (now_str(), req_id),
    )
    db.execute(
        "UPDATE users SET points = points + ? WHERE id=?", (award, req["receiver_id"])
    )
    db.execute(
        "UPDATE users SET points = points - ? WHERE id=?",
        (POINTS_COST_PER_REQUEST, user["id"]),
    )
    notify(req["receiver_id"], f"Delivery confirmed! You earned {award} point(s).")
    log_activity(user["id"], "Confirmed parcel delivery", f"Request #{req_id}")
    log_activity(req["receiver_id"], "Delivered parcel & earned points", f"+{award} pts")
    db.commit()
    flash("Delivery confirmed. Points awarded to your helper.", "success")
    return redirect(url_for("my_requests"))


@app.route("/parcels/<int:req_id>/cancel", methods=["POST"])
@login_required("student")
def parcel_cancel(req_id):
    user = current_user()
    db = get_db()
    req = db.execute("SELECT * FROM parcel_requests WHERE id=?", (req_id,)).fetchone()
    if req and req["owner_id"] == user["id"] and req["status"] == "open":
        db.execute("UPDATE parcel_requests SET status='cancelled' WHERE id=?", (req_id,))
        db.commit()
        flash("Request cancelled.", "success")
    return redirect(url_for("my_requests"))


# --------------------------------------------------------------------------- #
# MODULE 2: Hostel Visitor Management
# --------------------------------------------------------------------------- #
@app.route("/visitors/new", methods=["GET", "POST"])
@login_required("student")
def visitor_new():
    user = current_user()
    if request.method == "POST":
        visitor_name = request.form["visitor_name"].strip()
        relation = request.form["relation"].strip()
        expected_time = request.form["expected_time"].strip()
        purpose = request.form.get("purpose", "").strip()

        db = get_db()
        db.execute(
            "INSERT INTO visitor_requests (student_id, visitor_name, relation, expected_time, purpose, status, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (user["id"], visitor_name, relation, expected_time, purpose, "pending", now_str()),
        )
        log_activity(user["id"], "Submitted visitor request", visitor_name)
        wardens = db.execute("SELECT id FROM users WHERE role='warden'").fetchall()
        for w in wardens:
            notify(w["id"], f"New visitor request from {user['name']} (Room {user['room_no']}) for {visitor_name}.")
        db.commit()
        flash("Visitor request submitted to the warden for approval.", "success")
        return redirect(url_for("visitor_list"))

    return render_template("visitor_new.html")


@app.route("/visitors")
@login_required("student")
def visitor_list():
    user = current_user()
    db = get_db()
    requests_ = db.execute(
        "SELECT * FROM visitor_requests WHERE student_id=? ORDER BY created_at DESC",
        (user["id"],),
    ).fetchall()
    return render_template("visitor_list.html", requests=requests_)


@app.route("/warden")
@login_required("warden")
def warden_dashboard():
    db = get_db()
    pending = db.execute(
        "SELECT vr.*, u.name AS student_name, u.room_no FROM visitor_requests vr "
        "JOIN users u ON u.id = vr.student_id WHERE vr.status='pending' ORDER BY vr.created_at ASC"
    ).fetchall()
    decided = db.execute(
        "SELECT vr.*, u.name AS student_name, u.room_no FROM visitor_requests vr "
        "JOIN users u ON u.id = vr.student_id WHERE vr.status!='pending' ORDER BY vr.decided_at DESC LIMIT 10"
    ).fetchall()
    stats = {
        "total_students": db.execute("SELECT COUNT(*) c FROM users WHERE role='student'").fetchone()["c"],
        "pending_visitors": len(pending),
        "open_parcels": db.execute("SELECT COUNT(*) c FROM parcel_requests WHERE status='open'").fetchone()["c"],
        "delivered_parcels": db.execute("SELECT COUNT(*) c FROM parcel_requests WHERE status='delivered'").fetchone()["c"],
    }
    return render_template("warden_dashboard.html", pending=pending, decided=decided, stats=stats)


@app.route("/warden/visitors/<int:req_id>/decide", methods=["POST"])
@login_required("warden")
def warden_decide(req_id):
    decision = request.form.get("decision")  # 'approved' or 'declined'
    warden = current_user()
    db = get_db()
    vr = db.execute("SELECT * FROM visitor_requests WHERE id=?", (req_id,)).fetchone()
    if not vr or vr["status"] != "pending":
        flash("Request already handled.", "error")
        return redirect(url_for("warden_dashboard"))

    if decision not in ("approved", "declined"):
        flash("Invalid decision.", "error")
        return redirect(url_for("warden_dashboard"))

    db.execute(
        "UPDATE visitor_requests SET status=?, warden_id=?, decided_at=? WHERE id=?",
        (decision, warden["id"], now_str(), req_id),
    )
    msg = (
        f"Your visitor request for {vr['visitor_name']} was APPROVED. Gate/security notified."
        if decision == "approved"
        else f"Your visitor request for {vr['visitor_name']} was DECLINED by the warden."
    )
    notify(vr["student_id"], msg)
    log_activity(warden["id"], f"Visitor request {decision}", f"{vr['visitor_name']} (Req #{req_id})")
    db.commit()
    flash(f"Request {decision}.", "success")
    return redirect(url_for("warden_dashboard"))


@app.route("/warden/activity")
@login_required("warden")
def warden_activity():
    db = get_db()
    logs = db.execute(
        "SELECT al.*, u.name, u.role FROM activity_log al JOIN users u ON u.id = al.user_id "
        "ORDER BY al.created_at DESC LIMIT 100"
    ).fetchall()
    return render_template("activity_log.html", logs=logs)


# --------------------------------------------------------------------------- #
# Shared: notifications, profile
# --------------------------------------------------------------------------- #
@app.route("/notifications")
@login_required()
def notifications_page():
    user = current_user()
    db = get_db()
    notes = db.execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC", (user["id"],)
    ).fetchall()
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user["id"],))
    db.commit()
    return render_template("notifications.html", notes=notes)


@app.route("/profile")
@login_required()
def profile():
    user = current_user()
    db = get_db()
    activity = db.execute(
        "SELECT * FROM activity_log WHERE user_id=? ORDER BY created_at DESC LIMIT 20",
        (user["id"],),
    ).fetchall()
    return render_template("profile.html", activity=activity)


# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        init_db()
    else:
        init_db()  # safe: CREATE TABLE IF NOT EXISTS
    app.run(debug=True)
