# XPLMS

XPLMS is a role-based Experience Point Learning Management System built with
Streamlit, Neon Postgres and Neon Object Storage.

## Features

- Student and administrator workspaces
- Student progress and published-results tracking
- Student CRUD and guarded CSV/Excel bulk imports
- XP, badges, performance analytics and leaderboard
- Study-material library backed by private Neon Object Storage
- Student battles (live refresh every 10 seconds)
- Responsive student experience for mobile devices

## Setup

1. Create a Python virtual environment and install `requirements.txt`.
2. Put these keys in `.streamlit/secrets.toml` (and in Streamlit Cloud secrets):
   `DATABASE_URL`, `NEON_S3_ENDPOINT`, `NEON_S3_REGION`,
   `NEON_S3_ACCESS_KEY_ID`, `NEON_S3_SECRET_ACCESS_KEY`, `OPENAI_API_KEY`.
3. Start the app with `streamlit run app.py`.

`neon_db.py` provides the database and storage client. It keeps the
supabase-py style calls used in `app.py` (`table()`, `rpc()`, `storage`)
working on Neon.

The `supabase_*.sql` files are the schema history from before the move to
Neon (November 2026); the live schema is in the Neon project `xplms`.

The sign-in screen includes safe demo workspaces for reviewing all three roles.
Demo actions do not write to the database.
