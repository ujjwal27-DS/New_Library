import os
import secrets
import sqlite3
import string
from pathlib import Path
from datetime import datetime, timedelta

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash

# Load optional local settings from .env (real environment variables win).
load_dotenv()

DB_NAME = Path(__file__).parent / "library.db"

ROLES = ("Administrator", "Librarian")

# Staff accounts created only when the users table is empty.
DEFAULT_ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME") or "admin"
DEFAULT_LIBRARIAN_USERNAME = os.environ.get("LIBRARIAN_USERNAME") or "librarian"
MIN_PASSWORD_LENGTH = 8

DEFAULT_SETTINGS = {
    "library_name": "City Library",
    "loan_period_days": "14",
}


def get_connection(row_factory=False):
    """Open a connection with foreign key enforcement enabled."""
    connection = sqlite3.connect(DB_NAME)
    connection.execute("PRAGMA foreign_keys = ON")
    if row_factory:
        connection.row_factory = sqlite3.Row
    return connection


def create_database():
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS books(
        book_id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        category TEXT,
        author TEXT,
        total_copies INTEGER NOT NULL,
        available_copies INTEGER NOT NULL,
        image_path TEXT,
        CHECK(total_copies >= 0),
        CHECK(available_copies >= 0),
        CHECK(available_copies <= total_copies)
        )
    """)
    cursor.execute("PRAGMA table_info(books)")
    columns = [column[1] for column in cursor.fetchall()]
    if "image_path" not in columns:
        cursor.execute("ALTER TABLE books ADD COLUMN image_path TEXT")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS members(
        member_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        age INTEGER,
        mobile_number TEXT,
        gender TEXT,
        status TEXT NOT NULL DEFAULT 'Active'
        )
    """)

    cursor.execute("PRAGMA table_info(members)")
    columns = [column[1] for column in cursor.fetchall()]
    if "status" not in columns:
        cursor.execute("""
        ALTER TABLE members
        ADD COLUMN status TEXT NOT NULL DEFAULT 'Active'
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS usage_records(
        usage_id INTEGER PRIMARY KEY AUTOINCREMENT,
        member_id INTEGER NOT NULL,
        visit_date TEXT NOT NULL,
        FOREIGN KEY(member_id) REFERENCES members(member_id)
        )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS transactions(
        transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
        book_id INTEGER NOT NULL,
        member_id INTEGER NOT NULL,
        issue_date TEXT NOT NULL,
        return_date TEXT,
        FOREIGN KEY(book_id) REFERENCES books(book_id),
        FOREIGN KEY(member_id) REFERENCES members(member_id),
        CHECK(return_date IS NULL OR return_date >= issue_date)
    )
    """)

    cursor.execute("PRAGMA table_info(transactions)")
    columns = [column[1] for column in cursor.fetchall()]

    if "due_date" not in columns:
        cursor.execute("""
            ALTER TABLE transactions
            ADD COLUMN due_date TEXT
        """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'Librarian',
        active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        CHECK(role IN ('Administrator', 'Librarian')),
        CHECK(active IN (0, 1))
        )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings(
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
        )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS activity_log(
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL,
        action TEXT NOT NULL,
        details TEXT,
        created_at TEXT NOT NULL
        )
    """)

    connection.commit()
    connection.close()

    ensure_default_users()
    ensure_default_settings()


def _generate_password(length=16):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _initial_password(env_var):
    """Read a first-run password from the environment or generate one."""
    password = os.environ.get(env_var, "")
    if password:
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValueError(
                f"{env_var} must be at least {MIN_PASSWORD_LENGTH} characters."
            )
        return password, False
    return _generate_password(), True


def ensure_default_users():
    """Create the first admin and librarian accounts when none exist.

    Passwords come from ADMIN_PASSWORD / LIBRARIAN_PASSWORD. If unset, a
    strong random password is generated, printed once, and stored hashed.
    """
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM users")
        if cursor.fetchone()[0] > 0:
            return

        defaults = [
            (
                DEFAULT_ADMIN_USERNAME,
                "ADMIN_PASSWORD",
                "Administrator",
                "Library Administrator",
            ),
            (
                DEFAULT_LIBRARIAN_USERNAME,
                "LIBRARIAN_PASSWORD",
                "Librarian",
                "Library Librarian",
            ),
        ]

        # Resolve and validate every password before creating any account.
        accounts = []
        seen = set()
        for username, password_env, role, full_name in defaults:
            if username in seen:
                continue
            seen.add(username)
            password, generated = _initial_password(password_env)
            accounts.append((username, password, generated, role, full_name))

        generated_accounts = []
        for username, password, generated, role, full_name in accounts:
            cursor.execute("""
                INSERT INTO users (username, password_hash, full_name, role)
                VALUES (?, ?, ?, ?)
            """, (username, generate_password_hash(password), full_name, role))
            if generated:
                generated_accounts.append((role, username, password))

        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    for role, username, password in generated_accounts:
        print(
            f"Created {role} account '{username}' with generated password: "
            f"{password}"
        )
        print("  Save this password now - it will not be shown again.")


def ensure_default_settings():
    connection = get_connection()
    cursor = connection.cursor()
    for key, value in DEFAULT_SETTINGS.items():
        cursor.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            (key, value),
        )
    connection.commit()
    connection.close()


def get_user_by_username(username):
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cursor.fetchone()
    connection.close()
    return user


def get_user_by_id(user_id):
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()
    connection.close()
    return user


def verify_user(username, password):
    """Return the user row when credentials are valid and the account is active."""
    user = get_user_by_username(username)
    if user is None or not user["active"]:
        return None
    if not check_password_hash(user["password_hash"], password):
        return None
    return user


def get_users():
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("""
        SELECT user_id, username, full_name, role, active, created_at
        FROM users
        ORDER BY
            CASE role WHEN 'Administrator' THEN 0 ELSE 1 END,
            username COLLATE NOCASE
    """)
    users = cursor.fetchall()
    connection.close()
    return users


def create_user(username, password, full_name, role):
    if role not in ROLES:
        return False
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            INSERT INTO users (username, password_hash, full_name, role)
            VALUES (?, ?, ?, ?)
        """, (username, generate_password_hash(password), full_name, role))
    except sqlite3.IntegrityError:
        connection.close()
        return False

    connection.commit()
    connection.close()
    return True


