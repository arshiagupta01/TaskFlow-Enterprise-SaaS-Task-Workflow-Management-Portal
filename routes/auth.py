import secrets
import re
from functools import wraps

from flask import Blueprint, g, jsonify, request, session

from database import get_db
from extensions import bcrypt, limiter

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def get_csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def csrf_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            supplied = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
            if not supplied or not secrets.compare_digest(supplied, get_csrf_token()):
                return jsonify(error="Invalid or missing CSRF token"), 403
        return view(*args, **kwargs)
    return wrapped


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user:
            return jsonify(error="Authentication required"), 401
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user["role"] != "admin":
            return jsonify(error="Administrator role required"), 403
        return view(*args, **kwargs)
    return wrapped


@auth_bp.get("/csrf")
def csrf():
    return jsonify(csrfToken=get_csrf_token())


@auth_bp.post("/register")
@limiter.limit("5 per minute")
@csrf_required
def register():
    data = request.get_json(silent=True) or request.form
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    if len(name) < 2 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify(error="A valid name and email are required"), 400
    if len(password) < 12:
        return jsonify(error="Password must be at least 12 characters"), 400

    db = get_db()
    if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        return jsonify(error="Email is already registered"), 409
    role = "admin" if db.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None else "member"
    password_hash = bcrypt.generate_password_hash(password).decode("utf-8")
    cursor = db.execute(
        "INSERT INTO users (email, password_hash, name, role) VALUES (?, ?, ?, ?)",
        (email, password_hash, name, role),
    )
    db.commit()
    session.clear()
    session["user_id"] = cursor.lastrowid
    session.permanent = True
    get_csrf_token()
    return jsonify(user={"id": cursor.lastrowid, "email": email, "name": name, "role": role}), 201


@auth_bp.post("/login")
@limiter.limit("10 per minute")
@csrf_required
def login():
    data = request.get_json(silent=True) or request.form
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if not user or not bcrypt.check_password_hash(user["password_hash"], password):
        return jsonify(error="Invalid email or password"), 401
    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True
    get_csrf_token()
    return jsonify(user={"id": user["id"], "email": user["email"], "name": user["name"], "role": user["role"]})


@auth_bp.post("/logout")
@csrf_required
def logout():
    session.clear()
    return jsonify(ok=True)
