import sqlite3
import json
import os
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "app.db")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")

TEAMS = [
    {"key": "france", "name": "France", "flag": "\U0001F1EB\U0001F1F7"},
    {"key": "spain", "name": "Spain", "flag": "\U0001F1EA\U0001F1F8"},
    {"key": "england", "name": "England", "flag": "\U0001F3F4\U000E0067\U000E0062\U000E0065\U000E006E\U000E0067\U000E007F"},
    {"key": "argentina", "name": "Argentina", "flag": "\U0001F1E6\U0001F1F7"},
]
TEAM_KEYS = {t["key"] for t in TEAMS}
TEAM_NAME_BY_KEY = {t["key"]: t["name"] for t in TEAMS}

# Fixed match schedule (times stored in UTC; CT kickoff shown was CDT = UTC-5 in July)
MATCHES_STATIC = {
    "sf1": {
        "key": "sf1", "label": "Semifinal 1", "fixed_a": "france", "fixed_b": "spain",
        "kickoff": "2026-07-14T19:00:00Z", "venue": "Arlington, Texas",
        "display_time": "Tue, Jul 14 - 2:00 PM CT",
    },
    "sf2": {
        "key": "sf2", "label": "Semifinal 2", "fixed_a": "england", "fixed_b": "argentina",
        "kickoff": "2026-07-15T19:00:00Z", "venue": "Atlanta, Georgia",
        "display_time": "Wed, Jul 15 - 2:00 PM CT",
    },
    "third": {
        "key": "third", "label": "Third-Place Match", "fixed_a": None, "fixed_b": None,
        "kickoff": "2026-07-18T21:00:00Z", "venue": "Miami, Florida",
        "display_time": "Sat, Jul 18 - 4:00 PM CT",
    },
    "final": {
        "key": "final", "label": "FIFA World Cup Final", "fixed_a": None, "fixed_b": None,
        "kickoff": "2026-07-19T19:00:00Z", "venue": "East Rutherford, New Jersey",
        "display_time": "Sun, Jul 19 - 2:00 PM CT",
    },
}
MATCH_ORDER = ["sf1", "sf2", "third", "final"]

POINTS = {
    "sf_win": 10,
    "third_win": 5,
    "final_win": 20,
}

BONUS_QUESTIONS = [
    {"key": "final_winner", "label": "Who wins the Final?", "type": "team", "points": 5},
    {"key": "extra_time", "label": "Will the Final go to extra time or penalties?", "type": "yesno", "points": 3},
    {"key": "total_goals_semis", "label": "Total combined goals in both semifinals (closest guess wins)", "type": "number", "points": 5},
    {"key": "mvp", "label": "Tournament MVP / Golden Ball winner (closest guess)", "type": "text", "points": 5},
    {"key": "loudest_fanbase", "label": "Which fanbase will be loudest in the conference room during the semis?", "type": "team", "points": 2},
    {"key": "cry_rage_quit", "label": "Will someone cry, yell, or rage-quit during England vs Argentina?", "type": "yesno", "points": 2},
]
BONUS_KEYS = {q["key"] for q in BONUS_QUESTIONS}
BONUS_POINTS = {q["key"]: q["points"] for q in BONUS_QUESTIONS}


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def load_config():
    ensure_data_dir()
    if not os.path.exists(CONFIG_PATH):
        default_config = {
            "admin_password": "Redsixmedia6",
            "lock_time": "2026-07-14T19:00:00Z",
        }
        with open(CONFIG_PATH, "w") as f:
            json.dump(default_config, f, indent=2)
        return default_config
    with open(CONFIG_PATH) as f:
        return json.load(f)


