import hashlib
import io
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

REAL_DB = PROJECT_ROOT / "library.db"
REAL_STATIC = PROJECT_ROOT / "static"
REAL_BOOK_IMAGES = REAL_STATIC / "book_images"
CHART_FILES = (
    "library_overview.png",
    "books_by_category.png",
    "category_reads.png",
    "visits_overview.png",
)


def file_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


REAL_DB_DIGEST_BEFORE = file_digest(REAL_DB)
REAL_COVERS_BEFORE = (
    sorted(p.name for p in REAL_BOOK_IMAGES.iterdir())
    if REAL_BOOK_IMAGES.exists() else None
)
REAL_CHARTS_BEFORE = {
    name: file_digest(REAL_STATIC / name) for name in CHART_FILES
}

# Test-only settings generated at runtime for this isolated test database.
TEST_ENV = {
    "ADMIN_USERNAME": "admin",
    "ADMIN_PASSWORD": "Test-" + secrets.token_urlsafe(12),
    "LIBRARIAN_USERNAME": "librarian",
    "LIBRARIAN_PASSWORD": "Test-" + secrets.token_urlsafe(12),
    "SECRET_KEY": secrets.token_hex(32),
    "SESSION_COOKIE_SECURE": "false",
    "MAX_UPLOAD_MB": "1",
    # Tests create their own fixtures and call the auto-seed helper directly.
    "AUTO_SEED_SAMPLE_DATA": "false",
}
ORIGINAL_ENV = {key: os.environ.get(key) for key in TEST_ENV}
os.environ.update(TEST_ENV)

import database  # noqa: E402  (path/env setup must happen first)

TEMP_ROOT = Path(tempfile.mkdtemp(prefix="library_tests_"))
TEST_DB = TEMP_ROOT / "test_library.db"
TEST_STATIC = TEMP_ROOT / "static"
TEST_STATIC.mkdir(parents=True, exist_ok=True)
database.DB_NAME = TEST_DB

import analysis  # noqa: E402

analysis.DB_NAME = TEST_DB
analysis.STATIC_DIR = TEST_STATIC

import app as app_module  # noqa: E402

app_module.app.static_folder = str(TEST_STATIC)
app_module.app.config.update(TESTING=True)

import data as seed_module  # noqa: E402

ADMIN_USER = TEST_ENV["ADMIN_USERNAME"]
ADMIN_PASSWORD = TEST_ENV["ADMIN_PASSWORD"]
LIBRARIAN_USER = TEST_ENV["LIBRARIAN_USERNAME"]
LIBRARIAN_PASSWORD = TEST_ENV["LIBRARIAN_PASSWORD"]


def make_image_bytes(image_format="PNG", size=(4, 4)):
    buffer = io.BytesIO()
    Image.new("RGB", size, (90, 120, 180)).save(buffer, format=image_format)
    return buffer.getvalue()


