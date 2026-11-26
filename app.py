import os

import psycopg2
from flask import Flask, jsonify, render_template, request, session
from psycopg2.extras import RealDictCursor
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "preview-fallback-secret")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False,
)


def get_connection():
    database_url = os.environ.get("DATABASE_URL")
    if database_url:
        return psycopg2.connect(database_url)
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "db"),
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ.get("DB_NAME", "quicknotes"),
        user=os.environ.get("DB_USER", "quicknotes"),
        password=os.environ.get("DB_PASSWORD", "quicknotes"),
    )


def init_db():
    """Create the application tables; safe to call repeatedly."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            # Gunicorn imports this module in several workers at once. Serialize
            # schema creation so PostgreSQL's implicit SERIAL sequence types do
            # not race while each worker executes CREATE TABLE IF NOT EXISTS.
            cur.execute("SELECT pg_advisory_xact_lock(729184203)")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS notes (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    tag TEXT NOT NULL DEFAULT 'general',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
        conn.commit()
    finally:
        conn.close()


def json_body():
    return request.get_json(silent=True) or {}


def login_required_response():
    if "user_id" not in session:
        return jsonify(error="Authentication required"), 401
    return None


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/health")
def health():
    try:
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
            return jsonify(status="ok", database="postgresql"), 200
        finally:
            conn.close()
    except Exception:
        return jsonify(status="unavailable", database="postgresql"), 503


@app.post("/api/register")
def register():
    data = json_body()
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password.strip():
        return jsonify(error="Username and password are required"), 400
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO users (username, password_hash) VALUES (%s, %s) RETURNING id, username",
                (username, generate_password_hash(password)),
            )
            user = cur.fetchone()
        conn.commit()
    except psycopg2.IntegrityError:
        conn.rollback()
        return jsonify(error="That username is already taken"), 409
    finally:
        conn.close()
    session.clear()
    session.update(user_id=user["id"], username=user["username"])
    return jsonify(user={"id": user["id"], "username": user["username"]}), 201


@app.post("/api/login")
def login():
    data = json_body()
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    if not username or not password:
        return jsonify(error="Username and password are required"), 400
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id, username, password_hash FROM users WHERE username = %s", (username,))
            user = cur.fetchone()
    finally:
        conn.close()
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify(error="Invalid username or password"), 401
    session.clear()
    session.update(user_id=user["id"], username=user["username"])
    return jsonify(user={"id": user["id"], "username": user["username"]}), 200


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(status="ok"), 200


@app.get("/api/me")
def me():
    if "user_id" not in session:
        return jsonify(error="Authentication required"), 401
    return jsonify(user={"id": session["user_id"], "username": session["username"]})


@app.get("/api/notes")
def list_notes():
    denied = login_required_response()
    if denied:
        return denied
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT id, title, tag, created_at FROM notes WHERE user_id = %s ORDER BY created_at DESC, id DESC",
                (session["user_id"],),
            )
            notes = cur.fetchall()
        return jsonify(notes=[dict(note) for note in notes])
    finally:
        conn.close()


@app.post("/api/notes")
def create_note():
    denied = login_required_response()
    if denied:
        return denied
    data = json_body()
    title = str(data.get("title", "")).strip()
    tag = str(data.get("tag", "general")).strip() or "general"
    if not title:
        return jsonify(error="A note title is required"), 400
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "INSERT INTO notes (user_id, title, tag) VALUES (%s, %s, %s) RETURNING id, title, tag, created_at",
                (session["user_id"], title, tag),
            )
            note = cur.fetchone()
        conn.commit()
        return jsonify(note=dict(note)), 201
    finally:
        conn.close()


@app.delete("/api/notes/<int:note_id>")
def delete_note(note_id):
    denied = login_required_response()
    if denied:
        return denied
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM notes WHERE id = %s AND user_id = %s", (note_id, session["user_id"]))
            deleted = cur.rowcount
        conn.commit()
        if not deleted:
            return jsonify(error="Note not found"), 404
        return jsonify(status="ok"), 200
    finally:
        conn.close()


try:
    init_db()
except Exception as exc:
    # Gunicorn imports this module too; a temporary database outage should not
    # prevent the web process from starting. Deployments can also run init_db explicitly.
    app.logger.warning("Database initialization deferred: %s", exc)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
