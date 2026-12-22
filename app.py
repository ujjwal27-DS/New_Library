import io
import os
import re
import secrets
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from flask import (
    Flask, abort, flash, g, redirect, render_template, request, session,
    url_for
)
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

from analysis import get_dashboard_data
from data import seed_database_if_empty
from database import (
    ROLES, add_books, add_member, count_active_admins, create_database,
    create_user, delete_book, delete_member, delete_user, get_book,
    get_book_by_id, get_issued_books, get_member_by_id, get_members,
    get_member_borrowed_books, get_member_transactions, get_member_visits,
    get_activity_log, get_overdue_books, get_setting, get_settings,
    get_transaction_by_id, get_transactions, get_user_by_id, get_users,
    issue_book, log_activity, record_visit, return_book, search_books,
    set_setting, set_user_active, toggle_member_status, update_book,
    update_book_image,
    update_member, update_user, update_user_password, verify_user,
)

# Load optional local settings from .env (real environment variables win).
load_dotenv()

app = Flask(__name__)
# Set SECRET_KEY in the environment for sessions that survive restarts;
# otherwise a fresh random key is generated for this process.
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)


def _env_flag(name):
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _max_upload_bytes():
    raw = os.environ.get("MAX_UPLOAD_MB", "").strip()
    try:
        megabytes = float(raw) if raw else 5.0
    except ValueError:
        megabytes = 5.0
    megabytes = max(0.1, min(100.0, megabytes))
    return int(megabytes * 1024 * 1024)


app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=_env_flag("SESSION_COOKIE_SECURE"),
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=_max_upload_bytes(),
)

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
MAX_IMAGE_PIXELS = 25_000_000
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
MIN_PASSWORD_LENGTH = 8

# Make sure the tables (and default staff accounts) exist on a fresh checkout.
create_database()


def _auto_seed_enabled():
    raw = os.environ.get("AUTO_SEED_SAMPLE_DATA", "").strip().lower()
    return raw not in {"0", "false", "no", "off"}


# Give a fresh empty deployment sample data without needing a separate
# seed command in the host's start command. Existing data is left untouched.
if _auto_seed_enabled():
    seed_database_if_empty()


# ---------------------------------------------------------------- helpers


def current_user():
    """Return the logged-in staff row, or None. Cached for the request."""
    if "current_user" not in g:
        user_id = session.get("user_id")
        user = get_user_by_id(user_id) if user_id else None
        if user is not None and not user["active"]:
            user = None
        if user is None and user_id:
            session.clear()
        g.current_user = user
    return g.current_user


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            flash("Please log in to continue.", "error")
            target = request.path
            if request.query_string:
                target += "?" + request.query_string.decode()
            return redirect(url_for("login", next=target))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        if user["role"] != "Administrator":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def safe_next(target):
    """Only allow local paths as post-login redirect targets."""
    if (
        target
        and target.startswith("/")
        and not target.startswith("//")
        and "\\" not in target
        and not any(ord(char) < 32 for char in target)
    ):
        return target
    return None


def csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def protect_from_csrf():
    if request.method == "POST":
        expected = session.get("_csrf_token")
        supplied = request.form.get("_csrf_token", "")
        try:
            valid = bool(expected) and bool(supplied) and secrets.compare_digest(
                str(expected).encode("utf-8"), str(supplied).encode("utf-8")
            )
        except (TypeError, ValueError):
            valid = False
        if not valid:
            abort(400)


@app.context_processor
def inject_globals():
    user = current_user()
    return {
        "current_user": user,
        "is_admin": bool(user and user["role"] == "Administrator"),
        "library_name": get_setting("library_name", "City Library"),
    }


@app.after_request
def set_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    # The main page embeds same-origin pages in an iframe, so block only
    # framing by other origins.
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


def get_loan_period():
    try:
        return max(1, min(90, int(get_setting("loan_period_days", "14"))))
    except (TypeError, ValueError):
        return 14