def update_user(user_id, full_name, role):
    if role not in ROLES:
        return False
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        UPDATE users
        SET full_name = ?, role = ?
        WHERE user_id = ?
    """, (full_name, role, user_id))
    updated = cursor.rowcount > 0
    connection.commit()
    connection.close()
    return updated


def update_user_password(user_id, password):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        "UPDATE users SET password_hash = ? WHERE user_id = ?",
        (generate_password_hash(password), user_id),
    )
    updated = cursor.rowcount > 0
    connection.commit()
    connection.close()
    return updated


def set_user_active(user_id, active):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        "UPDATE users SET active = ? WHERE user_id = ?",
        (1 if active else 0, user_id),
    )
    updated = cursor.rowcount > 0
    connection.commit()
    connection.close()
    return updated


def delete_user(user_id):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
    deleted = cursor.rowcount > 0
    connection.commit()
    connection.close()
    return deleted


def count_active_admins(exclude_user_id=None):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM users
        WHERE role = 'Administrator'
        AND active = 1
        AND user_id != ?
    """, (exclude_user_id or 0,))
    count = cursor.fetchone()[0]
    connection.close()
    return count


def get_setting(key, default=None):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cursor.fetchone()
    connection.close()
    return row[0] if row else default


def get_settings():
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT key, value FROM settings")
    settings = {key: value for key, value in cursor.fetchall()}
    connection.close()
    return settings


