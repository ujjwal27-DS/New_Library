import sqlite3
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

DB_NAME = Path(__file__).parent / "library.db"
STATIC_DIR = Path(__file__).parent / "static"

#Graph colors
COLORS = [
    "#35145B", "#4B1F7A", "#68419A", "#8A66B5", "#A98BD0",
    "#C7B0E3", "#DCC9F0", "#E6D9F2", "#EAD7EF", "#F5F0FA",
]


def _colors(count):
    """Return `count` colors, cycling the palette if needed."""
    return [COLORS[i % len(COLORS)] for i in range(count)]


def _monthly_overview(visits_df, transactions_df):
    """Distinct visiting members and books issued per month from real data."""
    members_by_month = pd.Series(dtype="int64")
    books_by_month = pd.Series(dtype="int64")

    if not visits_df.empty:
        visits = visits_df[["member_id", "visit_date"]].copy()
        visits["month"] = pd.to_datetime(
            visits["visit_date"], errors="coerce").dt.to_period("M")
        visits = visits.dropna(subset=["month"])
        if not visits.empty:
            members_by_month = visits.groupby("month")["member_id"].nunique()

    if not transactions_df.empty:
        issues = transactions_df[["transaction_id", "issue_date"]].copy()
        issues["month"] = pd.to_datetime(
            issues["issue_date"], errors="coerce").dt.to_period("M")
        issues = issues.dropna(subset=["month"])
        if not issues.empty:
            books_by_month = issues.groupby("month")["transaction_id"].count()

    available = [s for s in (members_by_month, books_by_month) if not s.empty]
    if not available:
        return pd.DataFrame()

    # Always show a full year: end at the latest activity (or this month if
    # that is later) and reach back 12 months, keeping any older history.
    today = pd.Period(pd.Timestamp.today(), freq="M")
    latest = max(s.index.max() for s in available)
    earliest = min(s.index.min() for s in available)
    end = max(latest, today)
    start = min(earliest, end - 11)

    all_months = pd.period_range(start, end, freq="M")
    monthly = pd.DataFrame({
        "Monthly Members": members_by_month.reindex(all_months, fill_value=0),
        "Monthly Books": books_by_month.reindex(all_months, fill_value=0),
    })
    monthly.index = [month.strftime("%b %Y") for month in all_months]
    return monthly


def _monthly_visits(visits_df, total_members=0):
    """Monthly visit counts, unique visitors and participation rate."""
    if visits_df.empty:
        return pd.DataFrame()

    visits = visits_df[["member_id", "visit_date"]].copy()
    visits["month"] = pd.to_datetime(
        visits["visit_date"], errors="coerce").dt.to_period("M")
    visits = visits.dropna(subset=["month"])
    if visits.empty:
        return pd.DataFrame()

    monthly = visits.groupby("month").agg(
        visits=("member_id", "size"),
        unique_visitors=("member_id", "nunique"),
    )

    today = pd.Period(pd.Timestamp.today(), freq="M")
    end = max(monthly.index.max(), today)
    start = min(monthly.index.min(), end - 11)
    all_months = pd.period_range(start, end, freq="M")
    monthly = monthly.reindex(all_months, fill_value=0)
    monthly["participation_rate"] = (
        (monthly["unique_visitors"] / total_members * 100).round(1)
        if total_members else 0.0
    )
    monthly.index = [month.strftime("%b %Y") for month in all_months]
    return monthly


