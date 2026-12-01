"""Social Network API matching openapi_spec.yaml."""

from datetime import timedelta
from email.utils import parseaddr
from functools import wraps
import os
from pathlib import Path
import re
from secrets import token_hex
import sqlite3
from uuid import uuid4

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from flask import Flask, g, jsonify, request, url_for
from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    create_refresh_token,
    current_user,
    get_jwt,
    jwt_required,
)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_talisman import Talisman
from werkzeug.exceptions import BadRequest


def get_secret_key(name):
    value = os.environ.get(name)
    if value:
        return value
    if __name__ == "__main__":
        return token_hex(32)
    raise RuntimeError(f"Set {name} before importing the Flask app.")


app = Flask(__name__)
app.config.update(
    SECRET_KEY=get_secret_key("FLASK_SECRET_KEY"),
    JWT_SECRET_KEY=get_secret_key("JWT_SECRET_KEY"),
    JWT_ALGORITHM="HS256",
    JWT_ACCESS_TOKEN_EXPIRES=timedelta(seconds=900),
    JWT_REFRESH_TOKEN_EXPIRES=timedelta(days=30),
    MAX_CONTENT_LENGTH=16 * 1024,
)
jwt = JWTManager(app)
Talisman(
    app,
    force_https=os.environ.get("FORCE_HTTPS") == "1",
    frame_options="DENY",
    content_security_policy={"default-src": "'none'", "frame-ancestors": "'none'"},
)
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["60 per minute"],
    headers_enabled=True,
    storage_uri=os.environ.get("RATELIMIT_STORAGE_URI", "memory://"),
)

DB_NAME = os.environ.get("DATABASE_PATH", Path(__file__).with_name("app.db"))
password_hasher = PasswordHasher(type=Type.ID)

def problem(status, title, detail):
    response = jsonify({
        "type": "about:blank",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.path,
    })
    response.status_code = status
    response.content_type = "application/problem+json"
    return response

@app.errorhandler(429)
def rate_limit_exceeded(_error):
    return problem(429, "Too Many Requests", "Rate limit exceeded.")


@app.errorhandler(413)
def body_too_large(_error):
    return problem(413, "Content Too Large", "Request body must be at most 16 KiB.")

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_NAME)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