def set_setting(key, value):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        INSERT INTO settings (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
    """, (key, str(value)))
    connection.commit()
    connection.close()


def log_activity(user, action, details=""):
    """Record an important staff action for the Activity Log.

    Staff details are copied so the log stays readable if the account is
    renamed or deleted later.
    """
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            INSERT INTO activity_log
            (user_id, username, full_name, role, action, details, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            user["user_id"],
            user["username"],
            user["full_name"],
            user["role"],
            action,
            details,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ))
        connection.commit()
    finally:
        connection.close()


def get_activity_log(limit=200):
    """Most recent staff actions first."""
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("""
        SELECT log_id, user_id, username, full_name, role, action, details,
               created_at
        FROM activity_log
        ORDER BY log_id DESC
        LIMIT ?
    """, (int(limit),))
    entries = cursor.fetchall()
    connection.close()
    return entries


def add_books(title, author, category, total_copies, image_path=None):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT book_id, total_copies, available_copies
        FROM books
        WHERE title = ?
    """, (title,))
    book = cursor.fetchone()
    if book:
        book_id, old_total, old_available = book
        issued = old_total - old_available
        if total_copies < issued:
            connection.close()
            return False

        cursor.execute("""
        UPDATE books
        SET author = ?,
        category = ?,
        total_copies = ?,
        available_copies = available_copies + (? - total_copies),
        image_path = COALESCE(?, image_path)
        WHERE book_id = ?
        """, (author, category, total_copies, total_copies, image_path, book_id))
    else:
        cursor.execute("""
            INSERT INTO books
            (title, author, category, total_copies, available_copies, image_path)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (title, author, category, total_copies, total_copies, image_path))

    connection.commit()
    connection.close()
    return True


def get_book():
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM books")
    books = cursor.fetchall()
    connection.close()
    return books


def get_book_by_id(book_id):
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM books WHERE book_id = ?", (book_id,))
    book = cursor.fetchone()
    connection.close()
    return book


def search_books(search_term):
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("""
        SELECT * FROM books WHERE title LIKE ? OR author LIKE ? OR category LIKE ?
        """, (f"%{search_term}%", f"%{search_term}%", f"%{search_term}%"))

    books = cursor.fetchall()
    connection.close()
    return books


def update_book(book_id, title, author, category, total_copies, image_path=None):
    """Update a book's details. A blank image_path keeps the current cover.

    Returns False when the book does not exist or total_copies is below the
    number of copies currently issued.
    """
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        UPDATE books
        SET title = ?,
            author = ?,
            category = ?,
            available_copies = available_copies + (? - total_copies),
            total_copies = ?,
            image_path = COALESCE(?, image_path)
        WHERE book_id = ?
        AND ? >= (total_copies - available_copies)
    """, (title, author, category, total_copies, total_copies,
          image_path, book_id, total_copies))

    updated = cursor.rowcount > 0
    connection.commit()
    connection.close()
    return updated


def update_book_image(book_id, image_path):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
    UPDATE books
    SET image_path = ?
    WHERE book_id = ?
    """, (image_path, book_id))

    connection.commit()
    connection.close()


def delete_book(book_id):
    """Delete a book and its history. Refused while copies are issued."""
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT COUNT(*) FROM transactions
        WHERE book_id = ? AND return_date IS NULL
    """, (book_id,))
    if cursor.fetchone()[0] > 0:
        connection.close()
        return False

    cursor.execute("DELETE FROM transactions WHERE book_id = ?", (book_id,))
    cursor.execute("DELETE FROM books WHERE book_id = ?", (book_id,))
    connection.commit()
    connection.close()
    return True


def add_member(name, age, mobile_number, gender, status="Active"):
    connection = get_connection()
    cursor = connection.cursor()
    # Status is passed explicitly so databases created with the old
    # "Inactive" column default still produce usable members.
    cursor.execute("""
    INSERT INTO members (name, age, mobile_number, gender, status)
    VALUES (?,?,?,?,?)
    """, (name, age, mobile_number, gender, status))
    connection.commit()
    connection.close()


def get_members():
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        SELECT 
        members.member_id,
        members.name,
        members.age,
        members.mobile_number,
        members.gender,
        GROUP_CONCAT(books.title, ', ') AS borrowed_books,
        members.status,
        COUNT(transactions.transaction_id) AS active_loans
    FROM members members
    LEFT JOIN transactions
        ON members.member_id = transactions.member_id
        AND transactions.return_date IS NULL
    LEFT JOIN books
        on transactions.book_id = books.book_id
    GROUP BY members.member_id
    """)
    members = cursor.fetchall()
    connection.close()
    return members


def get_member_by_id(member_id):
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM members WHERE member_id = ?", (member_id,))
    member = cursor.fetchone()
    connection.close()
    return member


def get_member_borrowed_books(member_id):
    """Titles the member currently has issued."""
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        SELECT books.title
        FROM transactions
        JOIN books ON transactions.book_id = books.book_id
        WHERE transactions.member_id = ?
        AND transactions.return_date IS NULL
        ORDER BY books.title
    """, (member_id,))
    titles = [row[0] for row in cursor.fetchall()]
    connection.close()
    return titles


