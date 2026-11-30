# ☕ Java Quiz Challenge

A multi-user **quiz application with a countdown timer**, built with Python and Streamlit.
Students scan a QR code, take a timed quiz, and see their rank on a live leaderboard.
Built as a mini project; designed to handle a class of about 60 students at once.

## Features

- ⏱ **5-second timer per question** with a progress bar; unanswered questions are auto-skipped
- 🎲 **10 random questions per attempt** from a 50-question dataset, with shuffled options
- 🏅 **Live leaderboard** ranked by score, then by faster time
- 📱 **QR code generator** so classmates can join by scanning
- 💾 **SQLite storage** (WAL mode, retries on busy) keeps each student's best attempt
- 🔒 **Admin panel** (password protected): upload a new question dataset, view results, export CSV, reset
- 🧾 Answer review after each attempt

## Tech stack

Python 3.9+, Streamlit, SQLite, pandas, qrcode (Pillow)

## Project structure

```
.
├── app.py              # the whole application
├── questions.csv       # question dataset
├── requirements.txt    # dependencies
├── .streamlit/
│   └── config.toml     # server settings
├── .gitignore
├── LICENSE
└── README.md
```

`quiz.db` is created automatically on first run and is ignored by Git.

## Run locally

```bash
git clone https://github.com/<your-username>/java-quiz-streamlit.git
cd java-quiz-streamlit
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501. To let classmates on the same Wi-Fi join, open the
**Share QR** tab, check that the URL shows your computer's LAN IP
(for example `http://192.168.1.5:8501`), and show the QR. Allow port 8501 in your firewall.

## Deploy (free) on Streamlit Community Cloud

1. Push this repo to GitHub (public).
2. Go to https://share.streamlit.io and sign in with GitHub.
3. Click **Create app**, pick this repo, set the main file to `app.py`, then **Deploy**.
4. Paste the generated `https://<name>.streamlit.app` URL into the **Share QR** tab.

> The free tier can reset the filesystem when the app restarts, so **download the
> results CSV from the Admin tab as soon as the quiz ends.**

## Configuration

| Setting | Where | Default |
|---|---|---|
| Questions per attempt | `N` in `app.py` | 10 |
| Seconds per question | `SEC` in `app.py` | 5 |
| Admin password | `ADMIN_PASSWORD` environment variable (or Streamlit Cloud secret) | `admin123` (**change it**) |

Set the password:

```bash
export ADMIN_PASSWORD="my-strong-password"     # Windows: set ADMIN_PASSWORD=my-strong-password
```

On Streamlit Cloud: **App settings → Secrets** → `ADMIN_PASSWORD = "my-strong-password"`.

## Question dataset format

`questions.csv` columns:

| id | topic | question | a | b | c | d | answer |
|---|---|---|---|---|---|---|---|
| 1 | Basics | Which keyword is used to inherit a class in Java? | implements | extends | inherits | super | B |

- `answer` must be `A`, `B`, `C` or `D`.
- At least 10 questions are required.
- You can replace the dataset from the Admin tab without restarting the app.

## How it handles many users

- Each student's quiz state lives in their own Streamlit session.
- SQLite runs in WAL mode with a 30 s lock timeout and write retries.
- The leaderboard query is cached for 3 s and shared by all sessions.
- The question dataset is cached and reloaded only when the file changes.

## Possible improvements

- Move storage to PostgreSQL/Supabase so results survive restarts
- Question topics/difficulty selection
- Per-question time limits from the dataset
- Rewrite the backend in Java (Spring Boot) with this UI as the client

## License

MIT, see [LICENSE](LICENSE).