def save_book_image(image):
    """Validate and save an uploaded cover. Returns (path, error_message)."""
    extension = Path(secure_filename(image.filename or "")).suffix.lower()
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        return None, "Only JPG, JPEG, PNG and WEBP images are allowed."

    stream = image.stream
    stream.seek(0)
    data = stream.read()
    stream.seek(0)
    if not data:
        return None, "The selected image file is empty."
    limit = app.config.get("MAX_CONTENT_LENGTH")
    if limit and len(data) > limit:
        return None, "The selected image is too large."

    try:
        with Image.open(io.BytesIO(data)) as picture:
            image_format = picture.format
            picture.verify()
        with Image.open(io.BytesIO(data)) as picture:
            width, height = picture.size
            if width * height > MAX_IMAGE_PIXELS:
                return None, "The image dimensions are too large."
            picture.load()
    except (UnidentifiedImageError, OSError, ValueError,
            Image.DecompressionBombError):
        return None, "The selected file is not a valid image."

    if IMAGE_FORMATS.get(extension) != image_format:
        return None, "The image content does not match its file extension."

    stored_name = uuid4().hex + extension
    upload_folder = Path(app.static_folder) / "book_images"
    upload_folder.mkdir(parents=True, exist_ok=True)
    (upload_folder / stored_name).write_bytes(data)
    return "book_images/" + stored_name, None


# ---------------------------------------------------------------- auth


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user() is not None:
        return redirect(url_for("home"))

    next_url = request.form.get("next") or request.args.get("next") or ""

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = verify_user(username, password)
        if user is None:
            flash(
                "Invalid username or password, or this account is inactive.",
                "error"
            )
        else:
            session.clear()
            session.permanent = True
            session["user_id"] = user["user_id"]
            session["role"] = user["role"]
            log_activity(user, "Logged in", f"Signed in as {user['role']}")
            flash(f"Welcome, {user['full_name']}!", "success")
            return redirect(safe_next(next_url) or url_for("home"))

    return render_template("login.html", next_url=next_url)


@app.route("/logout", methods=["POST"])
def logout():
    user = current_user()
    if user is not None:
        log_activity(user, "Logged out", "")
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


# ---------------------------------------------------------------- pages


@app.route("/")
@login_required
def home():
    return render_template("index.html")


@app.route("/dashboard")
@login_required
def dashboard():
    data = get_dashboard_data(charts=("overview",))
    overdue_books = get_overdue_books()
    return render_template(
        "dashboard.html",
        total_books=data["total_books"],
        total_copies=data["total_copies"],
        total_members=data["total_members"],
        total_visits=data["total_visits"],
        currently_issued=data["currently_issued"],
        overdue_books=overdue_books
    )


@app.route("/books")
@login_required
def books():
    search_term = request.args.get("search", "").strip()
    if search_term:
        books = search_books(search_term)
    else:
        books = get_book()
    return render_template("books.html", books=books, search_term=search_term)


@app.route("/members")
@login_required
def members():
    search_term = request.args.get("search", "").strip()
    all_members = get_members()
    if search_term:
        needle = search_term.lower()
        members = [
            member for member in all_members
            if needle in str(member[1]).lower()
            or needle in str(member[3]).lower()
            or needle in str(member[0]).lower()
        ]
    else:
        members = all_members
    return render_template(
        "members.html",
        members=members,
        all_members=all_members,
        active_members=[m for m in all_members if m[6] == "Active"],
        search_term=search_term,
        today=date.today().isoformat()
    )


@app.route("/member_details/<int:member_id>")
@login_required
def member_details(member_id):
    member = next(
        (m for m in get_members() if m[0] == member_id), None
    )
    if member is None:
        flash("Member not found.", "error")
        return redirect("/members")
    return render_template(
        "member_details.html",
        member=member,
        borrowed_books=get_member_borrowed_books(member_id),
        transactions=get_member_transactions(member_id),
        visits=get_member_visits(member_id),
        today=date.today().isoformat()
    )


@app.route("/records")
@login_required
def records():
    return render_template(
        "records.html",
        issued_books=get_issued_books(),
        transactions=get_transactions(),
        books=get_book(),
        members=get_members(),
        loan_period_days=get_loan_period()
    )


@app.route("/analysis")
@admin_required
def analysis():
    data = get_dashboard_data(charts=("categories", "reads", "visits"))
    return render_template("analysis.html", **data)


@app.route("/activity_log")
@admin_required
def activity_log():
    return render_template("activity_log.html", entries=get_activity_log())


# ---------------------------------------------------------------- transactions


