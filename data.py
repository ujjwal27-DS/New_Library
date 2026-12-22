from database import (
    create_database, get_connection, add_books, add_member, get_book,
    get_members, get_visits, get_issued_books, record_visit, issue_book,
    add_transaction_history
)

# Books to be displayed
BOOKS = [
    # fantasy novels
    ("Reverend Insanity", "Gu Zhen Ren", "Fantasy", 1),
    ("Shadow Slave", "Guilty3", "Fantasy", 2),
    ("Omniscient Reader's Viewpoint", "SingNSong", "Fantasy", 3),
    ("Lord Of The Mysteries", "Cuttlefish", "Fantasy", 4),
    ("Reader's Mage", "A Random Turtle", "Fantasy", 5),
    ("The Greatest Estate Developer", "BK_Moon", "Fantasy", 6),
    ("Regressor instruction Manual", "Wooden Spoon", "Fantasy", 7),
    ("The World After The Fall", "SingNSong", "Fantasy", 7),
    ("Three Ways To Survive In A Ruined World", "Han Sooyoung", "Fantasy", 11),
    ("The Beginning After The End", "TurtleMe", "Fantasy", 10),
    ("Demonic Emperor", "Night Owl", "Fantasy", 2),
    ("Re-Zero", "Tappie Nagatsuki", "Fantasy", 10),
    ("Myst Might Mayhem", "Han Jung-Wol-Ya", "Fantasy", 3),
    ("Harry Potter And The Philosopher's Stone", "J. K. Rowling", "Fantasy", 3),
    ("The Hobbit", "J. R. R. Tolkien", "Fantasy", 10),
    ("The Lord Of The Rings", "J. R. R. Tolkien", "Fantasy", 9),
    ("The Alchemist", "Paulo Coelho", "Fantasy", 3),
    # comic books
    ("Iron Man", "Stan Lee", "Comics", 9),
    ("The Incredible Hulk", "Stan Lee", "Comics", 8),
    ("The Avengers", "Stan Lee", "Comics", 9),
    ("Civil War", "Mark Millar", "Comics", 9),
    ("Secret Wars", "Jonathan Hickman", "Comics", 9),
    ("One World Under Doom", "Ryan North", "Comics", 10),
    ("The Adventures of Tintin: The Secret of the Unicorn", "Herge", "Comics", 2),
    # children's books
    ("The Blue Umbrella", "Ruskin Bond", "Children", 2),
    # manga
    ("One Piece", "Oda", "Manga", 20),
    ("Naruto", "Kishimoto", "Manga", 10),
    ("Bleach", "Kubo", "Manga", 12),
    ("Jujutsu Kaisen", "Gege", "Manga", 5),
    ("Attack On Titan", "Isayama", "Manga", 9),
    ("Demon Slayer", "Gotouge", "Manga", 4),
    ("Dragon Ball", "Akira", "Manga", 9),
    # competitive books
    ("Indian Polity", "M. Laxmikanth", "Civil Service", 4),
    ("Governance In India", "M. Laxmikanth", "Civil Service", 5),
    ("Everybody Loves A Good Drought", "Palagummi Sainath", "Civil Service", 5),
    ("Indian Economy", "Ramesh Singh", "Civil Service", 2),
    ("Indian Art And Culture", "Nitin", "Civil Service", 3),
    # literature books
    ("To Kill A Mockingbird", "Harper", "Literature", 9),
    ("Don Quixote", "Miguel", "Literature", 5),
    ("War And Peace", "Leo Tolstoy", "Literature", 3),
    ("A Suitable Boy", "Vikram Seth", "Literature", 3),
    ("Crime And Punishment", "Fyodor", "Literature", 2),
    ("Sherlock Holmes", "Arthur Conan Doyle", "Literature", 6),
    ("Pride and Prejudice", "Jane Austen", "Literature", 2),
    ("Animal Farm", "George Orwell", "Literature", 3),
    # grammar books
    ("The Elements Of Style", "William Strunk", "Grammar", 4),
    ("Grammatically yours", "Sudhir", "Grammar", 2),
    ("The Only Grammar book You will Ever Need", "Susan", "Grammar", 2),
    ("Dreyer's English", "Benjamin Dreyer", "Grammar", 3),
    ("Practical English Usage", "Michael Swan", "Grammar", 1)
]

