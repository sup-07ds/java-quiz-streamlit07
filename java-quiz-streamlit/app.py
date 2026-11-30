
"""
Quiz Application with Timer  -  Streamlit (multi-user, dataset driven)
Run:  streamlit run app.py --server.address 0.0.0.0
Files needed in the same folder: app.py, questions.csv
"""
import io
import os
import random
import socket
import sqlite3
import time

import pandas as pd
import qrcode
import streamlit as st

# ---------------- CONFIG ----------------
N = 10                          # questions per attempt (picked randomly from dataset)
SEC = 10                        # seconds per question
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "quiz.db")
QUESTIONS_FILE = os.path.join(BASE_DIR, "questions.csv")
ADMIN_PASS = os.environ.get("ADMIN_PASSWORD", "admin123")
REQUIRED_COLS = ["question", "a", "b", "c", "d", "answer"]


# ---------------- DATASET ----------------
@st.cache_data(show_spinner=False)
def load_bank(mtime):
    """Read questions.csv once; re-read only when the file changes."""
    df = pd.read_csv(QUESTIONS_FILE, dtype=str).fillna("")
    bank = []
    for r in df.to_dict("records"):
        opts = [r["a"], r["b"], r["c"], r["d"]]
        ans = "ABCD".index(r["answer"].strip().upper())
        bank.append((r["question"], opts, ans))
    return bank


def get_bank():
    return load_bank(os.path.getmtime(QUESTIONS_FILE))


# ---------------- DATABASE (SQLite, WAL mode, safe for many users) ----------------
@st.cache_resource
def init_db():
    """Create the results table in the database beside this app."""
    os.makedirs(BASE_DIR, exist_ok=True)
    with sqlite3.connect(DB_FILE, timeout=30) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute(
            """CREATE TABLE IF NOT EXISTS attempts (
                   usn TEXT PRIMARY KEY,
                   name TEXT NOT NULL,
                   score INTEGER NOT NULL,
                   secs INTEGER NOT NULL,
                   ts REAL NOT NULL
               )"""
        )
        c.commit()
    return True


def conn():
    # Always ensure the schema exists before any read or write.
    init_db()
    c = sqlite3.connect(DB_FILE, timeout=30)
    c.execute("PRAGMA synchronous=NORMAL")
    return c


def save_attempt(usn, name, score, secs):
    """Keep each student's best attempt, retrying briefly if SQLite is busy."""
    last_error = None
    for attempt in range(6):
        c = None
        try:
            c = conn()
            row = c.execute(
                "SELECT score, secs FROM attempts WHERE usn=?", (usn,)
            ).fetchone()
            if row is None or score > row[0] or (score == row[0] and secs < row[1]):
                c.execute(
                    "INSERT OR REPLACE INTO attempts (usn, name, score, secs, ts) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (usn, name, score, secs, time.time()),
                )
                c.commit()
            leaderboard.clear()
            return
        except sqlite3.OperationalError as exc:
            last_error = exc
            time.sleep(0.2 * (attempt + 1))
        finally:
            if c is not None:
                c.close()

    raise RuntimeError(f"Could not save quiz result to the database: {last_error}")


@st.cache_data(ttl=3, show_spinner=False)           # one DB read per 3 s for ALL users
def leaderboard():
    c = conn()
    df = pd.read_sql_query(
        "SELECT usn, name, score, secs, ts FROM attempts "
        "ORDER BY score DESC, secs ASC, ts ASC", c)
    c.close()
    df.insert(0, "Rank", range(1, len(df) + 1))
    return df


# ---------------- QUIZ LOGIC (all state is per-session) ----------------
def new_quiz():
    qs = []
    bank = get_bank()
    for q, opts, ans in random.sample(bank, min(N, len(bank))):
        o = [(t, k == ans) for k, t in enumerate(opts)]
        random.shuffle(o)
        qs.append({"q": q, "opts": o})
    s = st.session_state
    s.qs, s.i, s.score, s.log = qs, 0, 0, []
    s.t0 = s.qstart = time.time()
    s.stage = "quiz"


def answer(k):
    s = st.session_state
    # Ignore a duplicate timer/button callback after the quiz has finished.
    if s.stage != "quiz" or s.i >= len(s.qs):
        return
    q = s.qs[s.i]
    correct = next(t for t, ok in q["opts"] if ok)
    mine = q["opts"][k][0] if k is not None else "No answer (time up)"
    ok = k is not None and q["opts"][k][1]
    s.score += int(ok)
    s.log.append((q["q"], mine, correct, ok))
    s.i += 1
    if s.i >= len(s.qs):
        s.secs = int(time.time() - s.t0)
        try:
            save_attempt(s.usn, s.name, s.score, s.secs)
            s.save_error = None
        except Exception as exc:
            s.save_error = str(exc)
        s.stage = "result"
    else:
        s.qstart = time.time()


@st.fragment(run_every=1)
def question_view():
    s = st.session_state
    # The final answer can change the stage while this fragment is rerunning.
    if s.stage != "quiz" or s.i >= len(s.qs):
        st.rerun()
        return
    left = SEC - (time.time() - s.qstart)
    if left <= 0:                                   # time up -> next question
        answer(None)
        st.rerun()
    q = s.qs[s.i]
    st.caption(f"Question {s.i + 1} of {len(s.qs)}   |   Score: {s.score}")
    st.progress(min(max(left / SEC, 0.0), 1.0), text=f"⏱ {int(left) + 1}s left")
    st.subheader(q["q"])
    for k, (text, _) in enumerate(q["opts"]):
        if st.button(text, key=f"opt_{s.i}_{k}", width="stretch"):
            answer(k)
            st.rerun()