def get_member_transactions(member_id):
    """Full borrowing history for one member , newest first."""
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("""
        SELECT
            books.title AS book_name,
            transactions.issue_date,
            transactions.due_date,
            transactions.return_date
        FROM transactions
        JOIN books ON transactions.book_id = books.book_id
        WHERE transactions.member_id = ?
        ORDER BY transactions.issue_date DESC
        """, (member_id,))
    transactions = cursor.fetchall()
    connection.close()
    return transactions


def get_member_visits(member_id):
    """All recorded visits for one member, newest first."""
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        SELECT usage_id, visit_date
        FROM usage_records
        WHERE member_id = ?
        ORDER BY visit_date DESC, usage_id DESC
    """, (member_id,))
    visits = cursor.fetchall()
    connection.close()
    return visits


def update_member(member_id, name, age, mobile_number, gender):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        UPDATE members
        SET name = ?,
            age = ?,
            mobile_number = ?,
            gender = ?
        WHERE member_id = ?
    """, (name, age, mobile_number, gender, member_id))
    updated = cursor.rowcount > 0
    connection.commit()
    connection.close()
    return updated


def delete_member(member_id):
    """Delete a member and their history. Refused while books are issued."""
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT COUNT(*) FROM transactions
        WHERE member_id = ? AND return_date IS NULL
    """, (member_id,))
    if cursor.fetchone()[0] > 0:
        connection.close()
        return False

    cursor.execute("DELETE FROM usage_records WHERE member_id = ?", (member_id,))
    cursor.execute("DELETE FROM transactions WHERE member_id = ?", (member_id,))
    cursor.execute("DELETE FROM members WHERE member_id = ?", (member_id,))
    connection.commit()
    connection.close()
    return True


def record_visit(member_id, visit_date):
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("""
            INSERT INTO usage_records (member_id, visit_date)
            VALUES(?,?)
            """, (member_id, visit_date))
    except sqlite3.IntegrityError:
        connection.close()
        return False

    connection.commit()
    connection.close()
    return True


def get_visits():
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM usage_records")
    visits = cursor.fetchall()
    connection.close()
    return visits


def issue_book(book_id, member_id, issue_date, loan_days=None):
    connection = get_connection()
    cursor = connection.cursor()

    if loan_days is None:
        try:
            loan_days = int(get_setting("loan_period_days", "14"))
        except (TypeError, ValueError):
            loan_days = 14
    loan_days = max(1, min(90, int(loan_days)))

    try:
        parsed_issue = datetime.strptime(issue_date, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        connection.close()
        return False
    issue_date = parsed_issue.isoformat()
    due_date = (parsed_issue + timedelta(days=loan_days)).isoformat()

    cursor.execute(
        "SELECT available_copies FROM books WHERE book_id = ?",
        (book_id,)
    )
    book = cursor.fetchone()
    if book is None or book[0] <= 0:
        connection.close()
        return False

    cursor.execute(
        "SELECT status FROM members WHERE member_id = ?",
        (member_id,)
    )
    member = cursor.fetchone()
    if member is None or member[0] != "Active":
        connection.close()
        return False

    cursor.execute("""
        INSERT INTO transactions
        (book_id, member_id, issue_date, due_date)
        VALUES (?, ?, ?, ?)
    """, (book_id, member_id, issue_date, due_date))

    cursor.execute("""
        UPDATE books
        SET available_copies = available_copies - 1
        WHERE book_id = ?
    """, (book_id,))

    connection.commit()
    connection.close()
    return True


def get_overdue_books():
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()

    cursor.execute("""
        SELECT
            books.title AS book_name,
            members.name AS member_name,
            transactions.issue_date,
            transactions.due_date,
            CAST(julianday('now') - julianday(transactions.due_date) AS INTEGER)
                AS days_overdue
        FROM transactions
        JOIN books ON transactions.book_id = books.book_id
        JOIN members ON transactions.member_id = members.member_id
        WHERE transactions.return_date IS NULL
        AND transactions.due_date < ?
        ORDER BY transactions.due_date
    """, (datetime.now().strftime("%Y-%m-%d"),))

    overdue_books = cursor.fetchall()
    connection.close()
    return overdue_books


def get_issued_books():
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()

    cursor.execute("""
        SELECT
            transactions.transaction_id,
            books.title AS book_name,
            members.name AS member_name,
            transactions.issue_date
        FROM "transactions" AS transactions
        JOIN books ON transactions.book_id = books.book_id
        JOIN members ON transactions.member_id = members.member_id
        WHERE transactions.return_date IS NULL
    """)

    issued_books = cursor.fetchall()
    connection.close()
    return issued_books


def get_transactions():
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()

    cursor.execute("""
        SELECT
            books.title AS book_name,
            members.name AS member_name,
            transactions.return_date,
            transactions.transaction_id
        FROM "transactions" AS transactions
        JOIN books ON transactions.book_id = books.book_id
        JOIN members ON transactions.member_id = members.member_id
        ORDER BY transactions.transaction_id DESC
    """)

    transactions = cursor.fetchall()
    connection.close()
    return transactions


def get_transaction_by_id(transaction_id):
    """Book and member details for one loan transaction, or None."""
    connection = get_connection(row_factory=True)
    cursor = connection.cursor()
    cursor.execute("""
        SELECT
            books.title AS book_name,
            members.name AS member_name,
            transactions.issue_date,
            transactions.return_date
        FROM "transactions" AS transactions
        JOIN books ON transactions.book_id = books.book_id
        JOIN members ON transactions.member_id = members.member_id
        WHERE transactions.transaction_id = ?
    """, (transaction_id,))
    transaction = cursor.fetchone()
    connection.close()
    return transaction


def add_transaction_history(book_id, member_id, issue_date, return_date):
    """Insert an already-returned loan (used to seed past usage data).

    Skips silently if the same loan is already recorded, and does not touch
    availability because the book was returned.
    """
    try:
        parsed_issue = datetime.strptime(issue_date, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return False
    issue_date = parsed_issue.isoformat()
    due_date = (parsed_issue + timedelta(days=14)).isoformat()

    if return_date:
        try:
            return_date = datetime.strptime(
                return_date, "%Y-%m-%d"
            ).date().isoformat()
        except (TypeError, ValueError):
            return False
        if return_date < issue_date:
            return False

    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("""
        SELECT transaction_id FROM transactions
        WHERE book_id = ? AND member_id = ? AND issue_date = ?
    """, (book_id, member_id, issue_date))
    if cursor.fetchone():
        connection.close()
        return False

    cursor.execute("""
        INSERT INTO transactions
        (book_id, member_id, issue_date, due_date, return_date)
        VALUES (?, ?, ?, ?, ?)
    """, (book_id, member_id, issue_date, due_date, return_date))
    connection.commit()
    connection.close()
    return True


def return_book(transaction_id, return_date):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT book_id, issue_date FROM transactions
        WHERE transaction_id = ? AND return_date IS NULL
     """, (transaction_id,))
    transaction = cursor.fetchone()

    if transaction is None:
        connection.close()
        return False

    book_id, issue_date = transaction
    # The table checks return_date >= issue_date; validate the format and
    # date first so bad input shows a message instead of an IntegrityError.
    try:
        parsed_return = datetime.strptime(return_date, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        connection.close()
        return False
    if parsed_return.isoformat() < issue_date:
        connection.close()
        return False

    cursor.execute("""
        UPDATE transactions
        SET return_date = ?
        WHERE transaction_id = ?
        """, (parsed_return.isoformat(), transaction_id))

    cursor.execute("""
        UPDATE books
        SET available_copies = available_copies + 1
        WHERE book_id = ?
        """, (book_id,))
    connection.commit()
    connection.close()
    return True


def toggle_member_status(member_id):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE members
        SET status = CASE
            WHEN status = 'Active' THEN 'Inactive'
            ELSE 'Active'
        END
        WHERE member_id = ?
    """, (member_id,))

    connection.commit()
    connection.close()


if __name__ == "__main__":
    create_database()