def get_dashboard_data(charts=("overview", "categories", "reads")):
    STATIC_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_NAME)
    try:
        books_df = pd.read_sql_query("SELECT * FROM books", connection)
        members_df = pd.read_sql_query("SELECT * FROM members", connection)
        visits_df = pd.read_sql_query("SELECT * FROM usage_records", connection)
        transactions_df = pd.read_sql_query("SELECT * FROM transactions", connection)
    finally:
        connection.close()

    #Dashboard statistics
    total_books = len(books_df)                          # titles, not copies
    total_copies = int(books_df["total_copies"].sum()) if not books_df.empty else 0
    total_members = len(members_df)
    total_visits = len(visits_df)
    currently_issued = int(transactions_df["return_date"].isna().sum())
    active_members = int((members_df["status"] == "Active").sum())
    total_issues = len(transactions_df)

    #Visit analytics (only visits from members that still exist)
    member_ids = set(members_df["member_id"]) if not members_df.empty else set()
    member_visits = pd.DataFrame()
    if not visits_df.empty and member_ids:
        member_visits = visits_df[visits_df["member_id"].isin(member_ids)]

    monthly_visits = _monthly_visits(member_visits, total_members)
    visiting_members = (
        int(member_visits["member_id"].nunique())
        if not member_visits.empty else 0
    )
    participation_rate = round(
        visiting_members / total_members * 100, 1
    ) if total_members else 0

    most_frequent_visitors = []
    if not member_visits.empty:
        name_by_member = (
            dict(zip(members_df["member_id"], members_df["name"]))
            if not members_df.empty else {}
        )
        visit_counts = member_visits.groupby("member_id").size()
        ranked_visitors = sorted(
            (
                (
                    int(member_id),
                    name_by_member.get(int(member_id), f"Member #{int(member_id)}"),
                    int(count),
                )
                for member_id, count in visit_counts.items()
            ),
            key=lambda item: (-item[2], str(item[1]).lower(), item[0]),
        )
        most_frequent_visitors = [
            {"member_id": member_id, "name": name, "visit_count": count}
            for member_id, name, count in ranked_visitors[:5]
        ]

    #Category analysis
    category_analysis = (
        books_df.groupby("category")["total_copies"].sum()
        .sort_values(ascending=False)
    )
    category_reads = pd.Series(dtype="int64")
    if not transactions_df.empty:
        transaction_with_category = transactions_df.merge(
            books_df[["book_id", "category"]], on="book_id")
        category_reads = (
            transaction_with_category.groupby("category")["transaction_id"].count()
            .sort_values(ascending=False)
        )
    most_issued_category = (category_reads.idxmax() if not category_reads.empty else "no data")

    #Monthly overview
    if "overview" in charts:
        monthly_data = _monthly_overview(visits_df, transactions_df)
        plt.figure(figsize=(10, 5))
        if not monthly_data.empty:
            monthly_data.plot(
                kind="bar", ax=plt.gca(), width=0.8,
                color=["#35145B", "#A98BD0"])
        else:
            plt.text(0.5, 0.5, "No data available", ha="center")
        plt.title("Library Overview (last 12 months)")
        plt.xlabel("Month")
        plt.ylabel("Count")
        plt.xticks(rotation=45, ha="right")
        plt.tight_layout()
        plt.savefig(STATIC_DIR / "library_overview.png")
        plt.close()

    #Books by category graph
    if "categories" in charts:
        plt.figure()
        if not category_analysis.empty:
            category_analysis.plot(
                kind="bar", color=_colors(len(category_analysis)))
        else:
            plt.text(0.5, 0.5, "No data available", ha="center")

        plt.title("Total books by category")
        plt.xlabel("category")
        plt.ylabel("total copies")
        plt.tight_layout()
        plt.savefig(STATIC_DIR / "books_by_category.png")
        plt.close()

    #Borrowed books by category graph
    if "reads" in charts:
        plt.figure()
        if not category_reads.empty:
            category_reads.plot(
                kind="pie", autopct="%1.1f%%",
                colors=_colors(len(category_reads)))
        else:
            plt.text(0.5, 0.5, "No data available", ha="center")

        plt.title("Books borrowed by category")
        plt.ylabel("")
        plt.savefig(STATIC_DIR / "category_reads.png")
        plt.close()

    #Monthly visits & participation chart
    if "visits" in charts:
        plt.figure(figsize=(10, 5))
        ax = plt.gca()
        if not monthly_visits.empty:
            positions = list(range(len(monthly_visits)))
            ax.bar(
                positions, monthly_visits["visits"], width=0.7,
                color="#A98BD0", label="Visits")
            ax.set_xticks(positions)
            ax.set_xticklabels(monthly_visits.index, rotation=45, ha="right")
            ax.set_xlabel("Month")
            ax.set_ylabel("Visits")
            ax2 = ax.twinx()
            ax2.plot(
                positions, monthly_visits["unique_visitors"],
                color="#35145B", marker="o", linewidth=2,
                label="Unique visitors")
            ax2.set_ylabel("Unique visitors")
            ax2.set_ylim(bottom=0)
            ax.legend(
                [ax.patches[0], ax2.get_lines()[0]],
                ["Visits", "Unique visitors"], loc="upper left")
        else:
            plt.text(0.5, 0.5, "No data available", ha="center")
        plt.title("Monthly Visits & Participation")
        plt.tight_layout()
        plt.savefig(STATIC_DIR / "visits_overview.png")
        plt.close()

    return {
        "total_books": int(total_books),
        "total_copies": int(total_copies),
        "total_members": int(total_members),
        "total_visits": int(total_visits),
        "currently_issued": int(currently_issued),
        "active_members": int(active_members),
        "total_issues": int(total_issues),
        "most_issued_category": most_issued_category,
        "most_frequent_visitors": most_frequent_visitors,
        "visiting_members": int(visiting_members),
        "participation_rate": float(participation_rate),
        "monthly_visits": [
            {
                "month": month,
                "visits": int(row["visits"]),
                "unique_visitors": int(row["unique_visitors"]),
                "participation_rate": float(row["participation_rate"]),
            }
            for month, row in monthly_visits.iterrows()
        ],
        "category_analysis": category_analysis.to_dict(),
        "category_reads": category_reads.to_dict()
    }