@st.fragment(run_every=5)                           # live leaderboard, refreshes itself
def live_board():
    df = leaderboard()
    st.metric("Students attempted", len(df))
    if df.empty:
        st.info("No attempts yet.")
        return
    show = df[["Rank", "name", "usn", "score", "secs"]].rename(
        columns={"name": "Name", "usn": "USN", "score": "Score", "secs": "Time (s)"})
    st.dataframe(show, hide_index=True, width="stretch")


def lan_ip():
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "localhost"


# ---------------- UI ----------------
st.set_page_config(page_title="Java Quiz Challenge", page_icon="☕", layout="centered")
init_db()
st.title("☕ Java Quiz Challenge")
st.session_state.setdefault("stage", "start")

tab_quiz, tab_lb, tab_qr, tab_admin = st.tabs(
    ["📝 Quiz", "🏅 Leaderboard", "📱 Share QR", "🔒 Admin"])

# ----- Quiz tab -----
with tab_quiz:
    s = st.session_state
    if s.stage == "start":
        st.write(f"**{N} random questions · {SEC} seconds each · instant score and rank**")
        name = st.text_input("Your name", max_chars=30)
        usn = st.text_input("USN / Roll number", max_chars=15)
        if st.button("Start Quiz", type="primary", width="stretch"):
            if not name.strip() or not usn.strip():
                st.error("Please enter both name and USN.")
            else:
                s.name, s.usn = name.strip(), usn.strip().upper()
                new_quiz()
                st.rerun()

    elif s.stage == "quiz":
        question_view()

    else:  # result
        df = leaderboard()
        me = df[df.usn == s.usn]
        total = len(s.qs)
        st.header(f"{s.name}, you scored {s.score} / {total}")
        if s.get("save_error"):
            st.warning(
                "Your quiz was completed, but the result could not be saved: "
                + s.save_error
            )
        c1, c2, c3 = st.columns(3)
        c1.metric("Correct", s.score)
        c2.metric("Wrong / timed out", total - s.score)
        c3.metric("Time", f"{s.secs}s")
        if not me.empty:
            st.success(f"Your best rank: #{int(me.Rank.iloc[0])} of {len(df)} students")
        with st.expander("Review answers"):
            for n, (q, mine, correct, ok) in enumerate(s.log, 1):
                st.markdown(f"**{n}. {q}**  \n"
                            f"Your answer: {'✅' if ok else '❌'} {mine}"
                            + ("" if ok else f"  \nCorrect: **{correct}**"))
        if st.button("Try again", width="stretch"):
            s.stage = "start"
            st.rerun()

# ----- Leaderboard tab -----
with tab_lb:
    live_board()

# ----- QR tab -----
with tab_qr:
    st.write("Students on the same Wi-Fi (or the deployed URL) can scan this QR to join.")
    url = st.text_input("Quiz URL", value=f"http://{lan_ip()}:8501")
    if url:
        buf = io.BytesIO()
        qrcode.make(url).save(buf, format="PNG")
        st.image(buf.getvalue(), width=280)
        st.download_button("Download QR (PNG)", buf.getvalue(), "quiz_qr.png", "image/png")

# ----- Admin tab -----
with tab_admin:
    pw = st.text_input("Admin password", type="password")
    if pw == ADMIN_PASS:
        st.subheader("Dataset")
        st.write(f"Questions in dataset: **{len(get_bank())}**")
        up = st.file_uploader("Replace questions.csv", type="csv")
        if up is not None and st.button("Use this dataset"):
            try:
                new = pd.read_csv(up, dtype=str).fillna("")
                missing = [c for c in REQUIRED_COLS if c not in new.columns]
                if missing:
                    st.error(f"Missing columns: {missing}")
                elif len(new) < N:
                    st.error(f"Need at least {N} questions.")
                elif not new.answer.str.strip().str.upper().isin(list("ABCD")).all():
                    st.error("Answer column must contain only A, B, C or D.")
                else:
                    new.to_csv(QUESTIONS_FILE, index=False)
                    load_bank.clear()
                    st.success(f"Dataset updated: {len(new)} questions.")
            except Exception as e:
                st.error(f"Could not read file: {e}")

        st.subheader("Results")
        df = leaderboard()
        st.metric("Total students attempted", len(df))
        if not df.empty:
            out = df.copy()
            out["time"] = pd.to_datetime(out.ts, unit="s")
            out = out.drop(columns="ts")
            st.dataframe(out, hide_index=True, width="stretch")
            st.download_button("Download results (CSV)", out.to_csv(index=False),
                               "quiz_results.csv", "text/csv")
        if st.checkbox("I want to delete all results") and st.button("Reset database"):
            c = conn()
            c.execute("DELETE FROM attempts")
            c.commit()
            c.close()
            leaderboard.clear()
            st.success("All results cleared.")
            st.rerun()
    elif pw:
        st.error("Wrong password.")
