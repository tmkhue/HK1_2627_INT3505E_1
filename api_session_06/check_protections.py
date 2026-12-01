"""Run curl smoke tests against an isolated local instance of the API."""

import json
import logging
import os
from pathlib import Path
import secrets
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

from werkzeug.serving import make_server


def make_request(curl, base_url, method, path, status, *, token=None, body=None):
    command = [curl, "--noproxy", "*", "--silent", "--show-error", "--max-time", "5",
               "--include", "--request", method, f"{base_url}{path}"]
    if token:
        command.extend(["--header", f"Authorization: Bearer {token}"])
    if body is not None:
        command.extend(["--header", "Content-Type: application/json", "--data-binary", "@-"])
        if not isinstance(body, str):
            body = json.dumps(body)
    result = subprocess.run(
        command, input=body, capture_output=True, text=True, encoding="utf-8", check=True
    )
    raw_headers, _, raw_body = result.stdout.partition("\n\n")
    status_line, *header_lines = raw_headers.splitlines()
    actual = int(status_line.split()[1])
    assert actual == status, f"{method} {path}: expected {status}, got {actual}"
    headers = dict(line.lower().split(": ", 1) for line in header_lines)
    data = json.loads(raw_body) if raw_body else None
    if status >= 400:
        assert headers["content-type"] == "application/problem+json"
        assert data["status"] == status
    return headers, data


def check_api(curl, base_url, fixture_password):
    def request(method, path, status, **kwargs):
        return make_request(curl, base_url, method, path, status, **kwargs)

    def login(email, password):
        return request("POST", "/v1/auth/login", 200, body={"email": email, "password": password})[1]

    headers, _ = request("GET", "/v1/posts/post_99a8b7c6", 401)
    assert headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert headers["x-frame-options"] == "deny"
    assert headers["x-content-type-options"] == "nosniff"
    print("PASS Talisman: CSP, DENY and nosniff on an HTTP 401 response.")

    admin = login("admin@example.com", "admin123")
    writer = login("writer@example.com", fixture_password)["access_token"]
    reader = login("reader@example.com", fixture_password)["access_token"]
    token = admin["access_token"]
    request("POST", "/v1/auth/refresh", 403, token=token)
    request("POST", "/v1/auth/refresh", 200, token=admin["refresh_token"])
    request("POST", "/v1/posts", 403, token=reader, body={"content": "Read only"})
    print("PASS JWT and scopes: no token 401, wrong token type 403, missing write scope 403.")

    request("POST", "/v1/posts", 400, token=token, body="{")
    request("POST", "/v1/posts", 400, token=token, body=[])
    request("POST", "/v1/posts", 413, token=token, body={"content": "x" * 17000})
    for body in ({"content": 123}, {"content": "  "}, {"content": "x" * 1001},
                 {"content": "text", "author_id": "99"}):
        request("POST", "/v1/posts", 422, token=token, body=body)
    print("PASS validation: malformed/non-object JSON 400, oversized body 413, invalid fields 422.")

    created_headers, created = request("POST", "/v1/posts", 201, token=token, body={"content": "First post"})
    post_path = f"/v1/posts/{created['id']}"
    assert created_headers["location"] == post_path
    assert request("GET", post_path, 200, token=reader)[1]["content"] == "First post"
    request("PATCH", post_path, 403, token=writer, body={"content": "Wrong owner"})
    request("DELETE", post_path, 403, token=writer)
    request("PATCH", post_path, 422, token=token, body={"content": ""})
    assert request("PATCH", post_path, 200, token=token, body={"content": "Edited"})[1]["content"] == "Edited"
    request("DELETE", post_path, 204, token=token)
    request("GET", post_path, 404, token=token)
    print("PASS CRUD: 201, 200, 200, 204, then 404. Non-owner writes return 403.")

    for _ in range(7):
        request("POST", "/v1/auth/login", 401, body={"email": "admin@example.com", "password": "incorrect"})
    headers, _ = request("POST", "/v1/auth/login", 429, body={"email": "admin@example.com", "password": "incorrect"})
    assert headers["x-ratelimit-limit"] == "10"
    assert headers["x-ratelimit-remaining"] == "0"
    assert int(headers["retry-after"]) > 0
    print("PASS Flask-Limiter: login request #11 returned 429 with Retry-After.")


def main():
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if curl is None:
        raise SystemExit("Install curl before running this check.")
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with TemporaryDirectory(prefix="api-session-06-curl-") as directory:
        os.environ.update(
            FLASK_SECRET_KEY=secrets.token_hex(32),
            JWT_SECRET_KEY=secrets.token_hex(32),
            DATABASE_PATH=str(Path(directory) / "app.db"),
            FORCE_HTTPS="0",
            RATELIMIT_STORAGE_URI="memory://",
        )
        from app import app, get_db, init_db, password_hasher

        init_db()
        fixture_password = secrets.token_hex(16)
        with app.app_context(), get_db() as db:
            # Exercise the role upgrade for databases created before Bài 2.
            db.execute("UPDATE roles SET scopes = 'auth:refresh,posts:read' WHERE id IN (1, 2)")
            reader_role = db.execute("INSERT INTO roles (name, scopes) VALUES (?, ?)",
                                     ("reader", "posts:read")).lastrowid
            password_hash = password_hasher.hash(fixture_password)
            for email, role_id in (("writer@example.com", 2), ("reader@example.com", reader_role)):
                user_id = db.execute("INSERT INTO users (email, pwd_hash) VALUES (?, ?)",
                                     (email, password_hash)).lastrowid
                db.execute("INSERT INTO user_roles (user_id, role_id) VALUES (?, ?)", (user_id, role_id))
        init_db()

        server = make_server("127.0.0.1", 0, app)
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            check_api(curl, f"http://127.0.0.1:{server.server_port}", fixture_password)
        finally:
            server.shutdown()
            worker.join()
            server.server_close()


if __name__ == "__main__":
    main()
