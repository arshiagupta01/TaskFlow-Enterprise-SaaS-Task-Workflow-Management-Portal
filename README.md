# TaskFlow - Enterprise SaaS Task & Workflow Management Portal

TaskFlow is a multi-tenant-ready, full-stack task management portal built with Flask, SQLite, and a responsive semantic HTML interface.

## Features

- Secure registration, login, logout, password hashing, and HTTP-only sessions
- Admin/member roles with protected API routes
- Task CRUD, archive workflow, priorities, statuses, and deadlines
- Audit log for task field changes
- Validated multipart attachments
- Live keyword, status, priority, and deadline filtering
- CSRF protection and security headers
- SQLite foreign keys, WAL mode, busy timeout, and indexed query fields

## Architecture

```text
Browser
  | HTML / Fetch JSON
  v
Flask app
  |-- routes/auth.py       Authentication, CSRF, RBAC
  |-- routes/tasks.py      Dashboard route
  |-- routes/api.py        Task, attachment, and audit APIs
  |-- database.py          SQLite schema and connection lifecycle
  v
SQLite WAL database + upload directory
```

## Local setup

```powershell
cd D:\DBERT\TaskFlow-Enterprise-SaaS-Task-Workflow-Management-Portal
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open `http://localhost:5000`. The first registered account becomes the administrator.

Set `SECRET_KEY`, `DATABASE`, `UPLOAD_FOLDER`, and `SESSION_COOKIE_SECURE=true` in production.

## API reference

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/auth/csrf` | Obtain CSRF token |
| POST | `/auth/register` | Register user |
| POST | `/auth/login` | Login |
| POST | `/auth/logout` | Logout |
| GET | `/api/tasks` | Search/filter tasks |
| POST | `/api/tasks` | Create task |
| PATCH | `/api/tasks/<id>` | Update or archive task |
| POST | `/api/tasks/<id>/attachments` | Upload attachment |
| GET | `/api/tasks/<id>/attachments` | List attachments |
| GET | `/api/attachments/<id>` | Download attachment |
| GET | `/api/tasks/<id>/activity` | View audit history |

Filter task results with `q`, `status`, `priority`, `from`, `to`, and `archived=true`.

## Database schema

- `users`: id, email, password_hash, name, role, created_at
- `tasks`: id, title, description, status, priority, deadline, archived, assignee_id, created_by, timestamps
- `activity_log`: id, task_id, user_id, field, previous_value, new_value, created_at
- `attachments`: id, task_id, original_name, stored_name, mime_type, size_bytes, uploaded_by, created_at

## Tests

```powershell
python -m pytest -q
```

## Production deployment

Deploy behind HTTPS on Render, Railway, or AWS EC2. Set the environment variables, use a persistent disk for `instance/` and uploads, run Gunicorn, and terminate TLS at the platform or reverse proxy.

```text
gunicorn app:create_app()
```
