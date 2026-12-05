"""Run repeatable Project 23 API checks using temporary fictional records."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import socket
import sqlite3
import ssl
import statistics
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = {"application": "DEMO-APP-001", "record": "DEMO-REC-001", "clearance": "DEMO-CLR-001"}


class Demo:
    def __init__(self, path, args=(), tls=None):
        self.path = path
        self.passwords = {user: secrets.token_urlsafe(19) for user in ("student", "student2", "reviewer")}
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        self.base = f"{'https' if tls else 'http'}://127.0.0.1:{port}"
        self.context = ssl.create_default_context(cafile=str(tls[0])) if tls else None
        flags = ["--cert", str(tls[0]), "--key", str(tls[1])] if tls else []
        self.log_path = self.path.with_suffix(".jsonl")
        env = dict(os.environ)
        env.update({f"ERV_{user.upper()}_PASSWORD": value for user, value in self.passwords.items()})
        self.command = [sys.executable, str(ROOT / "backend/server.py"), "--port", str(port),
                        "--db", str(path), *flags, *args]
        self.env = env

    def start(self):
        with self.log_path.open("a") as log:
            self.process = subprocess.Popen(self.command, env=self.env, stdout=log, stderr=log)
        for _ in range(100):
            if self.process.poll() is not None:
                raise RuntimeError(self.log_path.read_text())
            try:
                if self.request("health")[0] == 200:
                    return
            except URLError:
                time.sleep(0.1)
        self.stop()
        raise RuntimeError("Demo service did not start.")

    def stop(self):
        self.process.terminate()
        self.process.wait(timeout=8)

    def request(self, path, payload=None, token=None):
        headers = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode()
        request = Request(f"{self.base}/api/{path}", data=data, headers=headers)
        try:
            response = urlopen(request, context=self.context, timeout=8)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def login(self, user):
        code, result = self.request("session", {"username": user, "password": self.passwords[user]})
        if code != 200:
            raise RuntimeError(f"Fictional demo sign-in failed with HTTP {code}.")
        return result["token"]

    def change_database(self, statement, values=()):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(statement, values)

    def jobs(self, reviewer, case_id=1):
        return self.request(f"cases/{case_id}", token=reviewer)[1]["jobs"]


@contextmanager
def running(*args, **kwargs):
    instance = Demo(*args, **kwargs)
    instance.start()
    try:
        yield instance
    finally:
        if instance.process.poll() is None:
            instance.stop()


def emit_checks(path, records):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["ID", "Scenario", "Expected", "Actual", "Result"])
        writer.writerows(records)


def check(records, code, title, expected, actual):
    records.append((code, title, expected, actual, "PASS" if expected == actual else "FAIL"))
    if expected != actual:
        raise AssertionError(f"{code}: expected {expected!r}, got {actual!r}")


def await_jobs(demo, reviewer, case, expected):
    for _ in range(130):
        actual = [job["state"] for job in demo.jobs(reviewer, case)]
        if actual == expected:
            return actual
        time.sleep(.12)
    raise AssertionError(f"Expected {expected!r}; got {actual!r}")


def automation(tmp, folders):
    records = []
    with running(tmp / "automation.sqlite", ["--reminder-seconds", "2", "--deadline-seconds", "45"]) as demo:
        student, other, reviewer = [demo.login(role) for role in ("student", "student2", "reviewer")]
        response = demo.request("cases/1/submit", {"items": {"application": SAMPLES["application"]}}, student)
        check(records, "A01", "Detect missing checklist items", "Needs correction", response[1]["status"])
        check(records, "A02", "Schedule reminder and escalation", ["Pending", "Pending"],
              [job["state"] for job in demo.jobs(reviewer)])
        demo.request("cases/2/submit", {"items": {}}, other)
        demo.change_database("UPDATE jobs SET mode='transient' WHERE case_id=1 AND kind='Reminder'")
        demo.change_database("UPDATE jobs SET mode='permanent' WHERE case_id=2 AND kind='Reminder'")
        demo.change_database("UPDATE jobs SET due=? WHERE kind='Deadline escalation'", (int(time.time()) + 4,))
        check(records, "A03", "Case 1 temporary failure recovers and escalation delivers",
              ["Delivered", "Delivered"], await_jobs(demo, reviewer, 1, ["Delivered", "Delivered"]))
        check(records, "A04", "Case 1 reminder requires two attempts", 2, demo.jobs(reviewer)[0]["attempts"])
        check(records, "A05", "Case 2 permanent failure routes to reviewer",
              ["Manual review", "Delivered"], await_jobs(demo, reviewer, 2, ["Manual review", "Delivered"]))
        job_id = demo.jobs(reviewer, 2)[0]["id"]
        handled = demo.request("cases/2/manual", {"job_id": job_id}, reviewer)
        check(records, "A06", "Reviewer records manual follow-up", "Handled", handled[1]["jobs"][0]["state"])
        demo.request("cases/1/submit", {"items": SAMPLES}, student)
        verified = demo.request("cases/1/review", {"decision": "verify"}, reviewer)
        check(records, "A07", "Track authorized completion", "Complete", verified[1]["status"])
        demo.change_database(
            "UPDATE jobs SET due=?,attempts=0,state='Pending',mode='persistent' WHERE id=?",
            (int(time.time()) + 2, job_id),
        )
        check(records, "A08", "Reminder remains pending before its due time", "Pending",
              demo.jobs(reviewer, 2)[0]["state"])
        check(records, "A09", "Persistent temporary failure moves to manual review",
              ["Manual review", "Delivered"], await_jobs(demo, reviewer, 2, ["Manual review", "Delivered"]))
        check(records, "A10", "Persistent failure stops at the configured attempt bound", 3,
              demo.jobs(reviewer, 2)[0]["attempts"])
        events = demo.request("cases/1", token=student)[1]["events"]
        (folders[13] / "W13_P23_Case_Activity.json").write_text(json.dumps(events, indent=2))
    lines = [line for line in demo.log_path.read_text().splitlines() if line.startswith("{")]
    (folders[13] / "W13_P23_Structured_Automation.jsonl").write_text("\n".join(lines) + "\n")
    emit_checks(folders[13] / "W13_P23_Automation_Results.csv", records)


def security(tmp, folders, tls):
    records = []
    with running(tmp / "secure.sqlite", ["--session-seconds", "2"], tls=tls) as demo:
        response = demo.request("health")
        check(records, "S01", "Trusted loopback TLS and SQLite health", {"status": "ok", "storage": "SQLite", "transport": "HTTPS"}, response[1])
        token = demo.login("student")
        check(records, "S02", "Authenticated student reads own case", 200, demo.request("cases/1", token=token)[0])
        check(records, "S03", "Altered token rejected", 401, demo.request("cases/1", token=token + "-invalid")[0])
        time.sleep(2.1)
        check(records, "S04", "Expired token rejected", 401, demo.request("cases/1", token=token)[0])
        with closing(sqlite3.connect(demo.path)) as connection:
            stored_token = connection.execute("SELECT token FROM sessions LIMIT 1").fetchone()[0]
            password = connection.execute("SELECT password FROM users WHERE username='student'").fetchone()[0]
        check(records, "S05", "SQLite stores session digest and salted password hash", True,
              stored_token == hashlib.sha256(token.encode()).hexdigest() and
              password != demo.passwords["student"] and len(password.split(":")[0]) == 32)
    emit_checks(folders[14] / "W14_P23_Secure_Exchange_Results.csv", records)


def integration(tmp, folders):
    records = []
    with running(tmp / "integration.sqlite", ["--no-worker"]) as demo:
        student, reviewer = demo.login("student"), demo.login("reviewer")
        check(records, "I01", "Unauthenticated case list", 401, demo.request("cases")[0])
        check(records, "I02", "Cross-account read forbidden", 403, demo.request("cases/2", token=student)[0])
        check(records, "I03", "Student verification forbidden", 403, demo.request("cases/1/review", {"decision": "verify"}, student)[0])
        check(records, "I04", "Reject unsupported checklist item", 400, demo.request("cases/1/submit", {"items": {"extra": "REF-1"}}, student)[0])
        check(records, "I05", "Reject a 33-character reference", 400,
              demo.request("cases/1/submit", {"items": {"application": "X"*33}}, student)[0])
        result = demo.request("cases/1/submit", {"items": {"application": "X"*32}}, student)
        check(records, "I06", "Accept a 32-character reference", "Needs correction", result[1]["status"])
        repeat = demo.request("cases/1/submit", {"items": {"application": "X"*32}}, student)
        check(records, "I07", "Identical retry preserves event count", len(result[1]["events"]), len(repeat[1]["events"]))
        demo.request("cases/1/submit", {"items": SAMPLES}, student)
        check(records, "I08", "Clear pending jobs after correction", ["Cancelled", "Cancelled"],
              [job["state"] for job in demo.jobs(reviewer)])
        returned = demo.request("cases/1/review", {"decision": "return", "note": "Reconfirm the clearance reference."}, reviewer)
        check(records, "I09", "Reviewer returns case for correction", "Returned", returned[1]["status"])
        demo.request("cases/1/submit", {"items": SAMPLES}, student)
        check(records, "I10", "Reviewer verifies corrected submission", "Complete",
              demo.request("cases/1/review", {"decision": "verify"}, reviewer)[1]["status"])
        check(records, "I11", "Completed checklist is locked", 409, demo.request("cases/1/submit", {"items": {}}, student)[0])
        with closing(sqlite3.connect(demo.path)) as blocker, blocker:
            blocker.execute("BEGIN IMMEDIATE")
            check(records, "I12", "Locked SQLite write returns controlled unavailable response", 503,
                  unavailable_check(demo, student))
        check(records, "I13", "Service responds after storage lock is released", 200, demo.request("cases/1", token=student)[0])
        demo.stop()
        demo.start()
        check(records, "I14", "Verified state survives backend restart", "Complete",
              demo.request("cases/1", token=student)[1]["status"])
    emit_checks(folders[15] / "W15_P23_API_Regression_Results.csv", records)


def unavailable_check(demo, token):
    request = Request(f"{demo.base}/api/cases/1/submit", data=b'{"items":{}}',
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        urlopen(request, timeout=14).close()
    except HTTPError as error:
        with error:
            return error.status
    return 200


def resource_usage(pid):
    """Linux properties for the measured server process."""
    proc = Path(f"/proc/{pid}")
    if not proc.exists():
        return (None, None)
    status = (proc / "status").read_text()
    rss = next(int(line.split()[1]) / 1024 for line in status.splitlines() if line.startswith("VmRSS:"))
    stat = (proc / "stat").read_text().rsplit(")", 1)[-1].split()
    cpu = (int(stat[11]) + int(stat[12])) / os.sysconf("SC_CLK_TCK")
    return (round(rss, 2), cpu)


def performance(tmp, folders):
    output = []
    recovery = []
    with running(tmp / "performance.sqlite") as demo:
        token = demo.login("student")
        for label, concurrency, requests in (("ordinary", 2, 40), ("peak simulation", 10, 160)):
            def sample(_):
                before = time.perf_counter()
                try:
                    code, _ = demo.request("cases", token=token)
                except (TimeoutError, URLError):
                    code = 0
                return ((time.perf_counter() - before) * 1000, code)
            rss_before, cpu_before = resource_usage(demo.process.pid)
            start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=concurrency) as executor:
                result = list(executor.map(sample, range(requests)))
            duration = time.perf_counter() - start
            rss_after, cpu_after = resource_usage(demo.process.pid)
            times = sorted(elapsed for elapsed, _ in result)
            errors = sum(code != 200 for _, code in result)
            output.append([label, concurrency, requests, round(duration, 4), round(statistics.mean(times), 2),
                           round(times[(95*len(times)+99)//100-1], 2), round(requests/duration, 2), errors,
                           rss_before, rss_after, round(cpu_after-cpu_before, 3) if cpu_before is not None else None])
        check(recovery, "P01", "Health check before restart", 200, demo.request("health")[0])
        demo.request("cases/1/submit", {"items": SAMPLES}, token)
        backup = tmp / "verified-backup.sqlite"
        with closing(sqlite3.connect(demo.path)) as source, closing(sqlite3.connect(backup)) as target:
            source.backup(target)
        demo.request("cases/1/submit", {"items": {}}, token)
    with running(backup) as restored:
        check(recovery, "P02", "Health check on restored backup", 200, restored.request("health")[0])
        check(recovery, "P03", "Restored case matches backup point", "Ready for review",
              restored.request("cases/1", token=token)[1]["status"])
    with (folders[16] / "W16_P23_Workload_Measurements.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["workload", "workers", "requests", "seconds", "mean_ms", "p95_ms",
                         "requests_per_second", "errors", "rss_before_mib", "rss_after_mib", "cpu_seconds"])
        writer.writerows(output)
    emit_checks(folders[16] / "W16_P23_Recovery_Results.csv", recovery)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    folders = {week: args.output / f"Week_{week}" for week in range(13, 19)}
    for folder in folders.values():
        folder.mkdir(parents=True, exist_ok=True)
    if not shutil.which("openssl"):
        raise SystemExit("OpenSSL is needed to make a disposable local test certificate.")
    with tempfile.TemporaryDirectory() as temporary:
        tmp = Path(temporary)
        cert, key = tmp / "cert.pem", tmp / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-keyout", str(key), "-out", str(cert), "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"],
                       check=True, capture_output=True)
        automation(tmp, folders)
        security(tmp, folders, (cert, key))
        integration(tmp, folders)
        performance(tmp, folders)
    environment = {
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(), "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
        "run": "Assistant-run prototype checks on temporary fictional data. Week labels map to course milestones.",
    }
    (args.output / "Run_Environment.json").write_text(json.dumps(environment, indent=2))
    print("Project 23 API, HTTPS, automation, recovery, and workload runs complete.")


if __name__ == "__main__":
    main()
