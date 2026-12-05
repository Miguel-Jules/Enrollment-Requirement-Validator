"""Local Project 23 API and optional compiled Flutter Web host."""
import argparse
from contextlib import contextmanager
from functools import partial
import hashlib
import hmac
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import re
import secrets
import sqlite3
import ssl
from threading import Event, Thread
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
LOGGER = logging.getLogger("enrollment")
TTL = 3600
RETRY_DELAY = 3
MAX_ATTEMPTS = 3
MAX_BODY = 8192
ITEM_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{2,31}")
REQUIREMENTS = [
    ("application", "Enrollment application", "Reference for the completed application form."),
    ("record", "Previous academic record", "Reference for the previous school record."),
    ("clearance", "Enrollment clearance", "Reference issued for enrollment clearance."),
]


class Problem(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def now():
    return int(time.time())


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(value, salt=None):
    salt = salt or secrets.token_hex(16)
    fingerprint = hashlib.pbkdf2_hmac("sha256", value.encode(), bytes.fromhex(salt), 300_000)
    return f"{salt}:{fingerprint.hex()}"


@contextmanager
def database(path, write=False):
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            if write:
                connection.execute("BEGIN IMMEDIATE")
            yield connection
    finally:
        connection.close()


def initialize(config):
    config.db.parent.mkdir(parents=True, exist_ok=True)
    with database(config.db) as conn:
        conn.executescript((ROOT / "schema.sql").read_text())
    credentials = []
    with database(config.db, write=True) as conn:
        conn.executemany("INSERT OR IGNORE INTO requirements VALUES(?,?,?)", REQUIREMENTS)
        accounts = [
            ("student", "Demo Student", "student", "ERV_STUDENT_PASSWORD"),
            ("reviewer", "Demo Reviewer", "reviewer", "ERV_REVIEWER_PASSWORD"),
            ("student2", "Demo Student B", "student", "ERV_STUDENT2_PASSWORD"),
        ]
        for username, name, role, key in accounts:
            if conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                continue
            supplied = os.environ.get(key)
            value = supplied or secrets.token_urlsafe(18)
            if len(value) < 12 or len(value) > 128:
                raise SystemExit(f"{key} must contain 12–128 characters")
            cursor = conn.execute(
                "INSERT INTO users(username,name,role,password) VALUES(?,?,?,?)",
                (username, name, role, password_hash(value)),
            )
            if role == "student":
                conn.execute("INSERT INTO cases(student_id,deadline) VALUES(?,?)",
                             (cursor.lastrowid, now() + config.deadline_seconds))
            if not supplied:
                credentials.append((username, value))
    for username, value in credentials:
        print(f"One-time local demo credential for {username}: {value}", flush=True)


def event(conn, case_id, action, message, actor, job=None, attempt=None):
    conn.execute("INSERT INTO events(case_id,at,action,message,actor,job_id,attempt) VALUES(?,?,?,?,?,?,?)",
                 (case_id, now(), action, message, actor, job, attempt))


def current_user(conn, header):
    if not header or not header.startswith("Bearer ") or len(header) > 128:
        raise Problem(401, "Sign in to continue.")
    token = digest(header[7:])
    row = conn.execute(
        "SELECT u.id,u.username,u.name,u.role FROM sessions s JOIN users u ON u.id=s.user_id "
        "WHERE s.token=? AND s.expires>?", (token, now())).fetchone()
    if not row:
        raise Problem(401, "Your session is invalid or expired. Sign in again.")
    return dict(row)


def sign_in(conn, body, ttl):
    username, password = body.get("username"), body.get("password")
    if not isinstance(username, str) or not isinstance(password, str) or not 1 <= len(username) <= 40 or not 1 <= len(password) <= 128:
        raise Problem(400, "Enter a valid username and password.")
    row = conn.execute("SELECT * FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
    stored = row["password"] if row else "00000000000000000000000000000000:" + "0" * 64
    matches = hmac.compare_digest(stored, password_hash(password, stored.split(":")[0]))
    if not matches or not row:
        raise Problem(401, "Username or password is incorrect.")
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM sessions WHERE expires<=?", (now(),))
    conn.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), row["id"], now() + ttl))
    return {"token": token, "user": {key: row[key] for key in ("username", "name", "role")}}