class LibraryAppTestCase(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        for suffix in ("", "-journal", "-wal", "-shm"):
            path = Path(str(TEST_DB) + suffix)
            if path.exists():
                path.unlink()
        if TEST_STATIC.exists():
            shutil.rmtree(TEST_STATIC)
        TEST_STATIC.mkdir(parents=True, exist_ok=True)
        os.environ.update(TEST_ENV)
        app_module.app.config.update(
            TESTING=True,
            MAX_CONTENT_LENGTH=1 * 1024 * 1024,
            SESSION_COOKIE_SECURE=False,
        )
        with redirect_stdout(io.StringIO()):
            database.create_database()

    # ---------------------------------------------------------- helpers
    def token(self, client):
        with client.session_transaction() as sess:
            token = sess.get("_csrf_token")
            if not token:
                token = secrets.token_urlsafe(24)
                sess["_csrf_token"] = token
            return token

    def post(self, client, path, data=None, **kwargs):
        payload = dict(data or {})
        if "_csrf_token" not in payload:
            payload["_csrf_token"] = self.token(client)
        return client.post(path, data=payload, **kwargs)

    def login(self, username, password, next_url=None):
        client = app_module.app.test_client()
        data = {"username": username, "password": password}
        if next_url is not None:
            data["next"] = next_url
        response = self.post(client, "/login", data)
        self.assertEqual(response.status_code, 302, self.flashes(client))
        return client

    def flashes(self, client):
        with client.session_transaction() as sess:
            return [message for _category, message in sess.get("_flashes", [])]

    def query(self, sql, params=()):
        connection = database.get_connection()
        try:
            return connection.execute(sql, params).fetchall()
        finally:
            connection.close()

    def add_fixture_book(self, title="Test Book", copies=2,
                         author="Test Author", category="Test Category"):
        self.assertTrue(database.add_books(title, author, category, copies))
        return next(
            book["book_id"] for book in database.get_book()
            if book["title"] == title
        )

    def add_fixture_member(self, name="Test Member", age=25,
                           mobile="555-0100", gender="Other",
                           status="Active"):
        database.add_member(name, age, mobile, gender, status=status)
        return next(
            member[0] for member in database.get_members()
            if member[1] == name
        )

    def book_row(self, book_id):
        return database.get_book_by_id(book_id)

    def member_row(self, member_id):
        return database.get_member_by_id(member_id)

    # ---------------------------------------------------------- startup
    def test_fresh_startup_and_security_headers(self):
        users = database.get_users()
        self.assertEqual(len(users), 2)
        connection = database.get_connection(row_factory=True)
        try:
            rows = connection.execute(
                "SELECT username, password_hash FROM users"
            ).fetchall()
        finally:
            connection.close()
        stored = {row["username"]: row for row in rows}
        for username, password in (
            (ADMIN_USER, ADMIN_PASSWORD), (LIBRARIAN_USER, LIBRARIAN_PASSWORD)
        ):
            self.assertNotIn(password, stored[username]["password_hash"])
            self.assertIsNotNone(database.verify_user(username, password))
        self.assertIsNone(database.verify_user("admin", "admin" + "123"))
        self.assertIsNone(database.verify_user("librarian", "librarian" + "123"))
        self.assertEqual(app_module.app.secret_key, TEST_ENV["SECRET_KEY"])
        self.assertFalse(app_module.app.debug)
        self.assertEqual(database.get_setting("loan_period_days"), "14")

        client = app_module.app.test_client()
        response = client.get("/login")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('name="_csrf_token"', html)
        self.assertIn("Staff sign in", html)
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response.headers["X-Frame-Options"], "SAMEORIGIN")
        self.assertEqual(response.headers["Referrer-Policy"], "same-origin")

        # The sidebar uses a same-origin iframe, so the home page and its
        # framed dashboard must both allow same-origin framing.
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        home = admin.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("<iframe", home.get_data(as_text=True))
        self.assertEqual(home.headers["X-Frame-Options"], "SAMEORIGIN")
        dashboard = admin.get("/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.headers["X-Frame-Options"], "SAMEORIGIN")

    def test_first_run_without_env_generates_passwords_and_secret_key(self):
        script = textwrap.dedent("""
            import io, re, sys
            from contextlib import redirect_stdout
            from pathlib import Path

            sys.path.insert(0, sys.argv[1])
            import database
            database.DB_NAME = Path(sys.argv[2])

            output = io.StringIO()
            with redirect_stdout(output):
                import app as app_module
            text = output.getvalue()
            pairs = re.findall(
                r"Created (Administrator|Librarian) account '([^']+)' "
                r"with generated password: (\\S+)",
                text,
            )
            credentials = {role: (username, password)
                           for role, username, password in pairs}
            assert set(credentials) == {"Administrator", "Librarian"}, pairs
            for role, (username, password) in credentials.items():
                assert len(password) == 16, (role, password)
                assert database.verify_user(username, password) is not None
            assert database.verify_user("admin", "admin" + "123") is None
            assert database.verify_user("librarian", "librarian" + "123") is None
            # A fresh empty database is seeded automatically on startup.
            assert len(database.get_book()) == 50
            assert len(database.get_members()) == 10
            assert len(database.get_visits()) == 58
            assert len(database.get_issued_books()) == 6
            assert sum(1 for book in database.get_book() if book["image_path"]) == 50
            secret = app_module.app.secret_key
            if isinstance(secret, bytes):
                secret = secret.decode()
            assert re.fullmatch(r"[0-9a-f]{64}", secret), secret
        """)
        env = os.environ.copy()
        for key in (
            "ADMIN_USERNAME", "ADMIN_PASSWORD", "LIBRARIAN_USERNAME",
            "LIBRARIAN_PASSWORD", "SECRET_KEY", "SESSION_COOKIE_SECURE",
            "MAX_UPLOAD_MB", "AUTO_SEED_SAMPLE_DATA",
        ):
            env.pop(key, None)
        # Ignore any local .env so this test verifies true first-run defaults.
        env["PYTHON_DOTENV_DISABLED"] = "1"
        first_run_db = TEMP_ROOT / "first_run.db"
        result = subprocess.run(
            [sys.executable, "-c", script, str(PROJECT_ROOT), str(first_run_db)],
            env=env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_auto_seed_can_be_disabled_for_a_clean_start(self):
        script = textwrap.dedent("""
            import sys
            from pathlib import Path

            sys.path.insert(0, sys.argv[1])
            import database
            database.DB_NAME = Path(sys.argv[2])
            import app as app_module
            assert app_module.app is not None
            assert len(database.get_book()) == 0
            assert len(database.get_members()) == 0
            assert len(database.get_visits()) == 0
            assert len(database.get_transactions()) == 0
        """)
        env = os.environ.copy()
        env["AUTO_SEED_SAMPLE_DATA"] = "false"
        clean_db = TEMP_ROOT / "clean_start.db"
        result = subprocess.run(
            [sys.executable, "-c", script, str(PROJECT_ROOT), str(clean_db)],
            env=env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)

    def test_database_initialization_is_idempotent(self):
        extra_password = secrets.token_urlsafe(16)
        database.create_user(
            "extra.staff", extra_password, "Extra Staff", "Librarian"
        )
        database.set_setting("library_name", "My Custom Library")
        database.create_database()
        database.create_database()

        users = database.get_users()
        self.assertEqual(len(users), 3)
        self.assertIsNotNone(
            database.verify_user("extra.staff", extra_password)
        )
        self.assertEqual(database.get_setting("library_name"), "My Custom Library")
        self.assertEqual(len(database.get_book()), 0)
        tables = {
            row[0] for row in self.query(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        self.assertTrue({
            "books", "members", "usage_records", "transactions",
            "users", "settings", "activity_log",
        }.issubset(tables))

        connection = database.get_connection()
        try:
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        finally:
            connection.close()

    # ---------------------------------------------------------- auth
    def test_login_valid_and_invalid_credentials(self):
        client = app_module.app.test_client()
        html = client.get("/login").get_data(as_text=True)
        token = re.search(
            r'name="_csrf_token" value="([^"]+)"', html
        ).group(1)
        response = client.post("/login", data={
            "username": ADMIN_USER,
            "password": "wrong-password",
            "_csrf_token": token,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("Invalid username or password", response.get_data(as_text=True))
        with client.session_transaction() as sess:
            self.assertNotIn("user_id", sess)

        response = client.post("/login", data={
            "username": "nobody",
            "password": ADMIN_PASSWORD,
            "_csrf_token": token,
        })
        self.assertEqual(response.status_code, 200)
        with client.session_transaction() as sess:
            self.assertNotIn("user_id", sess)

        response = client.post("/login", data={
            "username": ADMIN_USER,
            "password": ADMIN_PASSWORD,
            "_csrf_token": token,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/"))
        home = client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn("Dashboard", home.get_data(as_text=True))
        actions = [entry["action"] for entry in database.get_activity_log()]
        self.assertIn("Logged in", actions)

        # A safe local "next" target is honoured; external targets are ignored.
        for unsafe_next in ("//evil.example/steal", "/\\evil.example/steal"):
            other = app_module.app.test_client()
            redirect = self.post(other, "/login", {
                "username": ADMIN_USER, "password": ADMIN_PASSWORD,
                "next": unsafe_next,
            })
            self.assertEqual(redirect.status_code, 302)
            self.assertEqual(redirect.headers["Location"], "/")
            self.assertEqual(other.get("/").status_code, 200)

        response = self.post(client, "/logout")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])
        self.assertEqual(client.get("/").status_code, 302)

    def test_csrf_protection_on_posts(self):
        client = app_module.app.test_client()
        # Login without a token is rejected.
        response = client.post("/login", data={
            "username": ADMIN_USER, "password": ADMIN_PASSWORD,
        })
        self.assertEqual(response.status_code, 400)
        with client.session_transaction() as sess:
            self.assertNotIn("user_id", sess)

        # A token that does not match the session is rejected.
        valid = self.token(client)
        response = client.post("/login", data={
            "username": ADMIN_USER, "password": ADMIN_PASSWORD,
            "_csrf_token": valid + "tampered",
        })
        self.assertEqual(response.status_code, 400)
        with client.session_transaction() as sess:
            self.assertNotIn("user_id", sess)

        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        before = len(database.get_book())
        response = admin.post("/add_book", data={
            "title": "No Token", "author": "A", "category": "C",
            "total_copies": "1",
        })
        self.assertEqual(response.status_code, 400)
        response = self.post(admin, "/add_book", {
            "title": "Bad Token", "author": "A", "category": "C",
            "total_copies": "1", "_csrf_token": "wrong",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(database.get_book()), before)

    def test_unauthenticated_requests_are_redirected(self):
        client = app_module.app.test_client()
        book_id = self.add_fixture_book()
        member_id = self.add_fixture_member()
        for path in (
            "/", "/dashboard", "/books", "/members", "/records",
            f"/member_details/{member_id}", "/analysis", "/activity_log",
            "/add_book", f"/edit_book/{book_id}", "/add_member",
            f"/edit_member/{member_id}", "/settings",
        ):
            response = client.get(path)
            self.assertEqual(response.status_code, 302, path)
            self.assertTrue(
                response.headers["Location"].startswith("/login"), path
            )
        for path in (
            "/issue_book", "/return_book", "/record_visit", "/add_book",
            "/add_member", "/settings/users/add", "/delete_book/1",
        ):
            response = self.post(client, path, {})
            self.assertEqual(response.status_code, 302, path)
            self.assertTrue(
                response.headers["Location"].startswith("/login"), path
            )
        self.assertEqual(len(database.get_book()), 1)
        self.assertEqual(len(database.get_members()), 1)

    # ---------------------------------------------------------- RBAC
    def test_librarian_allowed_pages(self):
        member_id = self.add_fixture_member()
        client = self.login(LIBRARIAN_USER, LIBRARIAN_PASSWORD)
        for path in (
            "/", "/dashboard", "/books", "/members", "/records",
            f"/member_details/{member_id}", "/add_member",
        ):
            self.assertEqual(client.get(path).status_code, 200, path)
        self.assertNotIn("Edit Member", client.get("/members").get_data(as_text=True))

    def test_librarian_cannot_access_admin_routes(self):
        book_id = self.add_fixture_book(copies=2)
        member_id = self.add_fixture_member()
        client = self.login(LIBRARIAN_USER, LIBRARIAN_PASSWORD)

        for path in (
            "/analysis", "/activity_log", "/settings", "/add_book",
            f"/edit_book/{book_id}", f"/edit_member/{member_id}",
        ):
            self.assertEqual(client.get(path).status_code, 403, path)

        post_routes = [
            ("/add_book", {
                "title": "Forbidden Book", "author": "A",
                "category": "C", "total_copies": "1",
            }),
            (f"/edit_book/{book_id}", {
                "title": "Hacked", "author": "A", "category": "C",
                "total_copies": "2",
            }),
            (f"/upload_book_image/{book_id}", {}),
            (f"/delete_book/{book_id}", {}),
            (f"/edit_member/{member_id}", {
                "name": "Hacked", "age": "30", "mobile_number": "1",
                "gender": "Other",
            }),
            (f"/toggle_member_status/{member_id}", {}),
            (f"/delete_member/{member_id}", {}),
            ("/settings", {"library_name": "X", "loan_period_days": "7"}),
            ("/settings/users/add", {
                "username": "new.staff", "full_name": "New Staff",
                "role": "Librarian", "password": secrets.token_urlsafe(12),
            }),
            ("/settings/users/1/password", {
                "password": secrets.token_urlsafe(12),
            }),
            ("/settings/users/1/toggle", {}),
            ("/settings/users/1/delete", {}),
        ]
        for path, data in post_routes:
            response = self.post(client, path, data)
            self.assertEqual(response.status_code, 403, path)

        self.assertEqual(self.book_row(book_id)["title"], "Test Book")
        self.assertEqual(self.member_row(member_id)["name"], "Test Member")
        self.assertEqual(len(database.get_book()), 1)
        self.assertEqual(len(database.get_members()), 1)
        self.assertEqual(len(database.get_users()), 2)
        self.assertEqual(database.get_setting("loan_period_days"), "14")

    def test_deactivated_staff_session_and_login_are_blocked(self):
        librarian = self.login(LIBRARIAN_USER, LIBRARIAN_PASSWORD)
        self.assertEqual(librarian.get("/").status_code, 200)
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        librarian_id = database.get_user_by_username(LIBRARIAN_USER)["user_id"]

        response = self.post(admin, f"/settings/users/{librarian_id}/toggle")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(database.get_user_by_id(librarian_id)["active"], 0)

        # Existing session is ended on the next request.
        response = librarian.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].startswith("/login"))

        fresh = app_module.app.test_client()
        response = self.post(fresh, "/login", {
            "username": LIBRARIAN_USER, "password": LIBRARIAN_PASSWORD,
        })
        self.assertEqual(response.status_code, 200)
        with fresh.session_transaction() as sess:
            self.assertNotIn("user_id", sess)

        self.post(admin, f"/settings/users/{librarian_id}/toggle")
        fresh = self.login(LIBRARIAN_USER, LIBRARIAN_PASSWORD)
        self.assertEqual(fresh.get("/").status_code, 200)

    # ---------------------------------------------------------- books
    def test_admin_add_and_edit_book_with_cover(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        self.assertEqual(admin.get("/add_book").status_code, 200)
        response = self.post(admin, "/add_book", {
            "title": "Covered Book",
            "author": "Cover Author",
            "category": "Fiction",
            "total_copies": "3",
            "image": (io.BytesIO(make_image_bytes("PNG")), "cover.png"),
        }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/books"))

        book = next(
            b for b in database.get_book() if b["title"] == "Covered Book"
        )
        cover = app_module.app.static_folder
        image_file = Path(cover) / book["image_path"]
        self.assertTrue(book["image_path"].startswith("book_images/"))
        self.assertEqual(image_file.suffix, ".png")
        self.assertRegex(image_file.stem, r"^[0-9a-f]{32}$")
        self.assertTrue(image_file.exists())

        response = self.post(admin, f"/edit_book/{book['book_id']}", {
            "title": "Covered Book Revised",
            "author": "New Author",
            "category": "History",
            "total_copies": "5",
        }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 302)
        updated = self.book_row(book["book_id"])
        self.assertEqual(updated["title"], "Covered Book Revised")
        self.assertEqual(updated["author"], "New Author")
        self.assertEqual(updated["category"], "History")
        self.assertEqual(updated["total_copies"], 5)
        self.assertEqual(updated["available_copies"], 5)
        self.assertEqual(updated["image_path"], book["image_path"])

        response = self.post(admin, f"/edit_book/{book['book_id']}", {
            "title": "Covered Book Revised",
            "author": "New Author",
            "category": "History",
            "total_copies": "4",
            "image": (io.BytesIO(make_image_bytes("JPEG")), "new.jpeg"),
        }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 302)
        updated = self.book_row(book["book_id"])
        self.assertEqual(updated["available_copies"], 4)
        self.assertNotEqual(updated["image_path"], book["image_path"])
        self.assertTrue(updated["image_path"].endswith(".jpeg"))
        self.assertTrue((Path(cover) / updated["image_path"]).exists())

        actions = [entry["action"] for entry in database.get_activity_log()]
        self.assertIn("Added book", actions)
        self.assertIn("Edited book", actions)

    def test_add_book_validation_and_duplicate_titles(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        existing_id = self.add_fixture_book(
            title="Existing Title", copies=2, author="Original"
        )
        invalid_payloads = [
            {"title": "", "author": "A", "category": "C", "total_copies": "1"},
            {"title": "T", "author": "", "category": "C", "total_copies": "1"},
            {"title": "T", "author": "A", "category": "", "total_copies": "1"},
            {"title": "T", "author": "A", "category": "C", "total_copies": "abc"},
            {"title": "T", "author": "A", "category": "C", "total_copies": "0"},
            {"author": "A", "category": "C"},
        ]
        for payload in invalid_payloads:
            response = self.post(admin, "/add_book", payload)
            self.assertEqual(response.status_code, 302, payload)
        self.assertEqual(len(database.get_book()), 1)

        response = self.post(admin, "/add_book", {
            "title": " existing title ",
            "author": "Overwrite Attempt",
            "category": "Other",
            "total_copies": "99",
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn("already exists", " ".join(self.flashes(admin)))
        row = self.book_row(existing_id)
        self.assertEqual(row["author"], "Original")
        self.assertEqual(row["total_copies"], 2)
        self.assertEqual(len(database.get_book()), 1)

    def test_edit_book_validation_and_issued_copies_floor(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        book_id = self.add_fixture_book(title="Floor Book", copies=2)
        other_id = self.add_fixture_book(title="Other Book", copies=1)
        member_id = self.add_fixture_member()
        self.assertTrue(database.issue_book(book_id, member_id, "2026-01-01"))
        self.assertTrue(database.issue_book(book_id, member_id, "2026-01-02"))

        response = self.post(admin, f"/edit_book/{book_id}", {
            "title": "Floor Book", "author": "Test Author",
            "category": "Test Category", "total_copies": "1",
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn("cannot be less", " ".join(self.flashes(admin)))
        self.assertEqual(self.book_row(book_id)["total_copies"], 2)

        response = self.post(admin, f"/edit_book/{book_id}", {
            "title": "", "author": "Test Author",
            "category": "Test Category", "total_copies": "3",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.book_row(book_id)["total_copies"], 2)

        response = self.post(admin, f"/edit_book/{book_id}", {
            "title": "Other Book", "author": "Test Author",
            "category": "Test Category", "total_copies": "3",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.book_row(book_id)["title"], "Floor Book")

        response = self.post(admin, f"/edit_book/{book_id}", {
            "title": "Floor Book", "author": "Test Author",
            "category": "Test Category", "total_copies": "3",
        })
        self.assertEqual(response.status_code, 302)
        row = self.book_row(book_id)
        self.assertEqual(row["total_copies"], 3)
        self.assertEqual(row["available_copies"], 1)

        self.assertEqual(admin.get("/edit_book/9999").status_code, 302)
        self.assertEqual(self.post(admin, "/delete_book/9999").status_code, 302)
        self.assertIsNone(database.get_book_by_id(9999))
        self.assertEqual(self.book_row(other_id)["title"], "Other Book")

    def test_cover_upload_validation_and_size_limit(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        cover_dir = TEST_STATIC / "book_images"
        base = {
            "title": "Image Validation", "author": "A",
            "category": "C", "total_copies": "1",
        }

        bad_files = [
            (b"plain text", "notes.txt"),
            (b"not really a png", "fake.png"),
            (make_image_bytes("PNG"), "mismatch.jpg"),
            (b"", "empty.png"),
            (b"GIF89a" + b"\x00" * 20, "anim.gif"),
        ]
        for content, filename in bad_files:
            payload = dict(base, image=(io.BytesIO(content), filename))
            response = self.post(
                admin, "/add_book", payload, content_type="multipart/form-data"
            )
            self.assertEqual(response.status_code, 302, filename)
        self.assertEqual(len(database.get_book()), 0)
        self.assertFalse(
            cover_dir.exists() and any(cover_dir.iterdir())
        )

        oversized = make_image_bytes("PNG")[:8] + b"0" * (1024 * 1024 + 4096)
        payload = dict(base, image=(io.BytesIO(oversized), "huge.png"))
        response = self.post(
            admin, "/add_book", payload, content_type="multipart/form-data"
        )
        self.assertEqual(response.status_code, 413)
        body = response.get_data(as_text=True)
        self.assertIn("File Too Large", body)
        self.assertIn("maximum upload size", body.lower())
        self.assertEqual(len(database.get_book()), 0)

        book_id = self.add_fixture_book(title="Upload Target", copies=1)
        response = self.post(admin, f"/upload_book_image/{book_id}", {
            "image": (io.BytesIO(b"bad"), "bad.png"),
        }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(self.book_row(book_id)["image_path"])

        response = self.post(admin, f"/upload_book_image/{book_id}", {
            "image": (io.BytesIO(make_image_bytes("WEBP")), "cover.webp"),
        }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 302)
        stored = self.book_row(book_id)["image_path"]
        self.assertTrue(stored.startswith("book_images/"))
        self.assertTrue((Path(app_module.app.static_folder) / stored).exists())

        response = self.post(admin, "/upload_book_image/9999", {})
        self.assertEqual(response.status_code, 302)

    def test_delete_book_rules(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        book_id = self.add_fixture_book(copies=1)
        member_id = self.add_fixture_member()
        self.assertTrue(database.issue_book(book_id, member_id, "2026-03-01"))

        self.post(admin, f"/delete_book/{book_id}")
        self.assertIsNotNone(self.book_row(book_id))
        self.assertIn("Cannot delete", " ".join(self.flashes(admin)))

        transaction = self.query(
            "SELECT transaction_id FROM transactions WHERE book_id = ?",
            (book_id,),
        )[0][0]
        self.assertTrue(database.return_book(transaction, "2026-03-05"))
        self.post(admin, f"/delete_book/{book_id}")
        self.assertIsNone(self.book_row(book_id))
        self.assertEqual(
            self.query("SELECT * FROM transactions WHERE book_id = ?", (book_id,)),
            [],
        )

    # ---------------------------------------------------------- members
    def test_member_registration_and_validation(self):
        librarian = self.login(LIBRARIAN_USER, LIBRARIAN_PASSWORD)
        self.assertEqual(librarian.get("/add_member").status_code, 200)

        invalid_payloads = [
            {"name": "", "age": "20", "mobile_number": "555", "gender": "Male"},
            {"name": "No Age", "age": "abc", "mobile_number": "555", "gender": "Male"},
            {"name": "Zero Age", "age": "0", "mobile_number": "555", "gender": "Male"},
            {"name": "Bad Gender", "age": "20", "mobile_number": "555", "gender": "Alien"},
            {"name": "Missing Fields"},
        ]
        for payload in invalid_payloads:
            response = self.post(librarian, "/add_member", payload)
            self.assertEqual(response.status_code, 302, payload)
        self.assertEqual(len(database.get_members()), 0)

        response = self.post(librarian, "/add_member", {
            "name": "New Reader",
            "age": "27",
            "mobile_number": "555-0199",
            "gender": "Female",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/members"))
        members = database.get_members()
        self.assertEqual(len(members), 1)
        self.assertEqual(members[0][1], "New Reader")
        self.assertEqual(members[0][2], 27)
        self.assertEqual(members[0][3], "555-0199")
        self.assertEqual(members[0][4], "Female")
        self.assertEqual(members[0][6], "Active")
        actions = [entry["action"] for entry in database.get_activity_log()]
        self.assertIn("Registered member", actions)

    def test_member_edit_status_details_and_validation(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        member_id = self.add_fixture_member()
        fallback_id = self.add_fixture_member(
            name="Fallback Member", mobile=None, gender="Other"
        )

        response = self.post(admin, f"/edit_member/{member_id}", {
            "name": "Renamed Member",
            "age": "31",
            "mobile_number": "",
            "gender": "Female",
        })
        self.assertEqual(response.status_code, 302)
        row = self.member_row(member_id)
        self.assertEqual(row["name"], "Renamed Member")
        self.assertEqual(row["age"], 31)
        self.assertIsNone(row["mobile_number"])
        self.assertEqual(row["gender"], "Female")

        for payload in (
            {"name": "", "age": "20", "mobile_number": "", "gender": "Male"},
            {"name": "A", "age": "nope", "mobile_number": "", "gender": "Male"},
            {"name": "A", "age": "0", "mobile_number": "", "gender": "Male"},
            {"name": "A", "age": "20", "mobile_number": "", "gender": "Bad"},
        ):
            response = self.post(admin, f"/edit_member/{member_id}", payload)
            self.assertEqual(response.status_code, 302, payload)
            self.assertEqual(self.member_row(member_id)["name"], "Renamed Member")

        response = self.post(admin, f"/toggle_member_status/{member_id}")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.member_row(member_id)["status"], "Inactive")
        self.post(admin, f"/toggle_member_status/{member_id}")
        self.assertEqual(self.member_row(member_id)["status"], "Active")

        # Missing values render the em dash fallback (not garbled text).
        details = admin.get(f"/member_details/{fallback_id}")
        self.assertEqual(details.status_code, 200)
        html = details.get_data(as_text=True)
        self.assertIn("\u2014", html)
        self.assertNotIn("\ufffd", html)

        self.post(admin, "/toggle_member_status/9999")
        self.post(admin, "/delete_member/9999")
        self.assertEqual(admin.get("/member_details/9999").status_code, 302)

    def test_visit_recording_and_validation(self):
        librarian = self.login(LIBRARIAN_USER, LIBRARIAN_PASSWORD)
        member_id = self.add_fixture_member()
        inactive_id = self.add_fixture_member(
            name="Inactive Reader", status="Inactive"
        )
        today = date.today()
        future = today + timedelta(days=1)

        self.assertEqual(librarian.get("/members").status_code, 200)
        response = self.post(librarian, "/record_visit", {
            "member_id": str(member_id), "visit_date": today.isoformat(),
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(database.get_member_visits(member_id)), 1)
        self.post(librarian, "/record_visit", {
            "member_id": str(member_id),
            "visit_date": (today - timedelta(days=1)).isoformat(),
        })
        self.assertEqual(len(database.get_member_visits(member_id)), 2)

        for payload in (
            {"member_id": str(member_id), "visit_date": future.isoformat()},
            {"member_id": str(member_id), "visit_date": "not-a-date"},
            {"member_id": str(member_id), "visit_date": "2026-02-30"},
            {"member_id": str(inactive_id), "visit_date": today.isoformat()},
            {"member_id": "9999", "visit_date": today.isoformat()},
            {},
        ):
            response = self.post(librarian, "/record_visit", payload)
            self.assertEqual(response.status_code, 302, payload)
        self.assertEqual(len(database.get_member_visits(member_id)), 2)
        self.assertEqual(len(database.get_member_visits(inactive_id)), 0)

        details = librarian.get(f"/member_details/{member_id}")
        self.assertEqual(details.status_code, 200)
        self.assertIn(today.isoformat(), details.get_data(as_text=True))
        actions = [entry["action"] for entry in database.get_activity_log()]
        self.assertIn("Recorded visit", actions)

    # ---------------------------------------------------------- transactions
    def test_issue_and_return_flow(self):
        client = self.login(LIBRARIAN_USER, LIBRARIAN_PASSWORD)
        book_id = self.add_fixture_book(copies=2)
        member_id = self.add_fixture_member()
        inactive_id = self.add_fixture_member(
            name="Inactive Member", status="Inactive"
        )

        response = self.post(client, "/issue_book", {
            "book_id": str(book_id),
            "member_id": str(member_id),
            "issue_date": "2026-01-10",
        })
        self.assertEqual(response.status_code, 302)
        rows = self.query(
            "SELECT transaction_id, issue_date, due_date, return_date "
            "FROM transactions WHERE book_id = ? ORDER BY transaction_id",
            (book_id,),
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "2026-01-10")
        self.assertEqual(rows[0][2], "2026-01-24")
        self.assertIsNone(rows[0][3])
        self.assertEqual(self.book_row(book_id)["available_copies"], 1)

        # Second copy issued; then the title is unavailable.
        self.post(client, "/issue_book", {
            "book_id": str(book_id), "member_id": str(member_id),
            "issue_date": "2026-01-11",
        })
        self.assertEqual(self.book_row(book_id)["available_copies"], 0)
        self.post(client, "/issue_book", {
            "book_id": str(book_id), "member_id": str(member_id),
            "issue_date": "2026-01-12",
        })
        self.assertEqual(
            len(self.query("SELECT * FROM transactions WHERE book_id = ?", (book_id,))),
            2,
        )

        # Invalid submissions do not create loans or crash.
        for payload in (
            {"book_id": str(book_id), "member_id": str(member_id)},
            {"book_id": str(book_id), "member_id": str(member_id),
             "issue_date": "2026-13-99"},
            {"book_id": "9999", "member_id": str(member_id),
             "issue_date": "2026-01-12"},
            {},
        ):
            response = self.post(client, "/issue_book", payload)
            self.assertEqual(response.status_code, 302, payload)
        self.assertEqual(
            len(self.query("SELECT * FROM transactions WHERE book_id = ?", (book_id,))),
            2,
        )

        second_book = self.add_fixture_book(title="Open Book", copies=1)
        self.post(client, "/issue_book", {
            "book_id": str(second_book), "member_id": str(inactive_id),
            "issue_date": "2026-01-10",
        })
        self.assertEqual(self.book_row(second_book)["available_copies"], 1)

        # Issue dates are normalized to YYYY-MM-DD before storing.
        self.post(client, "/issue_book", {
            "book_id": str(second_book), "member_id": str(member_id),
            "issue_date": "2026-1-10",
        })
        normalized = self.query(
            "SELECT issue_date, due_date FROM transactions WHERE book_id = ?",
            (second_book,),
        )
        self.assertEqual(normalized, [("2026-01-10", "2026-01-24")])

        self.assertEqual(client.get("/records").status_code, 200)

        # Return date before issue date or malformed is rejected.
        first_transaction = rows[0][0]
        for bad_date in ("2026-01-09", "not-a-date", "2026-02-30"):
            self.post(client, "/return_book", {
                "transaction_id": str(first_transaction),
                "return_date": bad_date,
            })
            self.assertIsNone(self.query(
                "SELECT return_date FROM transactions WHERE transaction_id = ?",
                (first_transaction,),
            )[0][0])
        self.assertEqual(self.book_row(book_id)["available_copies"], 0)

        self.post(client, "/return_book", {
            "transaction_id": str(first_transaction),
            "return_date": "2026-01-20",
        })
        returned = self.query(
            "SELECT return_date FROM transactions WHERE transaction_id = ?",
            (first_transaction,),
        )[0][0]
        self.assertEqual(returned, "2026-01-20")
        self.assertEqual(self.book_row(book_id)["available_copies"], 1)

        # Returning the same loan twice is rejected without adding a copy.
        self.post(client, "/return_book", {
            "transaction_id": str(first_transaction),
            "return_date": "2026-01-21",
        })
        self.assertEqual(self.book_row(book_id)["available_copies"], 1)
        for payload in (
            {"transaction_id": "9999", "return_date": "2026-01-21"},
            {"transaction_id": str(first_transaction)},
            {},
        ):
            response = self.post(client, "/return_book", payload)
            self.assertEqual(response.status_code, 302, payload)

        actions = [entry["action"] for entry in database.get_activity_log()]
        self.assertIn("Issued book", actions)
        self.assertIn("Returned book", actions)

    def test_delete_member_and_book_rules_with_open_loans(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        book_id = self.add_fixture_book(copies=1)
        member_id = self.add_fixture_member()

        # Visits are removed together with the member.
        self.assertTrue(database.record_visit(member_id, "2026-04-01"))
        self.assertTrue(database.issue_book(book_id, member_id, "2026-04-02"))
        self.post(admin, f"/delete_member/{member_id}")
        self.assertIsNotNone(self.member_row(member_id))
        self.post(admin, f"/delete_book/{book_id}")
        self.assertIsNotNone(self.book_row(book_id))

        transaction_id = self.query(
            "SELECT transaction_id FROM transactions WHERE book_id = ?",
            (book_id,),
        )[0][0]
        self.assertTrue(database.return_book(transaction_id, "2026-04-05"))
        self.post(admin, f"/delete_member/{member_id}")
        self.assertIsNone(self.member_row(member_id))
        self.assertEqual(
            self.query("SELECT * FROM usage_records WHERE member_id = ?", (member_id,)),
            [],
        )
        self.assertEqual(
            self.query("SELECT * FROM transactions WHERE member_id = ?", (member_id,)),
            [],
        )
        self.post(admin, f"/delete_book/{book_id}")
        self.assertIsNone(self.book_row(book_id))
        self.assertEqual(self.query("PRAGMA foreign_key_check"), [])

    # ---------------------------------------------------------- settings
    def test_admin_settings_and_validation(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        self.assertEqual(admin.get("/settings").status_code, 200)

        for payload in (
            {"library_name": "", "loan_period_days": "14"},
            {"library_name": "X" * 81, "loan_period_days": "14"},
            {"library_name": "Valid Name", "loan_period_days": "0"},
            {"library_name": "Valid Name", "loan_period_days": "91"},
            {"library_name": "Valid Name", "loan_period_days": "abc"},
        ):
            response = self.post(admin, "/settings", payload)
            self.assertEqual(response.status_code, 200, payload)
        self.assertEqual(database.get_setting("library_name"), "City Library")
        self.assertEqual(database.get_setting("loan_period_days"), "14")

        response = self.post(admin, "/settings", {
            "library_name": "Test Public Library",
            "loan_period_days": "21",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(database.get_setting("library_name"), "Test Public Library")
        self.assertEqual(database.get_setting("loan_period_days"), "21")

        # New loans use the configured loan period.
        book_id = self.add_fixture_book(copies=1)
        member_id = self.add_fixture_member()
        self.post(admin, "/issue_book", {
            "book_id": str(book_id), "member_id": str(member_id),
            "issue_date": "2026-05-01",
        })
        due_date = self.query(
            "SELECT due_date FROM transactions WHERE book_id = ?", (book_id,)
        )[0][0]
        self.assertEqual(due_date, "2026-05-22")
        anonymous = app_module.app.test_client()
        self.assertIn(
            "Test Public Library",
            anonymous.get("/login").get_data(as_text=True),
        )

    def test_staff_account_management_and_guards(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        admin_row = database.get_user_by_username(ADMIN_USER)
        admin_id = admin_row["user_id"]
        valid_password = secrets.token_urlsafe(16)
        second_password = secrets.token_urlsafe(16)
        reset_password = secrets.token_urlsafe(16)

        # Validation failures.
        for payload in (
            {"username": "ab", "full_name": "Short", "role": "Librarian",
             "password": valid_password},
            {"username": "valid.user", "full_name": "", "role": "Librarian",
             "password": valid_password},
            {"username": "valid.user", "full_name": "Valid", "role": "Owner",
             "password": valid_password},
            {"username": "valid.user", "full_name": "Valid", "role": "Librarian",
             "password": "short"},
        ):
            self.post(admin, "/settings/users/add", payload)
        self.assertEqual(len(database.get_users()), 2)

        self.post(admin, "/settings/users/add", {
            "username": "desk.staff", "full_name": "Desk Staff",
            "role": "Librarian", "password": valid_password,
        })
        self.assertIsNotNone(database.verify_user("desk.staff", valid_password))
        staff = database.get_user_by_username("desk.staff")
        staff_id = staff["user_id"]

        # Duplicate username rejected.
        self.post(admin, "/settings/users/add", {
            "username": "desk.staff", "full_name": "Duplicate",
            "role": "Librarian", "password": second_password,
        })
        self.assertEqual(len(database.get_users()), 3)

        # Update name/role, reset password, deactivate and delete.
        self.post(admin, f"/settings/users/{staff_id}/update", {
            "full_name": "Senior Desk Staff", "role": "Administrator",
        })
        staff = database.get_user_by_id(staff_id)
        self.assertEqual(staff["full_name"], "Senior Desk Staff")
        self.assertEqual(staff["role"], "Administrator")

        self.post(admin, f"/settings/users/{staff_id}/password", {
            "password": reset_password,
        })
        self.assertIsNone(database.verify_user("desk.staff", valid_password))
        self.assertIsNotNone(database.verify_user("desk.staff", reset_password))

        self.post(admin, f"/settings/users/{staff_id}/toggle")
        self.assertEqual(database.get_user_by_id(staff_id)["active"], 0)
        self.assertIsNone(database.verify_user("desk.staff", reset_password))

        self.post(admin, f"/settings/users/{staff_id}/toggle")
        self.assertEqual(database.get_user_by_id(staff_id)["active"], 1)

        # Self-protection and last-administrator guards.
        self.post(admin, f"/settings/users/{admin_id}/toggle")
        self.assertEqual(database.get_user_by_id(admin_id)["active"], 1)
        self.post(admin, f"/settings/users/{admin_id}/delete")
        self.assertIsNotNone(database.get_user_by_id(admin_id))
        self.post(admin, f"/settings/users/{admin_id}/update", {
            "full_name": "Renamed Admin", "role": "Librarian",
        })
        self.assertEqual(database.get_user_by_id(admin_id)["role"], "Administrator")

        # Remove the second administrator and confirm the remaining account
        # is still active and protected.
        self.post(admin, f"/settings/users/{staff_id}/toggle")
        self.post(admin, f"/settings/users/{staff_id}/delete")
        self.assertIsNone(database.get_user_by_id(staff_id))
        self.assertEqual(database.get_user_by_id(admin_id)["active"], 1)
        self.assertEqual(database.get_user_by_id(admin_id)["role"], "Administrator")

    # ---------------------------------------------------------- reports
    def test_analysis_dashboard_and_activity_log(self):
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        book_id = self.add_fixture_book(copies=2)
        member_id = self.add_fixture_member()
        database.record_visit(member_id, date.today().isoformat())
        self.assertTrue(database.issue_book(book_id, member_id, "2026-01-01"))

        dashboard = admin.get("/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertTrue((TEST_STATIC / "library_overview.png").exists())

        response = admin.get("/analysis")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Total Visits", html)
        self.assertIn("Participation Rate", html)
        for chart in ("books_by_category.png", "category_reads.png",
                      "visits_overview.png"):
            self.assertTrue((TEST_STATIC / chart).exists(), chart)
        self.assertNotIn("\ufffd", html)

        log_response = admin.get("/activity_log")
        self.assertEqual(log_response.status_code, 200)
        log_html = log_response.get_data(as_text=True)
        self.assertIn("Logged in", log_html)
        self.assertNotIn(ADMIN_PASSWORD, log_html)
        self.assertNotIn(LIBRARIAN_PASSWORD, log_html)

    # ---------------------------------------------------------- seed data
    def test_auto_seed_only_runs_when_library_database_is_empty(self):
        output = io.StringIO()
        with redirect_stdout(output):
            seeded = seed_module.seed_database_if_empty()
        self.assertTrue(seeded)
        self.assertEqual(len(database.get_book()), 50)
        self.assertEqual(len(database.get_members()), 10)
        self.assertEqual(len(database.get_visits()), 58)
        self.assertEqual(len(database.get_transactions()), 30)
        self.assertEqual(
            sum(1 for book in database.get_book() if book["image_path"]), 50
        )

        database.add_books("Custom Persistent Book", "Me", "Custom", 3)
        self.add_fixture_member(name="Custom Persistent Member", age=44)
        before = {
            table: self.query(f"SELECT COUNT(*) FROM {table}")[0][0]
            for table in ("books", "members", "usage_records", "transactions")
        }
        second_output = io.StringIO()
        with redirect_stdout(second_output):
            seeded_again = seed_module.seed_database_if_empty()
        self.assertFalse(seeded_again)
        self.assertIn(
            "Library data already exists - skipping automatic sample seed",
            second_output.getvalue(),
        )
        after = {
            table: self.query(f"SELECT COUNT(*) FROM {table}")[0][0]
            for table in ("books", "members", "usage_records", "transactions")
        }
        self.assertEqual(after, before)
        self.assertEqual(after["books"], 51)
        self.assertEqual(after["members"], 11)

    def test_existing_sample_book_without_cover_gets_bundled_cover(self):
        with redirect_stdout(io.StringIO()):
            seed_module.seed_database()
        book = next(
            item for item in database.get_book() if item["title"] == "Shadow Slave"
        )
        expected_cover = seed_module.BOOK_COVERS["Shadow Slave"]
        self.assertEqual(book["image_path"], expected_cover)

        database.update_book_image(book["book_id"], None)
        self.assertIsNone(database.get_book_by_id(book["book_id"])["image_path"])
        output = io.StringIO()
        with redirect_stdout(output):
            seeded = seed_module.seed_database_if_empty()
        self.assertFalse(seeded)
        self.assertIn("Library data already exists", output.getvalue())
        self.assertIn("Restored bundled covers for 1 sample book(s)", output.getvalue())
        self.assertEqual(
            database.get_book_by_id(book["book_id"])["image_path"],
            expected_cover,
        )

    def test_auto_seed_skips_database_with_existing_data(self):
        self.add_fixture_book(title="Only Existing Book")
        self.add_fixture_member(name="Only Existing Member")
        output = io.StringIO()
        with redirect_stdout(output):
            seeded = seed_module.seed_database_if_empty()
        self.assertFalse(seeded)
        self.assertIn("Library data already exists", output.getvalue())
        self.assertEqual(len(database.get_book()), 1)
        self.assertEqual(len(database.get_members()), 1)
        self.assertEqual(len(database.get_visits()), 0)
        self.assertEqual(len(database.get_transactions()), 0)

    def test_sample_seed_is_idempotent_and_preserves_existing_data(self):
        output = io.StringIO()
        with redirect_stdout(output):
            seed_module.seed_database()

        def counts():
            return {
                table: self.query(f"SELECT COUNT(*) FROM {table}")[0][0]
                for table in (
                    "books", "members", "usage_records", "transactions",
                    "users", "settings",
                )
            }

        first = counts()
        self.assertEqual(first["books"], 50)
        self.assertEqual(first["members"], 10)
        self.assertEqual(first["usage_records"], 58)
        self.assertEqual(first["transactions"], 30)
        self.assertEqual(first["users"], 2)
        self.assertEqual(
            self.query("SELECT COUNT(*) FROM transactions WHERE return_date IS NULL")[0][0],
            6,
        )

        # Bundled sample covers are committed and matched to each seeded book.
        self.assertFalse((TEST_STATIC / "book_images").exists())
        covers = seed_module.BOOK_COVERS
        self.assertEqual(set(covers), {book[0] for book in seed_module.BOOKS})
        self.assertEqual(len(set(covers.values())), 50)
        for cover in covers.values():
            self.assertTrue(
                (PROJECT_ROOT / "static" / cover).is_file(), cover
            )
        self.assertEqual(
            self.query(
                "SELECT COUNT(*) FROM books WHERE image_path IS NOT NULL"
            )[0][0],
            50,
        )
        admin = self.login(ADMIN_USER, ADMIN_PASSWORD)
        books_response = admin.get("/books")
        self.assertEqual(books_response.status_code, 200)
        books_html = books_response.get_data(as_text=True)
        self.assertEqual(books_html.count("book-cover-placeholder"), 0)
        self.assertEqual(books_html.count('class="book-cover"'), 50)
        self.assertEqual(books_html.count("/static/book_images/"), 50)
        sample_book = database.get_book()[0]
        edit_response = admin.get(f"/edit_book/{sample_book['book_id']}")
        self.assertEqual(edit_response.status_code, 200)
        edit_html = edit_response.get_data(as_text=True)
        self.assertNotIn("No cover image yet.", edit_html)
        self.assertIn("Leave the file field empty to keep this cover.", edit_html)
        self.assertIn("/static/book_images/", edit_html)

        # Custom edits/additions must survive re-seeding untouched.
        connection = database.get_connection()
        try:
            connection.execute(
                "UPDATE books SET author = ?, total_copies = 77, available_copies = 77 "
                "WHERE title = ?",
                ("Custom Author", "Shadow Slave"),
            )
            connection.execute(
                "UPDATE members SET age = 99 WHERE name = ?", ("Charlotte",)
            )
            connection.commit()
        finally:
            connection.close()
        database.add_books("Custom Persistent Book", "Me", "Custom", 3)
        custom_member_id = self.add_fixture_member(
            name="Custom Persistent Member", age=44
        )
        after_edits = counts()

        second_output = io.StringIO()
        with redirect_stdout(second_output):
            seed_module.seed_database()
        after_second_seed = counts()
        # Existing records are preserved and no duplicates are added.
        self.assertEqual(after_second_seed, after_edits)
        second_text = second_output.getvalue()
        for expected in (
            "skipping book seed", "skipping member seed", "skipping visit seed",
            "skipping issue seed", "skipping history seed",
        ):
            self.assertIn(expected, second_text)
        shadow = next(
            b for b in database.get_book() if b["title"] == "Shadow Slave"
        )
        self.assertEqual(shadow["author"], "Custom Author")
        self.assertEqual(shadow["total_copies"], 77)
        charlotte = next(
            m for m in database.get_members() if m[1] == "Charlotte"
        )
        self.assertEqual(charlotte[2], 99)
        self.assertIsNotNone(database.get_member_by_id(custom_member_id))
        titles = [b["title"] for b in database.get_book()]
        self.assertEqual(len(titles), len(set(titles)))
        self.assertEqual(
            self.query(
                "SELECT COUNT(*) FROM usage_records"
            )[0][0],
            58,
        )

    def test_sample_seed_adds_missing_records_without_overwriting(self):
        database.add_books("Shadow Slave", "Existing Author", "Existing Cat", 99)
        existing_member_id = self.add_fixture_member(name="Real Member", age=33)
        with redirect_stdout(io.StringIO()):
            seed_module.seed_database()

        books = database.get_book()
        self.assertEqual(len(books), 50)
        shadow = next(b for b in books if b["title"] == "Shadow Slave")
        self.assertEqual(shadow["author"], "Existing Author")
        self.assertEqual(shadow["category"], "Existing Cat")
        self.assertEqual(shadow["total_copies"], 99)
        members = database.get_members()
        self.assertEqual(len(members), 11)
        self.assertIsNotNone(database.get_member_by_id(existing_member_id))
        self.assertEqual(len(database.get_visits()), 58)


def tearDownModule():
    # The real local database and real static assets must be untouched.
    if REAL_DB_DIGEST_BEFORE is not None:
        assert file_digest(REAL_DB) == REAL_DB_DIGEST_BEFORE, (
            "The real library.db was modified during tests!"
        )
    real_covers_after = (
        sorted(p.name for p in REAL_BOOK_IMAGES.iterdir())
        if REAL_BOOK_IMAGES.exists() else None
    )
    assert real_covers_after == REAL_COVERS_BEFORE, (
        "Real cover images were modified during tests!"
    )
    assert {
        name: file_digest(REAL_STATIC / name) for name in CHART_FILES
    } == REAL_CHARTS_BEFORE, "Real generated charts were modified during tests!"

    shutil.rmtree(TEMP_ROOT, ignore_errors=True)
    for key, value in ORIGINAL_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


if __name__ == "__main__":
    unittest.main()