# Members to be displayed
MEMBERS = [
    ("Charlotte", 24, None, "Female"),
    ("Victor", 30, None, "Male"),
    ("Alicia", 25, None, "Female"),
    ("Loki", 35, None, "Male"),
    ("Arthur", 29, None, "Male"),
    ("Aurora", 19, None, "Female"),
    ("Julius", 22, None, "Male"),
    ("Cassie", 26, None, "Female"),
    ("Lucas", 19, None, "Male"),
    ("Robert", 40, None, "Male")
]

# Visits to be displayed (Jan-Nov 2026 so the overview covers a full year)
VISITS = [
    # January
    ("Alicia", "2026-01-05"), ("Loki", "2026-01-09"), ("Cassie", "2026-01-14"),
    ("Arthur", "2026-01-21"), ("Aurora", "2026-01-27"),
    # February
    ("Victor", "2026-02-03"), ("Charlotte", "2026-02-11"),
    ("Lucas", "2026-02-18"), ("Julius", "2026-02-24"),
    # March
    ("Alicia", "2026-03-02"), ("Robert", "2026-03-08"), ("Cassie", "2026-03-15"),
    ("Loki", "2026-03-22"), ("Arthur", "2026-03-29"),
    # April
    ("Aurora", "2026-04-06"), ("Victor", "2026-04-13"),
    ("Charlotte", "2026-04-20"), ("Lucas", "2026-04-27"),
    # May
    ("Julius", "2026-05-04"), ("Alicia", "2026-05-12"),
    ("Robert", "2026-05-19"), ("Cassie", "2026-05-26"),
    # June
    ("Loki", "2026-06-03"), ("Arthur", "2026-06-10"),
    ("Aurora", "2026-06-17"), ("Victor", "2026-06-24"),
    # July
    ("Charlotte", "2026-07-07"), ("Lucas", "2026-07-14"),
    ("Julius", "2026-07-21"), ("Alicia", "2026-07-28"),
    # August
    ("Robert", "2026-08-05"), ("Cassie", "2026-08-12"),
    ("Loki", "2026-08-19"), ("Arthur", "2026-08-26"),
    # September
    ("Aurora", "2026-09-03"), ("Victor", "2026-09-09"),
    ("Charlotte", "2026-09-16"), ("Lucas", "2026-09-23"),
    ("Julius", "2026-09-30"),
    # October
    ("Alicia", "2026-10-06"), ("Robert", "2026-10-13"),
    ("Cassie", "2026-10-20"), ("Loki", "2026-10-27"),
    # November
    ("Alicia", "2026-11-01"), ("Cassie", "2026-11-02"),
    ("Loki", "2026-11-03"), ("Aurora", "2026-11-04"),
    ("Arthur", "2026-11-05"), ("Lucas", "2026-11-06"),
    ("Charlotte", "2026-11-07"), ("Victor", "2026-11-08"),
    ("Julius", "2026-11-09"), ("Alicia", "2026-11-10"),
    ("Lucas", "2026-11-11"), ("Loki", "2026-11-12"),
    ("Arthur", "2026-11-14"), ("Robert", "2026-11-15"),
    ("Cassie", "2026-11-16")
]

# Open loans to be displayed
ISSUES = [
    ("Shadow Slave", "Charlotte", "2026-11-02"),
    ("One Piece", "Alicia", "2026-11-04"),
    ("One World Under Doom", "Victor", "2026-11-05"),
    ("Reverend Insanity", "Arthur", "2026-11-06"),
    ("Indian Polity", "Loki", "2026-11-07"),
    ("The Hobbit", "Loki", "2026-11-08")
]