def require_role(user, role):
    if user["role"] != role:
        raise Problem(403, "Your account is not authorized for that action.")


def get_case(conn, case_id, user):
    row = conn.execute(
        "SELECT c.*,u.name AS student FROM cases c JOIN users u ON u.id=c.student_id WHERE c.id=?",
        (case_id,),
    ).fetchone()
    if not row:
        raise Problem(404, "Enrollment case not found.")
    if user["role"] == "student" and row["student_id"] != user["id"]:
        raise Problem(403, "Your account is not authorized to view this case.")
    result = dict(row)
    result["items"] = [dict(item) for item in conn.execute(
        "SELECT r.*,i.value FROM requirements r LEFT JOIN items i ON i.code=r.code AND i.case_id=? "
        "ORDER BY r.rowid", (case_id,)
    )]
    result["events"] = [dict(entry) for entry in conn.execute(
        "SELECT at,action,message,actor,job_id,attempt FROM events WHERE case_id=? ORDER BY id DESC LIMIT 30",
        (case_id,)
    )]
    if user["role"] == "reviewer":
        result["jobs"] = [dict(job) for job in conn.execute(
            "SELECT id,kind,due,attempts,state FROM jobs WHERE case_id=? ORDER BY id", (case_id,)
        )]
    return result


def submit(conn, case_id, user, body, config):
    require_role(user, "student")
    case = get_case(conn, case_id, user)
    if case["status"] == "Complete":
        raise Problem(409, "This case has already been verified.")
    items = body.get("items")
    codes = [r[0] for r in REQUIREMENTS]
    if not isinstance(items, dict) or any(key not in codes for key in items):
        raise Problem(400, "Submit only the listed requirements.")
    if any(not isinstance(value, str) or not ITEM_PATTERN.fullmatch(value) for value in items.values()):
        raise Problem(400, "Use 3–32 letters, numbers, or hyphens for each reference.")
    existing = {item["code"]: item["value"] for item in case["items"] if item["value"]}
    if case["status"] in ("Needs correction", "Ready for review") and items == existing:
        return case
    missing = [title for code, title, _ in REQUIREMENTS if code not in items]
    conn.execute("DELETE FROM items WHERE case_id=?", (case_id,))
    conn.executemany("INSERT INTO items VALUES(?,?,?)", [(case_id, key, value) for key, value in items.items()])
    status = "Needs correction" if missing else "Ready for review"
    feedback = "Missing: " + ", ".join(missing) + "." if missing else None
    conn.execute("UPDATE cases SET status=?,feedback=? WHERE id=?", (status, feedback, case_id))
    if missing:
        for kind, due in (("Reminder", now() + config.reminder_seconds), ("Deadline escalation", case["deadline"])):
            conn.execute(
                "INSERT INTO jobs(case_id,kind,due) VALUES(?,?,?) "
                "ON CONFLICT(case_id,kind) DO UPDATE SET due=excluded.due,attempts=0,state='Pending' "
                "WHERE jobs.state='Cancelled'", (case_id, kind, due),
            )
        event(conn, case_id, "deficiency_detected", feedback, "Validator")
    else:
        conn.execute("UPDATE jobs SET state='Cancelled' WHERE case_id=? AND state IN ('Pending','Retry scheduled','Manual review')", (case_id,))
        event(conn, case_id, "submitted_for_review", "All required references are present. Verification is pending.", "Student")
    return get_case(conn, case_id, user)


def review(conn, case_id, user, body):
    require_role(user, "reviewer")
    case = get_case(conn, case_id, user)
    decision = body.get("decision")
    if decision == "verify" and case["status"] == "Complete":
        return case
    if case["status"] != "Ready for review":
        raise Problem(409, "Only cases ready for review can be verified or returned.")
    if decision == "verify":
        if any(not item["value"] for item in case["items"]):
            raise Problem(409, "All required references must be present.")
        conn.execute("UPDATE cases SET status='Complete', feedback=NULL WHERE id=?", (case_id,))
        event(conn, case_id, "verified", "An authorized reviewer verified the checklist.", "Reviewer")
    elif decision == "return":
        note = body.get("note", "")
        if not isinstance(note, str) or not 3 <= len(note.strip()) <= 200:
            raise Problem(400, "Enter a correction note of 3–200 characters.")
        conn.execute("UPDATE cases SET status='Returned', feedback=? WHERE id=?", (note.strip(), case_id))
        event(conn, case_id, "returned", "An authorized reviewer returned the checklist for correction.", "Reviewer")
    else:
        raise Problem(400, "Select verify or return.")
    return get_case(conn, case_id, user)


