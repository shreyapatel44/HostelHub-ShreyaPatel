# HostelHub — Smart Hostel Management

HostelHub is a simple, mobile-first hostel management web app that helps students and wardens coordinate two common workflows: peer-to-peer parcel handover (with a small rewards system) and digital visitor approval by the warden. It's implemented as a compact demo suitable for campus deployments, hackathon projects, or learning Flask + SQLite.

![HostelHub screenshot](https://github.com/shreyapatel44/HostelHub-ShreyaPatel/raw/main/WhatsApp%20Image%202026-07-31%20at%2011.17.44%20AM.jpeg)

## Stack
- Language: Python (Flask)
- Framework / runtime: Flask 3.x + Jinja2 templates
- Database: SQLite (hostelhub.db)
- Notable libraries: Werkzeug (password hashing)

## Key features
- Parcel Management
  - Students post a "receive for me" parcel request when they're unavailable.
  - Nearby students accept requests, collect the parcel and hand it back using a 4-digit delivery code (OTP).
  - Helpers earn points when delivery is confirmed; points are required to create requests (anti-gaming daily cap enforced).
- Visitor Management
  - Students submit visitor requests (visitor name, relation, expected time, purpose).
  - Wardens review and approve/decline from a warden dashboard.
  - Notifications and an activity log for auditability.
- Notifications system, activity logging, and a seeded demo warden account for easy testing.

## Project layout (top-level)
```
.
├─ app.py                  # Main Flask application (routes, DB init, logic)
├─ hostelhub.db            # SQLite DB file (created/seeded by app if missing)
├─ requirements.txt        # Minimal Python dependencies
├─ style.css               # Styles for templates (served from static/)
├─ index.html              # Home page (Jinja2 template)
├─ base.html               # Base layout
├─ about.html              # About / product description
├─ register.html           # Signup form
├─ login.html              # Login form
├─ student_dashboard.html  # Student dashboard
├─ warden_dashboard.html   # Warden dashboard
├─ parcel_*.html           # Parcel-related templates (list/new/mine)
├─ visitor_*.html          # Visitor-related templates (new/list)
├─ notifications.html      # Notifications page
├─ activity_log.html       # Warden activity view
└─ WhatsApp Image ...jpeg  # Example screenshot / image
```

## How to run (quickstart)
1. Clone the repo:
   ```bash
   git clone https://github.com/shreyapatel44/HostelHub-ShreyaPatel.git
   cd HostelHub-ShreyaPatel
   ```
2. (Recommended) Create and activate a virtual environment:
   - macOS / Linux:
     ```bash
     python -m venv venv
     source venv/bin/activate
     ```
   - Windows (PowerShell):
     ```powershell
     python -m venv venv
     .\venv\Scripts\Activate.ps1
     ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Start the app:
   ```bash
   python app.py
   ```
5. Open the app in your browser:
   ```
   http://127.0.0.1:5000
   ```

Notes:
- The app will create `hostelhub.db` and seed a demo warden account automatically if the DB doesn't exist.
- Demo warden credentials (seeded by the app):
  - Hostel ID: `WARDEN01`
  - Password: `warden123`
- The app runs with `debug=True` in the current code — change this and the `SECRET_KEY` in `app.py` before any production deployment.

## Important configuration / files
- `app.py` — single-file Flask application that:
  - defines DB schema and runs `init_db()` on startup,
  - seeds a default warden account if none exists,
  - contains routes for auth, parcel management, visitor flows, notifications, and warden actions.
- `hostelhub.db` — SQLite DB (created automatically). To reset the DB for a fresh state, stop the app, remove this file, then restart the app.
- `requirements.txt` — minimal requirements (Flask, Werkzeug). Pin versions if you need reproducible installs.

## Routes / pages (overview)
- Public:
  - `/` — Home
  - `/about` — About
  - `/register` — Create an account (student/warden)
  - `/login` — Sign in
- Student (requires login, role student):
  - `/dashboard` — Student dashboard
  - `/parcels` — Browse open parcel requests
  - `/parcels/new` — Create parcel request
  - `/parcels/mine` — View your posted/helping requests
  - `/visitors` — View visitor requests
  - `/visitors/new` — Submit visitor request
  - `/notifications` — Notifications
  - `/profile` — Profile and activity
- Warden (requires login, role warden):
  - `/warden` — Warden dashboard (pending visitor approvals, stats)
  - `/warden/visitors/<id>/decide` — Approve/decline a visitor
  - `/warden/activity` — Activity log

## Development notes & suggestions
- Security:
  - Replace the `SECRET_KEY` in `app.py` for any real deployment.
  - The app stores a password hash using Werkzeug — good for a demo; consider stronger auth (e.g., sessions with HTTPS, CSRF protection) for production.
- Persistence:
  - SQLite is used for simplicity; for multi-user production use, migrate to PostgreSQL or another server DB.
- Tests:
  - There are no automated tests included; adding a pytest suite for routes and DB helpers is recommended.
- Frontend:
  - Templates are mobile-first and simple CSS-driven. Consider adding responsiveness improvements and client-side validation.

## Common tasks
- Reset the database:
  ```bash
  rm hostelhub.db
  python app.py
  ```
- Create a new admin/warden user:
  - Use the register form and choose role `warden` (or insert a user directly into the DB for offline setup).

## Contributing
- Open an issue describing the change or improvement you'd like.
- Fork, make a branch, and submit a pull request with a clear description of the change.
- Suggested improvements: tests, responsive UI tweaks, Dockerfile for containerized deployment, swap SQLite for PostgreSQL + SQLAlchemy, add REST API endpoints for mobile clients.

## License
No license file is included in this repository. If you want this project to be open-source, add a LICENSE (for example, MIT) to clarify reuse terms.

## Contact
Repository owner: @shreyapatel44 (GitHub)

If you want, I can:
- create a short Dockerfile and `.env.example` for easier local runs,
- or commit this README directly to the repository (this commit updates the existing file).