def get_connection():
    ensure_data_dir()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS participants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL COLLATE NOCASE,
            team TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS bonus_answers (
            participant_id INTEGER NOT NULL,
            question_key TEXT NOT NULL,
            answer TEXT,
            PRIMARY KEY (participant_id, question_key),
            FOREIGN KEY (participant_id) REFERENCES participants(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS match_results (
            match_key TEXT PRIMARY KEY,
            winner TEXT
        );

        CREATE TABLE IF NOT EXISTS bonus_results (
            question_key TEXT PRIMARY KEY,
            correct_value TEXT
        );
        """
    )
    conn.commit()
    conn.close()


def get_match_results(conn):
    rows = conn.execute("SELECT match_key, winner FROM match_results").fetchall()
    return {r["match_key"]: r["winner"] for r in rows}


def get_bonus_results(conn):
    rows = conn.execute("SELECT question_key, correct_value FROM bonus_results").fetchall()
    return {r["question_key"]: r["correct_value"] for r in rows}


def compute_match_slots(match_results):
    """Returns matches with team_a/team_b filled in (fixed or derived from sf results)."""
    sf1_winner = match_results.get("sf1")
    sf2_winner = match_results.get("sf2")

    def loser(match_key, winner):
        static = MATCHES_STATIC[match_key]
        options = [static["fixed_a"], static["fixed_b"]]
        if winner in options:
            return options[0] if winner == options[1] else options[1]
        return None

    matches = {}
    for key in MATCH_ORDER:
        static = MATCHES_STATIC[key]
        m = dict(static)
        if key == "sf1" or key == "sf2":
            m["team_a"] = static["fixed_a"]
            m["team_b"] = static["fixed_b"]
        elif key == "third":
            m["team_a"] = loser("sf1", sf1_winner) if sf1_winner else None
            m["team_b"] = loser("sf2", sf2_winner) if sf2_winner else None
        elif key == "final":
            m["team_a"] = sf1_winner
            m["team_b"] = sf2_winner
        m["winner"] = match_results.get(key)
        matches[key] = m
    return matches


def valid_teams_for_match(matches, match_key):
    m = matches[match_key]
    return {t for t in [m.get("team_a"), m.get("team_b")] if t}


def upsert_participant(name, team):
    name = name.strip()
    if not name:
        raise ValueError("Name is required")
    if team not in TEAM_KEYS:
        raise ValueError("Invalid team")

    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM participants WHERE name = ? COLLATE NOCASE", (name,)
        ).fetchone()
        ts = now_iso()
        if existing:
            conn.execute(
                "UPDATE participants SET team = ?, updated_at = ? WHERE id = ?",
                (team, ts, existing["id"]),
            )
            participant_id = existing["id"]
        else:
            cur = conn.execute(
                "INSERT INTO participants (name, team, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (name, team, ts, ts),
            )
            participant_id = cur.lastrowid
        conn.commit()
        return participant_id
    finally:
        conn.close()


def upsert_bonus_answers(participant_id, answers):
    conn = get_connection()
    try:
        for key, value in answers.items():
            if key not in BONUS_KEYS:
                continue
            value = "" if value is None else str(value).strip()
            conn.execute(
                """
                INSERT INTO bonus_answers (participant_id, question_key, answer)
                VALUES (?, ?, ?)
                ON CONFLICT(participant_id, question_key)
                DO UPDATE SET answer = excluded.answer
                """,
                (participant_id, key, value),
            )
        conn.commit()
    finally:
        conn.close()


def delete_participant(name):
    conn = get_connection()
    try:
        conn.execute("DELETE FROM participants WHERE name = ? COLLATE NOCASE", (name.strip(),))
        conn.commit()
    finally:
        conn.close()


def set_match_winner(match_key, winner):
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO match_results (match_key, winner) VALUES (?, ?)
            ON CONFLICT(match_key) DO UPDATE SET winner = excluded.winner
            """,
            (match_key, winner),
        )
        conn.commit()
    finally:
        conn.close()


def set_bonus_result(question_key, correct_value):
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO bonus_results (question_key, correct_value) VALUES (?, ?)
            ON CONFLICT(question_key) DO UPDATE SET correct_value = excluded.correct_value
            """,
            (question_key, correct_value),
        )
        conn.commit()
    finally:
        conn.close()


def get_full_state():
    conn = get_connection()
    try:
        match_results = get_match_results(conn)
        bonus_results = get_bonus_results(conn)
        matches = compute_match_slots(match_results)

        participants = conn.execute(
            "SELECT id, name, team, updated_at FROM participants ORDER BY name COLLATE NOCASE"
        ).fetchall()

        bonus_rows = conn.execute("SELECT participant_id, question_key, answer FROM bonus_answers").fetchall()
        bonus_by_participant = {}
        for row in bonus_rows:
            bonus_by_participant.setdefault(row["participant_id"], {})[row["question_key"]] = row["answer"]

        participant_list = []
        for p in participants:
            participant_list.append({
                "id": p["id"],
                "name": p["name"],
                "team": p["team"],
                "bonus": bonus_by_participant.get(p["id"], {}),
            })

        leaderboard = compute_leaderboard(participant_list, matches, bonus_results)

        return {
            "teams": TEAMS,
            "matches": matches,
            "bonus_questions": BONUS_QUESTIONS,
            "bonus_results": bonus_results,
            "participants": participant_list,
            "leaderboard": leaderboard,
        }
    finally:
        conn.close()


def compute_leaderboard(participants, matches, bonus_results):
    match_winners = {k: matches[k]["winner"] for k in MATCH_ORDER}

    # Pre-compute the "closest guess" bonus for total_goals_semis
    goals_correct = bonus_results.get("total_goals_semis")
    closest_ids = set()
    if goals_correct not in (None, ""):
        try:
            correct_num = float(goals_correct)
            numeric_guesses = []
            for p in participants:
                raw = p["bonus"].get("total_goals_semis")
                if raw in (None, ""):
                    continue
                try:
                    numeric_guesses.append((p["id"], abs(float(raw) - correct_num)))
                except ValueError:
                    continue
            if numeric_guesses:
                min_diff = min(diff for _, diff in numeric_guesses)
                closest_ids = {pid for pid, diff in numeric_guesses if diff == min_diff}
        except ValueError:
            pass

    rows = []
    for p in participants:
        team = p["team"]
        sf_points = 0
        if match_winners.get("sf1") == team:
            sf_points += POINTS["sf_win"]
        if match_winners.get("sf2") == team:
            sf_points += POINTS["sf_win"]
        third_points = POINTS["third_win"] if match_winners.get("third") == team else 0
        final_points = POINTS["final_win"] if match_winners.get("final") == team else 0

        bonus_points = 0
        bonus_correct = []

        fw_answer = p["bonus"].get("final_winner")
        if match_winners.get("final") and fw_answer and fw_answer == match_winners["final"]:
            bonus_points += BONUS_POINTS["final_winner"]
            bonus_correct.append("final_winner")

        for key in ("extra_time", "cry_rage_quit"):
            correct = bonus_results.get(key)
            answer = p["bonus"].get(key)
            if correct and answer and answer.strip().lower() == correct.strip().lower():
                bonus_points += BONUS_POINTS[key]
                bonus_correct.append(key)

        correct = bonus_results.get("loudest_fanbase")
        answer = p["bonus"].get("loudest_fanbase")
        if correct and answer and answer == correct:
            bonus_points += BONUS_POINTS["loudest_fanbase"]
            bonus_correct.append("loudest_fanbase")

        correct = bonus_results.get("mvp")
        answer = p["bonus"].get("mvp")
        if correct and answer and answer.strip().lower() == correct.strip().lower():
            bonus_points += BONUS_POINTS["mvp"]
            bonus_correct.append("mvp")

        if p["id"] in closest_ids:
            bonus_points += BONUS_POINTS["total_goals_semis"]
            bonus_correct.append("total_goals_semis")

        total = sf_points + third_points + final_points + bonus_points
        rows.append({
            "name": p["name"],
            "team": team,
            "sf_points": sf_points,
            "third_points": third_points,
            "final_points": final_points,
            "bonus_points": bonus_points,
            "bonus_correct": bonus_correct,
            "total": total,
        })

    rows.sort(key=lambda r: (-r["total"], r["name"].lower()))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    return rows
