# Enrollment Requirement Validator

**Project 23 · Aldrich Miguel**

Flutter Web portal for submitting enrollment references, identifying missing checklist items, correcting a submission, and obtaining authorized verification. The Python API stores records, sessions, automation jobs, and an audit trail in SQLite.

## Start on Windows with VS Code

1. Extract the system ZIP. In VS Code, choose **File → Open Folder** and pick the folder containing this README.
2. Install Python 3.10 or newer if needed. From the VS Code terminal at the project root, run:

   ```powershell
   py -3 .\backend\server.py
   ```

3. On first start, the backend creates `backend/local/enrollment.sqlite` and shows one-time local demo passwords in the terminal. Save the passwords privately for later restarts. Open **http://127.0.0.1:8093** in Chrome or Edge.
4. Sign in as **student** to submit and correct your checklist. Sign out and use **reviewer** to inspect the review queue, verify the submission, or return it with a correction note. **student2** is a separate fictional case used for role/ownership tests.
5. If Python launches with `python` on your machine, use `python backend/server.py`. Leave the server terminal running while using the website.

The ZIP includes the compiled website under `build/web`. You can run that version with Python alone. A fresh DB generates new credentials, so the passwords from the screenshots are neither required nor included. To use passwords you already manage, supply the `ERV_STUDENT_PASSWORD`, `ERV_STUDENT2_PASSWORD`, and `ERV_REVIEWER_PASSWORD` environment variables **before** initializing a fresh database. Each value must be 12–128 characters. If you lose the initial credentials, back up the existing database and run with an unused `--db` path to initialize fresh demo data.

## Edit and rebuild Flutter

Install the Flutter SDK and the Flutter and Python extensions in VS Code. The repaired project is verified with Flutter 3.47.8 and Dart 3.13.7.

```powershell
flutter pub get
flutter analyze
flutter build web --no-web-resources-cdn
py -3 .\backend\server.py
```

To iterate with Flutter's browser debugger, use two terminals:

```powershell
py -3 .\backend\server.py --dev-origin http://localhost:8080
flutter run -d chrome --web-hostname localhost --web-port 8080 --dart-define=API_BASE=http://127.0.0.1:8093
```

If the backend is stopped or unreachable, the portal displays an error. Start the backend again and use **Refresh status**.

## Walk through the system

1. In **My checklist**, enter `DEMO-APP-001` under **Enrollment application** and submit. Leave the other two references empty.
2. The status changes to **Needs correction** and identifies the missing items. Open **Activity** and refresh after the 15-second local reminder delay.
3. Save corrections with `DEMO-REC-001` and `DEMO-CLR-001`. The status changes to **Ready for review**.
4. In **Review queue**, sign in as `reviewer` and choose the same case. Use **Verify checklist**, or **Return for correction** with a note and repeat the correction step.
5. As the student, sign back in and confirm **Complete**. The verified checklist is locked.

For a short local deadline demonstration, start a fresh DB with `--db backend/local/short_demo.sqlite --reminder-seconds 4 --deadline-seconds 25`. The deadline is scheduled from DB initialization. Submit an incomplete checklist before the deadline and wait to see the escalation. Repeatable temporary/permanent dependency failures are injected only in disposable test databases by `tools/verify.py`. The ordinary app uses local, in-system notices.

## Local HTTPS

With an approved locally trusted certificate and key, run:

```powershell
py -3 .\backend\server.py --cert backend/local/localhost.pem --key backend/local/localhost-key.pem
```

Use **https://127.0.0.1:8093** with a certificate that includes the loopback IP and is trusted by your browser. Use the same origin for the compiled Flutter app and API. The supplied evidence includes a disposable certificate trusted only for testing. Store private certificates and keys under the ignored `backend/local/` directory.

## Project contents

| Path | Contents |
| --- | --- |
| `lib/main.dart` | Flutter login, student and reviewer views, and API client |
| `backend/server.py` | API, session and role checks, SQLite access, automation worker, and static serving |
| `backend/schema.sql` | SQLite schema, foreign keys, and worker lookup index |
| `build/web/` | Compiled Flutter Web app |
| `docs/Project23_OpenAPI.yaml` | API contract |
| `docs/System_Flow.md` | Workflow, architecture, role boundaries, and demo |
| `tools/verify.py` | Repeatable local API, TLS, automation, recovery, and small workload checks |
| `tools/capture_browser.py` | Playwright browser verification and genuine PNG captures |

Rerun the API checks from the project root with `py -3 tools/verify.py evidence-replay` (OpenSSL must be on PATH). To reproduce browser evidence, install the Python Playwright package, build the web app, and run `py -3 tools/capture_browser.py evidence-replay --chromium "C:\path\to\chrome.exe"`. Use a separate output folder when rerunning evidence.

## White-screen repair and weekly versions

The Windows server previously returned JavaScript as `text/plain`; browsers blocked it because `X-Content-Type-Options: nosniff` was enabled. The server now explicitly serves JavaScript as `application/javascript` and WASM as `application/wasm`. Restart the Python server after updating, then refresh the browser. The startup page now shows loading and retry guidance if Flutter cannot start.

Run `py -3 tools/test_static_host.py` to reproduce the MIME regression check. The existing SQLite database stays in ignored `backend/local/` and is preserved across updates. Back it up before intentional data changes; never commit it.

The [weekly milestone notes](docs/Release_Plan.md) map Week 13–18 requirements to six local version tags. The [evidence index](docs/Evidence_Index.md) links the actual December 5, 2026 checks. Tags and commits use real creation times; they do not represent earlier weekly submissions. GitHub publication requires the destination repository and authenticated write access.

## Scope and attribution

The provided prototype and captured evidence were produced with ChatGPT for practice and review using fictional data. Weekly folders map results from the finished prototype to the course guide. They do not establish earlier submission dates, the student's authorship, formal UAT sign-off, or instructor approval. Obtain required course approvals and document your own work and reruns truthfully.

The implementation uses Flutter, the Dart `http` package, Python standard libraries, and SQLite. OpenSSL and Playwright were used in the local verification tools. The portal uses demonstration reference codes and in-portal notices. Institutional identity, actual enrollment approval, production hosting, and real student records are outside this prototype.
