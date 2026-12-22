# Library Management System

A small library management web app built with **Flask**, **SQLite**, **pandas** and
**matplotlib**.

It lets library staff sign in with a role-based account, manage the book catalog and
members, issue and return books, track overdue loans, record member visits, and view
usage analytics on a dashboard.

## Features

- **Staff login & roles** — session-based login with two roles, **Administrator** and
  **Librarian**. Passwords are stored as secure hashes, inactive accounts cannot sign in
  (existing sessions are ended on their next request), and every form is CSRF-protected.
- **Role-based access control** — enforced on the server for every route and reflected in
  the sidebar and page controls.
- **Dashboard** — total book titles, total copies, members, currently issued books,
  total visits, overdue book notices and a 12-month library overview chart.
- **Books** — searchable card grid with availability counts. Administrators can add a book
  (with optional cover image), edit a book's title, author, category, total copies and
  cover, upload/change covers, and delete books. Total copies cannot be reduced below the
  number currently issued, and leaving the cover field blank keeps the existing image.
  Librarians get a read-only catalog view.
- **Members** — searchable card grid. Both roles can register members and view member
  details (member info, currently borrowed books, borrowing history, visit history). Only
  administrators can edit member details, activate/deactivate or delete members.
- **Record Visits** — both roles can log a member's visit (with a date, defaulting to
  today) from the Members page or directly from a member's details page. Visit counts and
  the dated visit history appear on member details, and the dashboard shows the total.
  Visits can only be recorded for active members, and future dates are rejected.
- **Issue & Return** — both roles can issue a book to an active member and return it; the
  loan period comes from System Settings.
- **Analysis (Administrator only)** — most issued category, active members, total issues,
  total visits and participation rate, a monthly visits and participation trend chart,
  books-by-category bar chart and books-borrowed-by-category pie chart.
- **Activity Log (Administrator only)** — records important staff actions (sign in/out,
  book and member changes, issues, returns, visits, settings and staff-account changes)
  with the staff member, role, action, details and timestamp, newest first. Passwords are
  never written to the log.
- **System Settings (Administrator only)** — library name, default loan period, and staff
  account management (create accounts, change name/role, reset passwords,
  activate/deactivate, delete).

## Roles and permissions

| Capability | Administrator | Librarian |
|---|:---:|:---:|
| Sign in and view dashboard / overdue books | Yes | Yes |
| View books and availability | Yes | Yes |
| Add, edit or delete books, upload covers | Yes | No |
| Register new members | Yes | Yes |
| View member list and member details | Yes | Yes |
| Record member visits | Yes | Yes |
| Edit member details | Yes | No |
| Activate/deactivate or delete members | Yes | No |
| Issue and return books | Yes | Yes |
| View reports and analytics | Yes | No |
| View the staff activity log | Yes | No |
| Manage system settings and staff accounts | Yes | No |

Librarian accounts are intentionally limited to front-desk work: book transactions,
registering members, recording visits, checking availability and tracking overdue books.
Visiting an administrator-only URL directly returns a **403 Access Denied** page, and
posting to an administrator-only action is blocked the same way.

## Technologies used

