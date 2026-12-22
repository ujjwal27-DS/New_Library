from pathlib import Path

from database import (
    create_database, get_connection, add_books, add_member, get_book,
    get_members, get_visits, get_issued_books, record_visit, issue_book,
    add_transaction_history, update_book_image
)

STATIC_DIR = Path(__file__).parent / "static"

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

# Bundled sample covers, keyed by the book title in BOOKS.
BOOK_COVERS = {
    "Reverend Insanity": "book_images/d60fffa4e02740ffb3f19b62f93ced48.jpeg",
    "Shadow Slave": "book_images/f57f846f276c44c08db1c6cd2a8e0de0.jpeg",
    "Omniscient Reader's Viewpoint": "book_images/202b94230f484a828aadbb28474248bc.jpeg",
    "Lord Of The Mysteries": "book_images/251598a008a8407b8eac3359d32163d1.jpeg",
    "Reader's Mage": "book_images/d5c2fff77a214811916c20a1f8bec49a.jpeg",
    "The Greatest Estate Developer": "book_images/7013cc97a77443b5a089aa3dc0723614.jpeg",
    "Regressor instruction Manual": "book_images/235ab5eb2dda47b39ae2ce2621805270.jpeg",
    "The World After The Fall": "book_images/7de09340ada44390a874d6b79a9ddd60.jpeg",
    "Three Ways To Survive In A Ruined World": "book_images/f8c21cf0fd654ce686311a8432190ae9.jpeg",
    "The Beginning After The End": "book_images/d195b53b731b4fb098aec56320fef22c.jpeg",
    "Demonic Emperor": "book_images/c930c853f37746ff8d7aa03e45123a43.jpeg",
    "Re-Zero": "book_images/97f42bfe08fa42348f31520e0e02cd14.jpeg",
    "Myst Might Mayhem": "book_images/0b04a01279dd43339afb558e139820e3.jpeg",
    "Harry Potter And The Philosopher's Stone": "book_images/579c11a3771d4439a75cb4b1ba652659.jpeg",
    "The Hobbit": "book_images/7d93f6197bbb42569560697c928e90b6.jpeg",
    "The Lord Of The Rings": "book_images/f2e64fe8eb5842eb9a0e7e541eabe6d3.jpeg",
    "The Alchemist": "book_images/11e20d86520044729f2f867a09ca0448.jpeg",
    "Iron Man": "book_images/0cf3cad180514462997f1126c2a62265.jpeg",
    "The Incredible Hulk": "book_images/385b2bd1cf9c413ea98a6e77e5c2dc43.jpeg",
    "The Avengers": "book_images/13982c23c25845f5adcfd0cb8abcf2dc.jpeg",
    "Civil War": "book_images/a69adbccb5c64f93807d8bb1ef4b3b1f.jpeg",
    "Secret Wars": "book_images/cf2b0894483f4485b45241c0dd0e9091.jpeg",
    "One World Under Doom": "book_images/be63a0450765417c8ea6084fd4210855.jpeg",
    "The Adventures of Tintin: The Secret of the Unicorn": "book_images/6249570fd83c4fa2a98d8c8f3eba3d53.jpeg",
    "The Blue Umbrella": "book_images/cef3013e6441498e800a319291002cda.jpeg",
    "One Piece": "book_images/50235c6957924832878aafe5648b1762.jpeg",
    "Naruto": "book_images/09776dbf532641f899dbeb7fa7c36e01.jpeg",
    "Bleach": "book_images/2678ca63571647edbcf8e23bb60b91b6.jpeg",
    "Jujutsu Kaisen": "book_images/f0997d652a45492684321c13d5fe3dc1.jpeg",
    "Attack On Titan": "book_images/10a97643cc744957a24bb74fb47a87f3.jpeg",
    "Demon Slayer": "book_images/acb4261ae01844d5906fc236a3bf8c48.jpeg",
    "Dragon Ball": "book_images/d12f78577d2140a2a44bbfce6636978c.jpeg",
    "Indian Polity": "book_images/1d2caa2cc1494b9cb6cc6b05d38c1f09.jpeg",
    "Governance In India": "book_images/ba1d3f289d8446f1abba5de2e7475e3a.jpeg",
    "Everybody Loves A Good Drought": "book_images/abbaba448f784802b082499729e3fcc2.jpeg",
    "Indian Economy": "book_images/6c7e459820024bc39e9f25c5da8020e9.jpeg",
    "Indian Art And Culture": "book_images/075ac264bdf341f89feb9b60bc2bc63f.jpeg",
    "To Kill A Mockingbird": "book_images/2b2c46357801409ead5786a285ca4893.jpeg",
    "Don Quixote": "book_images/8d41d776631d4ef59e6bc741c227c5b8.jpeg",
    "War And Peace": "book_images/00afa2afb6e44e19b59156bf513fdc09.jpeg",
    "A Suitable Boy": "book_images/a833ed24b27345938b7e45355ac3e9f9.jpeg",
    "Crime And Punishment": "book_images/5fa9367f672c42d580b536f50157c483.jpeg",
    "Sherlock Holmes": "book_images/e32d9a883ee9422bbd0000ed98249372.jpeg",
    "Pride and Prejudice": "book_images/2555699773bf4b9e9370d68fec9a9ed2.jpeg",
    "Animal Farm": "book_images/7200f352d51d4b89b88f83a3b2bfcf06.jpeg",
    "The Elements Of Style": "book_images/3778fd09a54345ed85f64f698a88c093.jpeg",
    "Grammatically yours": "book_images/3702c9b078624e73a2857339d33d9c43.jpeg",
    "The Only Grammar book You will Ever Need": "book_images/c9399ed9c0804688b2fe902d580c5298.jpeg",
    "Dreyer's English": "book_images/a4b57240228042b7b0e39a4b309bc0c0.jpeg",
    "Practical English Usage": "book_images/ba188ec218e541d7b1db5caba5a5dbae.jpeg",
}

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


def ensure_sample_covers():
    """Attach bundled covers to sample books that have no cover yet.

    Only rows whose title matches a bundled sample book and whose image_path
    is empty are updated. Custom books and custom/replaced covers are never
    changed.
    """
    updated = 0
    for book in get_book():
        if book["image_path"]:
            continue
        cover = BOOK_COVERS.get(book["title"])
        if cover and (STATIC_DIR / cover).is_file():
            update_book_image(book["book_id"], cover)
            updated += 1
    if updated:
        print(f"Restored bundled covers for {updated} sample book(s)")
    return updated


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
        cover = BOOK_COVERS.get(title)
        image_path = (
            cover if cover and (STATIC_DIR / cover).is_file() else None
        )
        if add_books(
            title, author, category, total_copies, image_path=image_path
        ):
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

    ensure_sample_covers()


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
        ensure_sample_covers()
        return False
    seed_database()
    return True


if __name__ == "__main__":
    seed_database()