def run_jobs(config, limit=20):
    with database(config.db, write=True) as conn:
        rows = conn.execute("SELECT j.*,c.status FROM jobs j JOIN cases c ON c.id=j.case_id "
                            "WHERE j.state IN ('Pending','Retry scheduled') AND j.due<=? "
                            "ORDER BY j.due,j.id LIMIT ?", (now(), limit)).fetchall()
        for job in rows:
            attempt = job["attempts"] + 1
            mode = job["mode"]
            if job["status"] != "Needs correction":
                state, action, message = "Cancelled", "job_cancelled", "Case no longer has missing items."
            elif mode == "permanent" or (mode == "persistent" and attempt >= MAX_ATTEMPTS):
                state, action, message = "Manual review", "manual_review", f"{job['kind']} routed for staff action."
            elif mode == "persistent" or (mode == "transient" and attempt == 1):
                state, action, message = "Retry scheduled", "retry_scheduled", f"{job['kind']} temporarily unavailable."
            else:
                state, action = "Delivered", "job_recovered" if job["attempts"] else "job_delivered"
                message = ("Enrollment deadline passed. Follow-up is requested."
                           if job["kind"] == "Deadline escalation" else "Reminder: complete the missing checklist items.")
            due = now() + RETRY_DELAY if state == "Retry scheduled" else job["due"]
            conn.execute("UPDATE jobs SET state=?,attempts=?,due=? WHERE id=?", (state, attempt, due, job["id"]))
            event(conn, job["case_id"], action, message, "Automation", job["id"], attempt)
            LOGGER.info(json.dumps({"at": now(), "case_id": job["case_id"], "job_id": job["id"],
                                    "kind": job["kind"], "attempt": attempt, "event": action, "state": state}))
        return len(rows)


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    # Windows registry MIME associations can label .js as text/plain. With
    # nosniff enabled, browsers correctly refuse to execute those responses.
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript",
        ".mjs": "application/javascript",
        ".wasm": "application/wasm",
        ".css": "text/css",
        ".json": "application/json",
        ".html": "text/html",
    }

    @property
    def config(self):
        return self.server.config

    def log_message(self, _format, *_args):
        # Request bodies, token headers, URL queries and credentials stay outside logs.
        return

    def end_headers(self):
        if not urlsplit(self.path).path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        origin = self.headers.get("Origin")
        if self.config.dev_origin and origin == self.config.dev_origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        super().end_headers()

    def do_OPTIONS(self):
        if not self.config.dev_origin or self.headers.get("Origin") != self.config.dev_origin:
            self.send_error(403)
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self.api("GET", path)
        else:
            # Restrict static hosting to the explicit Flutter build directory.
            candidate = Path(self.translate_path(path)).resolve()
            if not candidate.is_relative_to(self.config.web_root) or not candidate.exists():
                self.send_error(404)
                return
            if candidate.is_dir() and not (candidate / "index.html").is_file():
                self.send_error(404)
                return
            super().do_GET()

    def do_POST(self):
        self.api("POST", urlsplit(self.path).path)

    def body(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
        except ValueError:
            raise Problem(400, "Invalid content length.") from None
        if size <= 0 or size > MAX_BODY:
            raise Problem(413 if size > MAX_BODY else 400, "Request body is empty or too large.")
        if self.headers.get_content_type() != "application/json":
            raise Problem(415, "Send JSON data.")
        try:
            data = json.loads(self.rfile.read(size))
        except (UnicodeError, ValueError):
            raise Problem(400, "Invalid JSON request.") from None
        if not isinstance(data, dict):
            raise Problem(400, "Send a JSON object.")
        return data

    def respond(self, status, data):
        content = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def api(self, method, path):
        try:
            data = self.route(method, path)
        except Problem as exc:
            status, data = exc.status, {"error": str(exc)}
        except sqlite3.Error:
            LOGGER.exception("Database operation failed")
            status, data = 503, {"error": "The enrollment service is temporarily unavailable."}
        else:
            status = HTTPStatus.OK
        try:
            self.respond(status, data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def route(self, method, path):
        if method == "GET" and path == "/api/health":
            with database(self.config.db) as conn:
                conn.execute("SELECT COUNT(*) FROM requirements").fetchone()
            return {"status": "ok", "storage": "SQLite", "transport": "HTTPS" if self.config.cert else "HTTP loopback"}
        request = self.body() if method == "POST" else None
        with database(self.config.db, write=(method == "POST")) as conn:
            if method == "POST" and path == "/api/session":
                return sign_in(conn, request, self.config.session_seconds)
            authorization = self.headers.get("Authorization")
            user = current_user(conn, authorization)
            if method == "POST" and path == "/api/logout":
                conn.execute("DELETE FROM sessions WHERE token=?", (digest(authorization[7:]),))
                return {"status": "signed out"}
            if method == "GET" and path == "/api/cases":
                if user["role"] == "student":
                    case_ids = conn.execute("SELECT id FROM cases WHERE student_id=?", (user["id"],))
                else:
                    case_ids = conn.execute("SELECT id FROM cases ORDER BY id")
                return {"cases": [get_case(conn, row["id"], user) for row in case_ids]}
            match = re.fullmatch(r"/api/cases/(\d{1,9})(?:/(submit|review|manual))?", path)
            if not match:
                raise Problem(404, "Endpoint not found.")
            case_id, action = int(match[1]), match[2]
            if method == "GET" and action is None:
                return get_case(conn, case_id, user)
            if method == "POST":
                if action == "submit":
                    return submit(conn, case_id, user, request, self.config)
                if action == "review":
                    return review(conn, case_id, user, request)
                if action == "manual":
                    require_role(user, "reviewer")
                    get_case(conn, case_id, user)
                    job_id = request.get("job_id")
                    if type(job_id) is not int or not 0 < job_id < 2**63:
                        raise Problem(400, "Select an automation job.")
                    updated = conn.execute("UPDATE jobs SET state='Handled' WHERE id=? AND case_id=? AND state='Manual review'",
                                           (job_id, case_id)).rowcount
                    if not updated:
                        raise Problem(409, "This job is not awaiting manual review.")
                    event(conn, case_id, "manual_handled", "Staff recorded manual follow-up.", "Reviewer", job_id)
                    return get_case(conn, case_id, user)
            raise Problem(405, "Method not allowed.")


def serve():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "local" / "enrollment.sqlite")
    parser.add_argument("--web-root", type=Path, default=ROOT.parent / "build" / "web")
    parser.add_argument("--port", type=int, default=8093)
    parser.add_argument("--dev-origin")
    parser.add_argument("--cert")
    parser.add_argument("--key")
    parser.add_argument("--session-seconds", type=int, default=TTL)
    parser.add_argument("--reminder-seconds", type=int, default=15)
    parser.add_argument("--deadline-seconds", type=int, default=86400)
    parser.add_argument("--no-worker", action="store_true")
    config = parser.parse_args()
    if bool(config.cert) != bool(config.key):
        parser.error("Supply both --cert and --key for HTTPS.")
    if min(config.session_seconds, config.reminder_seconds, config.deadline_seconds) < 1:
        parser.error("Timers must be positive.")
    config.db = config.db.resolve()
    config.web_root = config.web_root.resolve()
    logging.basicConfig(format="%(message)s", level=logging.INFO)
    initialize(config)
    server = ThreadingHTTPServer(("127.0.0.1", config.port), partial(Handler, directory=config.web_root))
    server.config = config
    if config.cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(config.cert, config.key)
        server.socket = context.wrap_socket(server.socket, server_side=True)

    stop = Event()

    def worker():
        while not stop.wait(1):
            try:
                run_jobs(config)
            except sqlite3.Error:
                LOGGER.exception("Automation database operation failed")

    if not config.no_worker:
        Thread(target=worker, daemon=True).start()
    scheme = "https" if config.cert else "http"
    print(f"Enrollment Requirement Validator listening at {scheme}://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()


if __name__ == "__main__":
    serve()