@app.route("/issue_book", methods=["POST"])
@login_required
def issue():
    try:
        book_id = int(request.form["book_id"])
        member_id = int(request.form["member_id"])
    except (KeyError, TypeError, ValueError):
        flash("Please select a book and a member.", "error")
        return redirect("/records")

    issue_date = request.form.get("issue_date", "").strip()
    if issue_book(book_id, member_id, issue_date):
        book = get_book_by_id(book_id)
        member = get_member_by_id(member_id)
        details = (
            f"'{book['title']}' to {member['name']}"
            if book is not None and member is not None
            else f"Book ID {book_id} to member ID {member_id}"
        )
        log_activity(current_user(), "Issued book", details)
        flash("Book issued successfully!", "success")
    else:
        flash("Book unavailable or invalid date.", "error")
    return redirect("/records")


@app.route("/return_book", methods=["POST"])
@login_required
def return_book_route():
    try:
        transaction_id = int(request.form["transaction_id"])
    except (KeyError, TypeError, ValueError):
        flash("Invalid transaction.", "error")
        return redirect("/records")
    return_date = request.form.get("return_date", "").strip()
    if return_book(transaction_id, return_date):
        transaction = get_transaction_by_id(transaction_id)
        details = (
            f"'{transaction['book_name']}' from {transaction['member_name']}"
            if transaction is not None
            else f"Transaction #{transaction_id}"
        )
        log_activity(current_user(), "Returned book", details)
        flash("Book returned successfully!", "success")
    else:
        flash(
            "Book already returned, not found, or the return date is invalid "
            "or before the issue date.",
            "error"
        )
    return redirect("/records")