# Past loans (already returned) so the overview chart has a full year of activity
HISTORY_ISSUES = [
    # January
    ("Shadow Slave", "Alicia", "2026-01-06", "2026-01-13"),
    ("One Piece", "Loki", "2026-01-10", "2026-01-18"),
    ("Indian Polity", "Arthur", "2026-01-20", "2026-01-27"),
    # February
    ("Naruto", "Cassie", "2026-02-04", "2026-02-11"),
    ("The Hobbit", "Victor", "2026-02-12", "2026-02-19"),
    # March
    ("Bleach", "Charlotte", "2026-03-05", "2026-03-12"),
    ("Reverend Insanity", "Lucas", "2026-03-14", "2026-03-21"),
    ("Iron Man", "Julius", "2026-03-24", "2026-03-31"),
    # April
    ("Attack On Titan", "Aurora", "2026-04-03", "2026-04-10"),
    ("Dragon Ball", "Robert", "2026-04-15", "2026-04-22"),
    # May
    ("Jujutsu Kaisen", "Alicia", "2026-05-07", "2026-05-14"),
    ("The Alchemist", "Loki", "2026-05-18", "2026-05-25"),
    # June
    ("Demon Slayer", "Cassie", "2026-06-02", "2026-06-09"),
    ("Civil War", "Arthur", "2026-06-12", "2026-06-19"),
    ("Secret Wars", "Victor", "2026-06-23", "2026-06-30"),
    # July
    ("The Avengers", "Charlotte", "2026-07-06", "2026-07-13"),
    ("War And Peace", "Lucas", "2026-07-15", "2026-07-22"),
    # August
    ("To Kill A Mockingbird", "Julius", "2026-08-04", "2026-08-11"),
    ("Animal Farm", "Aurora", "2026-08-17", "2026-08-24"),
    # September
    ("Pride and Prejudice", "Robert", "2026-09-03", "2026-09-10"),
    ("The Blue Umbrella", "Alicia", "2026-09-14", "2026-09-21"),
    ("Dreyer's English", "Loki", "2026-09-25", "2026-10-02"),
    # October
    ("Indian Economy", "Cassie", "2026-10-05", "2026-10-12"),
    ("The Lord Of The Rings", "Arthur", "2026-10-16", "2026-10-23")
]


def seed_database():
    """Add any missing sample records without overwriting existing data."""
    create_database()

    existing_titles = {
        book[1].strip().lower() for book in get_book()
    }
    added_books = 0
    for title, author, category, total_copies in BOOKS:
        title_key = title.strip().lower()
        if title_key in existing_titles:
            continue
        if add_books(title, author, category, total_copies):
            existing_titles.add(title_key)
            added_books += 1
    if added_books:
        print(f"Books added successfully ({added_books} new)")
    else:
        print("Books already exist - skipping book seed")

    existing_member_names = {member[1] for member in get_members()}
    added_members = 0
    for name, age, mobile_number, gender in MEMBERS:
        if name in existing_member_names:
            continue
        add_member(name, age, mobile_number, gender)
        existing_member_names.add(name)
        added_members += 1
    if added_members:
        print(f"Members added successfully ({added_members} new)")
    else:
        print("Members already exist - skipping member seed")

    member_ids = {}
    for member in get_members():
        member_ids.setdefault(member[1], member[0])

    existing_visits = {(visit[1], visit[2]) for visit in get_visits()}
    added_visits = 0
    for member_name, visit_date in VISITS:
        member_id = member_ids.get(member_name)
        if member_id is None:
            continue
        key = (member_id, visit_date)
        if key not in existing_visits and record_visit(*key):
            existing_visits.add(key)
            added_visits += 1
    if added_visits:
        print(f"Visits added successfully ({added_visits} new)")
    else:
        print("Visits already exist - skipping visit seed")

    book_ids = {}
    for book in get_book():
        book_ids.setdefault(book[1], book[0])

    if get_issued_books():
        print("Books are already issued - skipping issue seed")
    else:
        issued_count = 0
        for title, member_name, issue_date in ISSUES:
            if title not in book_ids or member_name not in member_ids:
                continue
            if issue_book(book_ids[title], member_ids[member_name], issue_date):
                issued_count += 1
                print(title, "issued successfully")
            else:
                print("Failed to issue:", title)
        if not issued_count:
            print("No sample books were issued")

    added_loans = 0
    for title, member_name, issue_date, return_date in HISTORY_ISSUES:
        if title not in book_ids or member_name not in member_ids:
            continue
        if add_transaction_history(
            book_ids[title], member_ids[member_name], issue_date, return_date
        ):
            added_loans += 1
    if added_loans:
        print(f"Past loans added successfully ({added_loans} new)")
    else:
        print("Past loans already exist - skipping history seed")


def library_database_is_empty():
    """Return True when there are no books, members, visits or loans."""
    create_database()
    connection = get_connection()
    try:
        for table in ("books", "members", "usage_records", "transactions"):
            if connection.execute(
                f"SELECT 1 FROM {table} LIMIT 1"
            ).fetchone() is not None:
                return False
        return True
    finally:
        connection.close()


def seed_database_if_empty():
    """Seed sample data only when the whole library database is empty.

    Runs automatically when the app starts so a fresh deployment (for
    example on a host with an ephemeral disk) has demo data immediately.
    Existing library data is never touched.
    """
    if not library_database_is_empty():
        print("Library data already exists - skipping automatic sample seed")
        return False
    seed_database()
    return True


if __name__ == "__main__":
    seed_database()
