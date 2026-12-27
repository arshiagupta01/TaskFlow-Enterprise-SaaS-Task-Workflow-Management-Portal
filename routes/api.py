import os
import uuid
from pathlib import Path
from werkzeug.utils import secure_filename

from flask import Blueprint, g, jsonify, request, current_app, send_from_directory

from database import get_db
from routes.auth import admin_required, csrf_required, login_required

api_bp = Blueprint("api", __name__)

ALLOWED_MIME_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "application/pdf": ".pdf",
    "text/plain": ".txt",
}


def task_dict(row):
    return {
        "id": row["id"], "title": row["title"], "description": row["description"],
        "status": row["status"], "priority": row["priority"], "deadline": row["deadline"],
        "archived": bool(row["archived"]), "assignee_id": row["assignee_id"],
        "created_by": row["created_by"], "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def log_change(db, task_id, field, previous, new):
    db.execute(
        "INSERT INTO activity_log (task_id, user_id, field, previous_value, new_value) VALUES (?, ?, ?, ?, ?)",
        (task_id, g.user["id"], field, str(previous) if previous is not None else None,
         str(new) if new is not None else None),
    )


@api_bp.get("/tasks")
@login_required
def list_tasks():
    db = get_db()
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    priority = request.args.get("priority", "").strip()
    from_date = request.args.get("from", "").strip()
    to_date = request.args.get("to", "").strip()
    include_archived = request.args.get("archived") == "true"

    clauses = [] if include_archived else ["archived = 0"]
    params = []
    if search:
        clauses.append("(title LIKE ? OR description LIKE ?)")
        params.extend([f"%{search}%", f"%{search}%"])
    if status:
        clauses.append("status = ?")
        params.append(status)
    if priority:
        clauses.append("priority = ?")
        params.append(priority)
    if from_date:
        clauses.append("deadline >= ?")
        params.append(from_date)
    if to_date:
        clauses.append("deadline <= ?")
        params.append(to_date)

    sql = "SELECT * FROM tasks"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY CASE WHEN deadline IS NULL THEN 1 ELSE 0 END, deadline, id DESC"
    rows = db.execute(sql, params).fetchall()
    return jsonify([task_dict(row) for row in rows])


@api_bp.post("/tasks")
@login_required
@csrf_required
def create_task():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    if not title:
        return jsonify(error="Title is required"), 400
    status = data.get("status", "Backlog")
    priority = data.get("priority", "Medium")
    if status not in ("Backlog", "In Progress", "In Review", "Completed"):
        return jsonify(error="Invalid status"), 400
    if priority not in ("Low", "Medium", "High", "Critical"):
        return jsonify(error="Invalid priority"), 400
    db = get_db()
    cursor = db.execute(
        """INSERT INTO tasks (title, description, status, priority, deadline, assignee_id, created_by)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (title, str(data.get("description", "")).strip(), status, priority,
         data.get("deadline") or None, data.get("assignee_id"), g.user["id"]),
    )
    task_id = cursor.lastrowid
    log_change(db, task_id, "created", None, title)
    db.commit()
    return jsonify(task_dict(db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone())), 201


@api_bp.patch("/tasks/<int:task_id>")
@login_required
@csrf_required
def update_task(task_id):
    db = get_db()
    row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not row:
        return jsonify(error="Task not found"), 404
    data = request.get_json(silent=True) or {}
    allowed = ("title", "description", "status", "priority", "deadline", "assignee_id", "archived")
    updates = []
    params = []
    for field in allowed:
        if field not in data:
            continue
        value = data[field]
        if field == "archived":
            value = 1 if value else 0
        if field in ("title", "description") and field == "title" and not str(value).strip():
            return jsonify(error="Title is required"), 400
        if (value is not None and str(row[field]) != str(value)) or (value is None and row[field] is not None):
            log_change(db, task_id, field, row[field], value)
        updates.append(f"{field} = ?")
        params.append(value)
    if not updates:
        return jsonify(task_dict(row))
    updates.append("updated_at = CURRENT_TIMESTAMP")
    params.append(task_id)
    db.execute(f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?", params)
    db.commit()
    return jsonify(task_dict(db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()))


@api_bp.post("/tasks/<int:task_id>/attachments")
@login_required
@csrf_required
def upload_attachment(task_id):
    if not get_db().execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone():
        return jsonify(error="Task not found"), 404
    upload = request.files.get("file")
    if not upload or not upload.filename:
        return jsonify(error="File is required"), 400
    mime = upload.mimetype.lower()
    if mime not in ALLOWED_MIME_TYPES:
        return jsonify(error="Unsupported file type"), 415
    upload.stream.seek(0, os.SEEK_END)
    size = upload.stream.tell()
    upload.stream.seek(0)
    if size > 10 * 1024 * 1024:
        return jsonify(error="File exceeds the 10 MB limit"), 413

    original = secure_filename(upload.filename)
    stored = f"{uuid.uuid4().hex}{ALLOWED_MIME_TYPES[mime]}"
    destination = Path(current_app.config["UPLOAD_FOLDER"]) / stored
    upload.save(destination)
    db = get_db()
    cursor = db.execute(
        """INSERT INTO attachments (task_id, original_name, stored_name, mime_type, size_bytes, uploaded_by)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (task_id, original, stored, mime, size, g.user["id"]),
    )
    db.commit()
    return jsonify(id=cursor.lastrowid, name=original, mime_type=mime, size=size), 201


@api_bp.get("/tasks/<int:task_id>/attachments")
@login_required
def list_attachments(task_id):
    rows = get_db().execute(
        "SELECT id, original_name, mime_type, size_bytes, created_at FROM attachments WHERE task_id = ?",
        (task_id,),
    ).fetchall()
    return jsonify([dict(row) for row in rows])


@api_bp.get("/attachments/<int:attachment_id>")
@login_required
def download_attachment(attachment_id):
    row = get_db().execute(
        "SELECT stored_name, original_name, mime_type FROM attachments WHERE id = ?", (attachment_id,)
    ).fetchone()
    if not row:
        return jsonify(error="Attachment not found"), 404
    return send_from_directory(
        current_app.config["UPLOAD_FOLDER"], row["stored_name"],
        as_attachment=True, download_name=row["original_name"], mimetype=row["mime_type"],
    )


@api_bp.get("/tasks/<int:task_id>/activity")
@login_required
def task_activity(task_id):
    rows = get_db().execute(
        """SELECT a.*, u.name AS user_name FROM activity_log a
           LEFT JOIN users u ON u.id = a.user_id
           WHERE a.task_id = ? ORDER BY a.id DESC""", (task_id,)
    ).fetchall()
    return jsonify([dict(row) for row in rows])