- **Backend:** Python 3.11+ (tested with 3.14.10) and Flask
- **Templates:** Jinja2 (bundled with Flask)
- **Database:** SQLite (Python's built-in `sqlite3`)
- **Authentication:** Werkzeug password hashing (`scrypt`) and Flask signed sessions
- **Analytics/charts:** pandas and matplotlib (Agg backend)
- **Image validation:** Pillow
- **Configuration:** python-dotenv (optional `.env` loading)
- **Frontend:** HTML templates and a single custom CSS stylesheet (no JavaScript framework)
- **Tests:** Python's built-in `unittest` framework

## Project structure

```
.
├── .env.example            # Example environment settings (no real secrets)
├── .gitignore              # Excludes local env, database, charts and caches
├── LICENSE                 # MIT License
├── README.md
├── requirements.txt
├── app.py                  # Flask routes, login/roles, CSRF, uploads, settings
├── database.py             # SQLite schema, data access, staff accounts, activity log
├── analysis.py             # Statistics and matplotlib chart generation
├── data.py                 # Sample-data seeding (startup when empty + manual script)
├── templates/              # Jinja2 page templates
├── static/
│   ├── style.css           # Application styles
│   ├── p1_lib.jpg          # Application logo
│   └── book_images/        # Bundled sample book covers (50 JPEGs)
├── tests/
│   ├── __init__.py
│   └── test_app.py         # Automated tests using an isolated temporary database
└── screenshots/
    ├── README.md           # Screenshot notes and maintenance guide
    ├── activity-log.jpg
    ├── analysis.jpg
    ├── books.jpg
    ├── dashboard.jpg
    ├── login.jpg
    ├── members.jpg
    ├── records.jpg
    └── settings.jpg
```

Local runtime files are created automatically and are excluded from Git:
`library.db` (SQLite database), `.env`, `libenv/`, cache folders, and the generated chart
PNGs (`library_overview.png`, `books_by_category.png`, `category_reads.png`,
`visits_overview.png`). The 50 bundled sample covers in `static/book_images/` are tracked
so a freshly seeded catalog displays covers; covers uploaded while running are stored in
the same folder and appear as new files to review before committing.

## Getting started

Requires **Python 3.11+** (tested with **Python 3.14.10**). These commands use Windows PowerShell; on macOS/Linux use
`python3 -m venv libenv`, `source libenv/bin/activate` and the equivalent shell syntax
for environment variables.

```powershell
# 1. Open a terminal in the project folder and create/activate a virtual environment
python -m venv libenv
.\libenv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables (see Configuration below).
#    Easiest: copy the example file and fill in your own values
Copy-Item .env.example .env
#    Then edit .env. Alternatively set variables in the shell, for example:
#    $env:ADMIN_PASSWORD = "choose-a-strong-password"
#    $env:LIBRARIAN_PASSWORD = "choose-another-strong-password"
#    $env:SECRET_KEY = "choose-a-long-random-secret"

# 4. Run the app
python app.py
```

Then open <http://127.0.0.1:5000/> and sign in. If you left the password variables blank,
copy the generated passwords printed by `python app.py` (or `python data.py` if you ran the
seed script first) — they are shown only once.

> Note: open the app through the Flask URL above — do not open the files inside
> `templates/` directly in a browser, since they are Jinja templates.

On a fresh checkout `python app.py` creates `library.db` automatically and fills it with
sample data when the library is empty. To start with an empty library instead, set
`AUTO_SEED_SAMPLE_DATA=false`. `python data.py` is still available as a manual seed script
and never overwrites existing books, members, settings or staff accounts.

### First-run staff accounts

When the `users` table is empty (on first run or a fresh seed), two accounts are created
automatically. No passwords are stored in the repository.

| Role | Username | Password | Access |
|---|---|---|---|
| Administrator | `admin` (or `ADMIN_USERNAME`) | `ADMIN_PASSWORD`, or generated and printed once | Full access |
| Librarian | `librarian` (or `LIBRARIAN_USERNAME`) | `LIBRARIAN_PASSWORD`, or generated and printed once | Limited access |

Set the password environment variables (or `.env`) *before the first run*, or note the
generated passwords printed in the terminal. After signing in as an administrator, reset
passwords and manage accounts under **Settings**.

## Configuration

Configuration is read from environment variables. If a `.env` file exists in the project
folder it is loaded automatically with `python-dotenv`; real environment variables take
precedence over `.env`. Copy `.env.example` to `.env` to get started.

| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | random value per start | Signs session cookies — set a long random value to keep sessions valid across restarts |
| `ADMIN_USERNAME` | `admin` | Username of the first Administrator account |
| `ADMIN_PASSWORD` | generated and printed on first run | Password of the first Administrator account (minimum 8 characters) |
| `LIBRARIAN_USERNAME` | `librarian` | Username of the first Librarian account |
| `LIBRARIAN_PASSWORD` | generated and printed on first run | Password of the first Librarian account (minimum 8 characters) |
| `SESSION_COOKIE_SECURE` | `false` | Set to `true` when serving over HTTPS so session cookies are only sent over HTTPS |
| `MAX_UPLOAD_MB` | `5` | Maximum upload/request size in megabytes for cover images |
| `AUTO_SEED_SAMPLE_DATA` | `true` | Automatically add sample data on startup when the library database is completely empty; set to `false` for a clean empty library |

Never commit your `.env` file or real values. `.env` and `.env.*` are ignored by Git;
`.env.example` contains only blank/example values.

```powershell
# Example shell configuration (PowerShell)
$env:SECRET_KEY = "your-random-secret"
$env:ADMIN_USERNAME = "librarian_admin"
$env:ADMIN_PASSWORD = "a-strong-admin-password"
$env:LIBRARIAN_USERNAME = "front_desk"
$env:LIBRARIAN_PASSWORD = "a-strong-staff-password"
python app.py
```

> First-run accounts are only created when there are no users yet. If you already started
> the app once, sign in and manage accounts under **Settings** instead.

### System settings

Administrators can change these under **Settings**:

- **Library name** — shown on the login page and sidebar (1–80 characters).
- **Default loan period (days)** — 1 to 90; applied to new loans when computing due dates.
- **Staff accounts** — create staff (minimum 8-character password), update a staff
  member's name or role, reset passwords, deactivate/reactivate accounts, and delete
  accounts. You cannot change your own role, deactivate or delete your own account, or
  remove/deactivate the last active Administrator.

## Database and sample data

The SQLite database `library.db` is created automatically on first run by the app or the
seed script. The schema (`books`, `members`, `usage_records`, `transactions`, `users`,
`settings`, `activity_log`) is created idempotently, missing columns are added when
needed, existing tables and data are never dropped, and foreign keys are enforced on
every connection. All queries use parameterized SQL.

When the app starts and the `books`, `members`, `usage_records` and `transactions` tables
are all empty, it automatically seeds sample records (50 books, 10 members, 58 visits,
6 active loans and 24 returned historical loans) unless `AUTO_SEED_SAMPLE_DATA=false`.
If any library data already exists, startup seeding is skipped and existing rows are not
modified. This keeps fresh deployments populated even on hosts with an ephemeral disk,
without needing a custom start command.

`python data.py` remains available as a manual seed script. It adds only missing sample
records and does not overwrite existing books, members, settings or staff accounts.
Re-running it skips records that already exist, so it does not create duplicates; back up
any important `library.db` before running it manually.
Each seeded sample book is linked to its bundled cover in `static/book_images/` through
`BOOK_COVERS` in `data.py`, so a fresh database displays all 50 covers immediately and
still allows administrators to replace any cover from the Edit Book page.

Local runtime data is never committed:

- `library.db` (and its SQLite journal/WAL files) — ignored by Git.
- Generated chart PNGs in `static/` — recreated automatically and ignored by Git.
- `static/p1_lib.jpg`, `static/style.css`, and the 50 bundled sample covers in
  `static/book_images/` are tracked application assets. Only publish cover art if you
  have permission to redistribute it; review any newly uploaded runtime covers before
  committing.

## Security notes

- **No committed credentials:** first-run staff passwords come from environment variables
  or are randomly generated and printed once; `SECRET_KEY` is random per start unless set
  in the environment. `.env` is ignored.
- **Password storage:** passwords are hashed with Werkzeug (`scrypt`), never stored in
  plain text. Login rotates the session (`session.clear()`), and sessions expire after
  8 hours.
- **Sessions/cookies:** cookies are `HttpOnly` and `SameSite=Lax`; set
  `SESSION_COOKIE_SECURE=true` behind HTTPS. Deactivated accounts lose access on their
  next request.
- **CSRF:** every `POST` form carries a per-session CSRF token; missing or invalid tokens
  get a 400 page.
- **Authorization:** every management route requires login, and administrator-only routes
  re-check the account's role and active status from the database on each request.
- **Uploads:** cover files are limited by `MAX_UPLOAD_MB` (default 5 MB; oversized
  requests get a 413 page), must have an allowed extension (`.jpg`, `.jpeg`, `.png`,
  `.webp`), are verified as real images with Pillow, are checked against the extension
  and a 25-megapixel limit, and are stored under a random UUID filename in
  `static/book_images/`. Original filenames never become storage paths.
- **Headers and debug:** responses send `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: SAMEORIGIN` and `Referrer-Policy: same-origin`; debug mode is off.
  `SAMEORIGIN` allows the app's own page iframe while blocking framing by other sites.
- **Deployment:** this uses Flask's built-in development server. Use a production WSGI
  server (for example waitress or gunicorn) behind HTTPS when deploying; a fresh
  empty database is seeded automatically on startup, so no custom start command is
  required. There is no self-service password-reset email flow — an administrator resets
  passwords from Settings.

## Automated tests

The test suite uses Python's built-in `unittest` framework and a separate temporary
SQLite database and temporary static folder. It never modifies or deletes the local
`library.db`, uploaded covers or generated charts.

```powershell
# With the virtual environment activated
python -m unittest discover -s tests -v
```

It covers application startup and first-run accounts, valid/invalid login, CSRF
rejection, redirects for unauthenticated users, Administrator/Librarian permissions,
adding/editing/deleting books, cover validation and upload limits, member registration
and editing, visit recording, issuing and returning books, settings and staff-account
guards, analytics/activity log rendering, and safe/idempotent sample seeding (including
automatic startup seeding only on an empty database).

## Screenshots

Real screenshots of the app running with sample data:

### Login

![Staff login page](screenshots/login.jpg)

### Dashboard

![Dashboard with statistics, overdue notices and library overview chart](screenshots/dashboard.jpg)

### Books

![Book catalog card grid with covers, availability and management controls](screenshots/books.jpg)

### Members

![Members page with Record a Visit form and member cards](screenshots/members.jpg)

### Issue & Return

![Issue and return page with issue form and currently issued books](screenshots/records.jpg)

### Analysis

![Analysis page with summary statistics and category charts](screenshots/analysis.jpg)

### Activity Log

![Staff activity log showing recent administrator sign-ins](screenshots/activity-log.jpg)

### System Settings

![System settings page with library preferences and staff accounts](screenshots/settings.jpg)

## Future improvements

- Add a deployment configuration (production WSGI server, reverse proxy/HTTPS setup) and
  consider a migration-based schema versioning tool as the database grows.
- Add login rate limiting or temporary account lockout after repeated failed attempts.
- Add self-service/email password reset and authenticated account preferences.
- Add pagination/filtering for very large catalogs, members and transaction histories.
- Add database backup/export options and optional cleanup/management for old cover files.
- Improve accessibility (keyboard focus states, ARIA labels and contrast checks).

## License

This project is licensed under the **MIT License**. See [LICENSE](LICENSE) for the full
license text.

## Contributors

This project was developed collaboratively by:

| Name | Contribution |
| ---  |     ---      |
| K sai pavan | Frontend Development |
| B V Ujjwal | Backend Development |

Both contributors collaborated on the development of the New Library Management System.