@app.route("/record_visit", methods=["POST"])
@login_required
def record_visit_route():
    try:
        member_id = int(request.form["member_id"])
    except (KeyError, TypeError, ValueError):
        flash("Please select a member.", "error")
        return redirect("/members")

    member = get_member_by_id(member_id)
    if member is None:
        flash("Please select a valid member.", "error")
        return redirect("/members")
    if member["status"] != "Active":
        flash("Visits can only be recorded for active members.", "error")
        return redirect("/members")

    visit_date = request.form.get("visit_date", "").strip()
    try:
        parsed_date = datetime.strptime(visit_date, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        flash("Please enter a valid visit date.", "error")
        return redirect("/members")
    if parsed_date > date.today():
        flash("Visit date cannot be in the future.", "error")
        return redirect("/members")

    if record_visit(member_id, visit_date):
        log_activity(
            current_user(), "Recorded visit",
            f"{member['name']} on {visit_date}"
        )
        flash("Visit recorded successfully!", "success")
    else:
        flash("Could not record the visit.", "error")
    return redirect("/members")


# ---------------------------------------------------------------- admin: books


@app.route("/add_book", methods=["GET", "POST"])
@admin_required
def add_book():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        category = request.form.get("category", "").strip()
        if not title or not author or not category:
            flash("Title, author and category are required.", "error")
            return redirect("/add_book")

        try:
            total_copies = int(request.form.get("total_copies", ""))
        except (TypeError, ValueError):
            flash("Total copies must be a whole number.", "error")
            return redirect("/add_book")

        if total_copies < 1:
            flash("Total copies must be at least 1.", "error")
            return redirect("/add_book")

        if any(
            existing["title"].strip().lower() == title.lower()
            for existing in get_book()
        ):
            flash("A book with that title already exists.", "error")
            return redirect("/add_book")

        image_path = None
        image = request.files.get("image")
        if image and image.filename:
            image_path, error = save_book_image(image)
            if error:
                flash(error, "error")
                return redirect("/add_book")

        if not add_books(title, author, category, total_copies, image_path):
            flash(
                "Cannot reduce copies below the number currently issued.",
                "error"
            )
            return redirect("/add_book")

        log_activity(
            current_user(), "Added book",
            f"'{title}' by {author} ({total_copies} "
            f"cop{'y' if total_copies == 1 else 'ies'})"
        )
        flash("Book added successfully!", "success")
        return redirect("/books")
    return render_template("add_book.html")


@app.route("/edit_book/<int:book_id>", methods=["GET", "POST"])
@admin_required
def edit_book(book_id):
    book = get_book_by_id(book_id)
    if book is None:
        flash("Book not found.", "error")
        return redirect("/books")

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        category = request.form.get("category", "").strip()

        if not title or not author or not category:
            flash("Title, author and category are required.", "error")
            return redirect(url_for("edit_book", book_id=book_id))

        try:
            total_copies = int(request.form.get("total_copies", ""))
        except (TypeError, ValueError):
            flash("Total copies must be a whole number.", "error")
            return redirect(url_for("edit_book", book_id=book_id))

        if total_copies < 1:
            flash("Total copies must be at least 1.", "error")
            return redirect(url_for("edit_book", book_id=book_id))

        issued = book["total_copies"] - book["available_copies"]
        if total_copies < issued:
            flash(
                f"Total copies cannot be less than the {issued} currently "
                f"issued cop{'y' if issued == 1 else 'ies'}.",
                "error"
            )
            return redirect(url_for("edit_book", book_id=book_id))

        if any(
            other["book_id"] != book_id
            and other["title"].strip().lower() == title.lower()
            for other in get_book()
        ):
            flash("Another book already has that title.", "error")
            return redirect(url_for("edit_book", book_id=book_id))

        image_path = None
        image = request.files.get("image")
        if image and image.filename:
            image_path, error = save_book_image(image)
            if error:
                flash(error, "error")
                return redirect(url_for("edit_book", book_id=book_id))

        if update_book(
            book_id, title, author, category, total_copies, image_path
        ):
            log_activity(
                current_user(), "Edited book",
                f"'{title}' by {author} (ID {book_id})"
            )
            flash("Book updated successfully!", "success")
            return redirect("/books")

        flash(
            "Could not update this book. Total copies cannot be less than "
            "the number currently issued.",
            "error"
        )
        return redirect(url_for("edit_book", book_id=book_id))

    return render_template("edit_book.html", book=book)


@app.route("/upload_book_image/<int:book_id>", methods=["POST"])
@admin_required
def upload_book_image(book_id):
    book = get_book_by_id(book_id)
    if book is None:
        flash("Book not found.", "error")
        return redirect("/books")

    image = request.files.get("image")
    if not image or not image.filename:
        flash("Please select an image.", "error")
        return redirect("/books")

    image_path, error = save_book_image(image)
    if error:
        flash(error, "error")
        return redirect("/books")

    update_book_image(book_id, image_path)
    log_activity(
        current_user(), "Updated book cover",
        f"'{book['title']}' (ID {book_id})"
    )
    flash("Book image uploaded successfully!", "success")
    return redirect("/books")


@app.route("/delete_book/<int:book_id>", methods=["POST"])
@admin_required
def delete_book_route(book_id):
    book = get_book_by_id(book_id)
    if book is None:
        flash("Book not found.", "error")
        return redirect("/books")
    if delete_book(book_id):
        log_activity(current_user(), "Deleted book", f"'{book['title']}' (ID {book_id})")
        flash("Book deleted successfully!", "success")
    else:
        flash("Cannot delete this book while copies are still issued.", "error")
    return redirect("/books")


# ---------------------------------------------------------------- admin: members


@app.route("/add_member", methods=["GET", "POST"])
@login_required
def add_member_route():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        try:
            age = int(request.form.get("age", ""))
        except (TypeError, ValueError):
            flash("Age must be a whole number.", "error")
            return redirect("/add_member")
        mobile_number = request.form.get("mobile_number", "").strip()
        gender = request.form.get("gender", "")

        if not name:
            flash("Member name is required.", "error")
            return redirect("/add_member")
        if age < 1:
            flash("Age must be at least 1.", "error")
            return redirect("/add_member")
        if gender not in ("Male", "Female", "Other"):
            flash("Please select a valid gender.", "error")
            return redirect("/add_member")

        add_member(name, age, mobile_number or None, gender)
        log_activity(
            current_user(), "Registered member",
            f"{name} (age {age}, {gender})"
        )
        flash("Member added successfully!", "success")
        return redirect("/members")
    return render_template("add_member.html")


@app.route("/edit_member/<int:member_id>", methods=["GET", "POST"])
@admin_required
def edit_member(member_id):
    member = get_member_by_id(member_id)
    if member is None:
        flash("Member not found.", "error")
        return redirect("/members")

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        try:
            age = int(request.form.get("age", ""))
        except (TypeError, ValueError):
            flash("Age must be a whole number.", "error")
            return redirect(url_for("edit_member", member_id=member_id))

        mobile_number = request.form.get("mobile_number", "").strip() or None
        gender = request.form.get("gender", "")

        if not name:
            flash("Member name is required.", "error")
        elif age < 1:
            flash("Age must be at least 1.", "error")
        elif gender not in ("Male", "Female", "Other"):
            flash("Please select a valid gender.", "error")
        elif update_member(member_id, name, age, mobile_number, gender):
            log_activity(
                current_user(), "Edited member",
                f"{name} (ID {member_id})"
            )
            flash("Member updated successfully!", "success")
            return redirect(url_for("member_details", member_id=member_id))
        else:
            flash("Could not update this member.", "error")

        return redirect(url_for("edit_member", member_id=member_id))

    return render_template("edit_member.html", member=member)


@app.route("/toggle_member_status/<int:member_id>", methods=["POST"])
@admin_required
def change_member_status(member_id):
    member = get_member_by_id(member_id)
    if member is None:
        flash("Member not found.", "error")
        return redirect("/members")
    toggle_member_status(member_id)
    new_status = "Inactive" if member["status"] == "Active" else "Active"
    log_activity(
        current_user(), "Changed member status",
        f"{member['name']}: {member['status']} -> {new_status}"
    )
    flash("Member status updated successfully!", "success")
    return redirect("/members")


@app.route("/delete_member/<int:member_id>", methods=["POST"])
@admin_required
def delete_member_route(member_id):
    member = get_member_by_id(member_id)
    if member is None:
        flash("Member not found.", "error")
        return redirect("/members")
    if delete_member(member_id):
        log_activity(current_user(), "Deleted member", f"{member['name']} (ID {member_id})")
        flash("Member deleted successfully!", "success")
    else:
        flash("Cannot delete this member while they still have books issued.",
              "error")
    return redirect("/members")


# ---------------------------------------------------------------- admin: settings


@app.route("/settings", methods=["GET", "POST"])
@admin_required
def settings():
    if request.method == "POST":
        library_name = request.form.get("library_name", "").strip()
        loan_period = request.form.get("loan_period_days", "").strip()

        if not library_name or len(library_name) > 80:
            flash("Library name must be between 1 and 80 characters.", "error")
        else:
            try:
                days = int(loan_period)
                if days < 1 or days > 90:
                    raise ValueError
            except (TypeError, ValueError):
                flash(
                    "Loan period must be a whole number between 1 and 90 days.",
                    "error"
                )
            else:
                set_setting("library_name", library_name)
                set_setting("loan_period_days", days)
                log_activity(
                    current_user(), "Updated settings",
                    f"Library name: {library_name}; loan period: {days} days"
                )
                flash("Settings saved.", "success")
                return redirect(url_for("settings"))

    return render_template(
        "settings.html",
        users=get_users(),
        settings=get_settings(),
        roles=ROLES,
    )


@app.route("/settings/users/add", methods=["POST"])
@admin_required
def add_staff():
    username = request.form.get("username", "").strip()
    full_name = request.form.get("full_name", "").strip()
    role = request.form.get("role", "")
    password = request.form.get("password", "")

    if not USERNAME_PATTERN.match(username):
        flash(
            "Username must be 3-30 characters using letters, numbers, dots, "
            "underscores or hyphens.",
            "error"
        )
    elif not full_name:
        flash("Full name is required.", "error")
    elif role not in ROLES:
        flash("Please choose a valid role.", "error")
    elif len(password) < MIN_PASSWORD_LENGTH:
        flash(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters.",
            "error"
        )
    elif create_user(username, password, full_name, role):
        log_activity(
            current_user(), "Created staff account",
            f"@{username} ({full_name}, {role})"
        )
        flash(f"Account '{username}' created.", "success")
    else:
        flash("That username is already taken.", "error")

    return redirect(url_for("settings"))


@app.route("/settings/users/<int:user_id>/update", methods=["POST"])
@admin_required
def update_staff(user_id):
    target = get_user_by_id(user_id)
    if target is None:
        flash("Staff account not found.", "error")
        return redirect(url_for("settings"))

    full_name = request.form.get("full_name", "").strip()
    role = request.form.get("role", "")

    if not full_name or role not in ROLES:
        flash("Please provide a full name and a valid role.", "error")
    elif user_id == session.get("user_id") and role != target["role"]:
        flash("You cannot change your own role.", "error")
    elif (
        target["role"] == "Administrator"
        and role != "Administrator"
        and target["active"]
        and count_active_admins(exclude_user_id=user_id) == 0
    ):
        flash("You cannot remove the last active administrator.", "error")
    elif update_user(user_id, full_name, role):
        log_activity(
            current_user(), "Updated staff account",
            f"@{target['username']}: {target['full_name']} "
            f"({target['role']}) -> {full_name} ({role})"
        )
        flash("Staff account updated.", "success")
    else:
        flash("Could not update this account.", "error")

    return redirect(url_for("settings"))


@app.route("/settings/users/<int:user_id>/password", methods=["POST"])
@admin_required
def reset_staff_password(user_id):
    target = get_user_by_id(user_id)
    if target is None:
        flash("Staff account not found.", "error")
        return redirect(url_for("settings"))

    password = request.form.get("password", "")
    if len(password) < MIN_PASSWORD_LENGTH:
        flash(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters.",
            "error"
        )
    elif update_user_password(user_id, password):
        log_activity(
            current_user(), "Reset staff password",
            f"@{target['username']}"
        )
        flash(f"Password reset for '{target['username']}'.", "success")
    else:
        flash("Could not reset that password.", "error")

    return redirect(url_for("settings"))


@app.route("/settings/users/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_staff(user_id):
    target = get_user_by_id(user_id)
    if target is None:
        flash("Staff account not found.", "error")
        return redirect(url_for("settings"))

    if user_id == session.get("user_id"):
        flash("You cannot deactivate your own account.", "error")
    elif (
        target["active"]
        and target["role"] == "Administrator"
        and count_active_admins(exclude_user_id=user_id) == 0
    ):
        flash("You cannot deactivate the last active administrator.", "error")
    else:
        set_user_active(user_id, not target["active"])
        state = "deactivated" if target["active"] else "activated"
        log_activity(
            current_user(),
            "Deactivated staff account" if target["active"]
            else "Activated staff account",
            f"@{target['username']}"
        )
        flash(f"Account '{target['username']}' {state}.", "success")

    return redirect(url_for("settings"))


@app.route("/settings/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def remove_staff(user_id):
    target = get_user_by_id(user_id)
    if target is None:
        flash("Staff account not found.", "error")
        return redirect(url_for("settings"))

    if user_id == session.get("user_id"):
        flash("You cannot delete your own account.", "error")
    elif (
        target["role"] == "Administrator"
        and target["active"]
        and count_active_admins(exclude_user_id=user_id) == 0
    ):
        flash("You cannot delete the last active administrator.", "error")
    elif delete_user(user_id):
        log_activity(
            current_user(), "Deleted staff account",
            f"@{target['username']} ({target['role']})"
        )
        flash(f"Account '{target['username']}' deleted.", "success")
    else:
        flash("Could not delete that account.", "error")

    return redirect(url_for("settings"))


# ---------------------------------------------------------------- errors


@app.errorhandler(400)
def bad_request(error):
    return render_template(
        "error.html",
        code=400,
        title="Bad Request",
        message="Your session expired or the form was invalid. Please try again."
    ), 400


@app.errorhandler(403)
def forbidden(error):
    return render_template(
        "error.html",
        code=403,
        title="Access Denied",
        message="You do not have permission to access this page."
    ), 403


@app.errorhandler(413)
def upload_too_large(error):
    limit_mb = app.config.get("MAX_CONTENT_LENGTH", 0) / (1024 * 1024)
    return render_template(
        "error.html",
        code=413,
        title="File Too Large",
        message=(
            f"The uploaded file is too large. The maximum upload size is "
            f"{limit_mb:g} MB."
        )
    ), 413


@app.errorhandler(404)
def page_not_found(error):
    return render_template(
        "error.html",
        code=404,
        title="Page Not Found",
        message="The page you are looking for does not exist."
    ), 404


@app.errorhandler(500)
def server_error(error):
    return render_template(
        "error.html",
        code=500,
        title="Something Went Wrong",
        message="An unexpected error occurred. Please try again."
    ), 500


if __name__ == "__main__":
    app.run(debug=False)