# Dọn dẹp tài nguyên kết nối cơ sở dữ liệu khi 1 http request kết thúc, bất kể thành công hay thất bại
@app.teardown_appcontext
def close_db(_exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                pwd_hash TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                scopes TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS user_roles (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                PRIMARY KEY (user_id, role_id)
            );
            CREATE TABLE IF NOT EXISTS posts (
                id TEXT PRIMARY KEY,
                author_id INTEGER NOT NULL REFERENCES users(id),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                likes_count INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS revoked_tokens (
                jti TEXT PRIMARY KEY,
                revoked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)

        # Demo account: admin@example.com / admin123
        default_scopes = "auth:refresh,posts:read,posts:write"
        db.execute("INSERT OR IGNORE INTO roles (id, name, scopes) VALUES (?, ?, ?)",
                   (1, "admin", default_scopes))
        db.execute("INSERT OR IGNORE INTO roles (id, name, scopes) VALUES (?, ?, ?)",
                   (2, "user", default_scopes))
        # Upgrade existing built-in roles that still have the original scopes.
        db.execute(
            """UPDATE roles SET scopes = ?
               WHERE ((id = 1 AND name = 'admin') OR (id = 2 AND name = 'user'))
                 AND scopes = 'auth:refresh,posts:read'""",
            (default_scopes,),
        )
        existing = db.execute("SELECT id FROM users WHERE email = ?", ("admin@example.com",)).fetchone()
        if existing is None:
            pwd_hash = password_hasher.hash("admin123")
            cursor = db.execute("INSERT INTO users (email, pwd_hash) VALUES (?, ?)",
                                ("admin@example.com", pwd_hash))
            user_id = cursor.lastrowid
        else:
            user_id = existing["id"]
        db.execute("INSERT OR IGNORE INTO user_roles (user_id, role_id) VALUES (?, 1)", (user_id,))
        db.execute("INSERT OR IGNORE INTO posts (id, author_id, content, likes_count) VALUES (?, ?, ?, ?)",
                   ("post_99a8b7c6", user_id, "Hôm nay thời tiết thật đẹp!", 42))
        db.commit()

def user_permissions(user_id):
    rows = get_db().execute("""
        SELECT r.name, r.scopes FROM roles r
        JOIN user_roles ur ON ur.role_id = r.id
        WHERE ur.user_id = ?
    """, (user_id,)).fetchall()
    roles, scopes = set(), set()
    for row in rows:
        roles.add(row["name"])
        scopes.update(scope.strip() for scope in row["scopes"].split(",") if scope.strip())
    return sorted(roles), sorted(scopes)

# Kích hoạt khi client gửi đến route yêu cầu đăng nhập nhưng không có Authorization header, token
@jwt.unauthorized_loader
def missing_token(_reason):
    return problem(401, "Unauthorized", "A bearer token is required.")

# kích hoạt khi client gửi đến route yêu cầu đăng nhập nhưng token không hợp lệ
@jwt.invalid_token_loader
def invalid_token(reason):
    # flask-jwt-extended reports an access token used on a refresh-only route
    # as an invalid token; the API contract classifies that as forbidden.
    if "refresh token" in reason.lower() or "only refresh" in reason.lower():
        return problem(403, "Forbidden", "A refresh token is required for this endpoint.")
    return problem(401, "Unauthorized", "Token is invalid.")

@jwt.expired_token_loader
def expired_token(_header, _payload):
    return problem(401, "Unauthorized", "Token has expired.")

@jwt.user_lookup_loader
def load_active_user(_header, payload):
    return get_db().execute(
        "SELECT id FROM users WHERE id = ? AND is_active = 1", (payload["sub"],)
    ).fetchone()


@jwt.user_lookup_error_loader
def inactive_user(_header, _payload):
    return problem(401, "Unauthorized", "Token user is not active.")

# tự động chạy mỗi khi client gửi 1 token hợp lệ đến endpoint có bảo vệ
@jwt.token_in_blocklist_loader
def is_token_revoked(_header, payload):
    return get_db().execute(
        "SELECT 1 FROM revoked_tokens WHERE jti = ?", (payload.get("jti"),)
    ).fetchone() is not None

def revoke_token(jti):
    """Revoke a JWT by its jti; call this from logout or account-disable flows."""
    get_db().execute("INSERT OR IGNORE INTO revoked_tokens (jti) VALUES (?)", (jti,))
    get_db().commit()

# kiểm tra người dùng có đc cấp quyền (scope: delete, read, write,...)
def require_scope(scope):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if scope not in get_jwt().get("scopes", []):
                return problem(403, "Forbidden", f"Required scope: {scope}")
            return view(*args, **kwargs)
        return wrapped
    return decorate

# đảm bảo dữ liệu gửi lên là JSON object
def parse_json_object():
    if not request.is_json:
        return None, problem(400, "Bad Request", "Request body must be JSON.")
    try:
        data = request.get_json(silent=False)
    except (BadRequest, RecursionError):
        return None, problem(400, "Bad Request", "Malformed JSON request body.")
    if not isinstance(data, dict):
        return None, problem(400, "Bad Request", "JSON request body must be an object.")
    return data, None

def valid_text(value, max_length):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= max_length
        and not re.search(r"[\ud800-\udfff]", value)
    )


def valid_email(value):
    return (
        valid_text(value, 254)
        and parseaddr(value)[1] == value
        and bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value))
    )

