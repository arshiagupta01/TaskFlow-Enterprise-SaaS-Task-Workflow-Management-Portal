import os
from flask import Flask, g, jsonify, render_template

from database import close_db, init_db
from extensions import bcrypt, limiter
from routes.auth import auth_bp
from routes.tasks import tasks_bp
from routes.api import api_bp


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "development-only-change-me"),
        DATABASE=os.environ.get("DATABASE", os.path.join(app.instance_path, "task_manager.db")),
        UPLOAD_FOLDER=os.environ.get("UPLOAD_FOLDER", os.path.join(app.instance_path, "uploads")),
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true",
        PERMANENT_SESSION_LIFETIME=60 * 60 * 8,
    )
    if config:
        app.config.update(config)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    bcrypt.init_app(app)
    limiter.init_app(app)
    app.teardown_appcontext(close_db)
    init_db(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.before_request
    def load_current_user():
        from database import get_db
        import flask

        g.user = None
        user_id = flask.session.get("user_id")
        if user_id:
            g.user = get_db().execute(
                "SELECT id, email, name, role FROM users WHERE id = ?", (user_id,)
            ).fetchone()

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; font-src 'self'; object-src 'none'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.context_processor
    def inject_auth():
        return {"csrf_token": lambda: __import__("routes.auth", fromlist=["get_csrf_token"]).get_csrf_token()}

    @app.route("/")
    def index():
        if not g.user:
            return render_template("login.html")
        return render_template("dashboard.html")

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="File exceeds the 10 MB upload limit"), 413

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
