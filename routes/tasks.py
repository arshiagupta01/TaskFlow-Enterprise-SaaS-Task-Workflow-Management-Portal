from flask import Blueprint, render_template

tasks_bp = Blueprint("tasks", __name__)


@tasks_bp.get("/dashboard")
def dashboard():
    return render_template("dashboard.html")