@app.post("/v1/auth/login")
@limiter.limit("10 per minute")
def login():
    data, error = parse_json_object()
    if error:
        return error
    email, password = data.get("email"), data.get("password")
    if not valid_email(email) or not valid_text(password, 1024):
        return problem(422, "Validation Error", "A valid email and a password of 1–1024 characters are required.")

    user = get_db().execute(
        "SELECT id, pwd_hash, is_active FROM users WHERE email = ?", (email.lower(),)
    ).fetchone()
    if user is None or not user["is_active"]:
        return problem(401, "Unauthorized", "Invalid email or password.")
    try:
        password_ok = password_hasher.verify(user["pwd_hash"], password)
    except (VerificationError, InvalidHashError):
        password_ok = False
    if not password_ok:
        return problem(401, "Unauthorized", "Invalid email or password.")

    roles, scopes = user_permissions(user["id"])
    access = create_access_token(
        identity=str(user["id"]), additional_claims={"roles": roles, "scopes": scopes}
    )
    refresh = create_refresh_token(
        identity=str(user["id"]),
        additional_claims={"roles": roles, "scopes": ["auth:refresh"]},
    )
    return jsonify(access_token=access, refresh_token=refresh,
                   token_type="Bearer", expires_in=900), 200

@app.post("/v1/auth/refresh")
@limiter.limit("30 per minute")
@jwt_required(refresh=True)
@require_scope("auth:refresh")
def refresh_token():
    user_id = current_user["id"]
    roles, scopes = user_permissions(user_id)
    access = create_access_token(
        identity=str(user_id), additional_claims={"roles": roles, "scopes": scopes}
    )
    return jsonify(access_token=access, token_type="Bearer", expires_in=900), 200

def find_post(db, post_id):
    return db.execute("""
        SELECT id, author_id, content, created_at, likes_count
        FROM posts WHERE id = ?
    """, (post_id,)).fetchone()


def post_response(post):
    return jsonify({**dict(post), "author_id": str(post["author_id"])})


def validate_post_content():
    data, error = parse_json_object()
    if error:
        return None, error
    if data.keys() != {"content"}:
        return None, problem(422, "Validation Error", "Only the content field is accepted and it is required.")
    content = data["content"]
    if not valid_text(content, 1000) or not content.strip():
        return None, problem(422, "Validation Error", "Content must be a non-blank string of at most 1000 characters.")
    return content, None


def post_write_denied(db, post_id):
    if find_post(db, post_id) is None:
        return problem(404, "Not Found", "Post not found.")
    return problem(403, "Forbidden", "Only the author can modify this post.")


@app.post("/v1/posts")
@jwt_required()
@require_scope("posts:write")
def create_post():
    content, error = validate_post_content()
    if error:
        return error
    post_id = f"post_{uuid4().hex}"
    with get_db() as db:
        db.execute("INSERT INTO posts (id, author_id, content) VALUES (?, ?, ?)",
                   (post_id, current_user["id"], content))
        post = find_post(db, post_id)
    response = post_response(post)
    response.status_code = 201
    response.headers["Location"] = url_for("get_post", post_id=post_id)
    return response


@app.get("/v1/posts/<string:post_id>")
@jwt_required()
@require_scope("posts:read")
def get_post(post_id):
    post = find_post(get_db(), post_id)
    if post is None:
        return problem(404, "Not Found", "Post not found.")
    return post_response(post)


@app.patch("/v1/posts/<string:post_id>")
@jwt_required()
@require_scope("posts:write")
def update_post(post_id):
    content, error = validate_post_content()
    if error:
        return error
    with get_db() as db:
        updated = db.execute("UPDATE posts SET content = ? WHERE id = ? AND author_id = ?",
                             (content, post_id, current_user["id"]))
        if updated.rowcount == 0:
            return post_write_denied(db, post_id)
        post = find_post(db, post_id)
    return post_response(post)


@app.delete("/v1/posts/<string:post_id>")
@jwt_required()
@require_scope("posts:write")
def delete_post(post_id):
    with get_db() as db:
        deleted = db.execute("DELETE FROM posts WHERE id = ? AND author_id = ?",
                             (post_id, current_user["id"]))
        if deleted.rowcount == 0:
            return post_write_denied(db, post_id)
    return "", 204

@app.errorhandler(500)
def internal_error(_error):
    return problem(500, "Internal Server Error", "An unexpected server error occurred.")

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000)
