# Screenshots

These are real screenshots of the Library Management System running with sample
data. They are referenced from the **Screenshots** section of the main `README.md`.

| File | Page shown |
|---|---|
| `login.jpg` | Staff login page |
| `dashboard.jpg` | Dashboard with statistics, overdue notices and overview chart |
| `books.jpg` | Book catalog card grid (Administrator view) |
| `members.jpg` | Members list and Record a Visit form (Administrator view) |
| `records.jpg` | Issue & Return page with issue form and currently issued books |
| `analysis.jpg` | Analysis page with category charts (Administrator view) |
| `activity-log.jpg` | Staff activity log (Administrator view) |
| `settings.jpg` | System settings and staff accounts (Administrator view) |

## Keeping screenshots current

1. Start the app locally with sample data (see the main `README.md`):
   `python data.py` (optional for demo data) then `python app.py`.
2. Open <http://127.0.0.1:5000/> in a browser, sign in with your local staff account,
   and capture the pages you want to show.
3. Replace or add images in this folder using clear, lowercase filenames. Reference
   any new images in the **Screenshots** section of the main `README.md`.
4. Check that no real personal data, passwords, or sensitive member details are visible
   before committing. Uploaded cover images in `static/book_images/` are not tracked by
   Git; only screenshot directly if you have permission to show any covers visible.
