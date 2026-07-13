import json
import os
import secrets
import hashlib
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import db

PUBLIC_DIR = os.path.join(db.BASE_DIR, "public")
PORT = int(os.environ.get("PORT", "8000"))

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}

# In-memory admin sessions: token -> created_at (reset on server restart)
ADMIN_SESSIONS = {}


def is_locked(config):
    lock_time = config.get("lock_time")
    if not lock_time:
        return False
    try:
        lock_dt = datetime.fromisoformat(lock_time.replace("Z", "+00:00"))
    except ValueError:
        return False
    return datetime.now(timezone.utc) >= lock_dt


def check_admin(headers):
    auth = headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return False
    token = auth[len("Bearer "):].strip()
    return token in ADMIN_SESSIONS


class Handler(BaseHTTPRequestHandler):
    server_version = "RedSixRaceToTheCup/1.0"

    def log_message(self, fmt, *args):
        pass  # keep console quiet; comment out to debug

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def _serve_static(self, path):
        if path == "/":
            path = "/index.html"
        if path == "/admin":
            path = "/admin.html"
        safe_path = os.path.normpath(path).lstrip("/")
        full_path = os.path.join(PUBLIC_DIR, safe_path)
        if not full_path.startswith(PUBLIC_DIR):
            self._send_json(403, {"error": "Forbidden"})
            return
        if not os.path.isfile(full_path):
            self._send_json(404, {"error": "Not found"})
            return
        ext = os.path.splitext(full_path)[1]
        content_type = CONTENT_TYPES.get(ext, "application/octet-stream")
        with open(full_path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/state":
            config = db.load_config()
            state = db.get_full_state()
            state["now"] = db.now_iso()
            state["lock_time"] = config.get("lock_time")
            state["locked"] = is_locked(config)
            self._send_json(200, state)
            return

        self._serve_static(path)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_json_body()

        if path == "/api/pick":
            self._handle_pick(body)
            return

        if path == "/api/admin/login":
            self._handle_admin_login(body)
            return

        if path == "/api/admin/results":
            self._handle_admin_results(body)
            return

        if path == "/api/admin/delete-participant":
            self._handle_delete_participant(body)
            return

        if path == "/api/admin/restore":
            self._handle_admin_restore(body)
            return

        self._send_json(404, {"error": "Not found"})

    def _handle_pick(self, body):
        config = db.load_config()
        if is_locked(config):
            self._send_json(403, {"error": "Picks are locked. The first semifinal has kicked off."})
            return

        name = str(body.get("name", "")).strip()
        team = str(body.get("team", "")).strip()
        bonus = body.get("bonus") or {}

        if not name:
            self._send_json(400, {"error": "Name is required."})
            return
        if team not in db.TEAM_KEYS:
            self._send_json(400, {"error": "Please pick a valid team."})
            return
        if not isinstance(bonus, dict):
            bonus = {}

        try:
            participant_id = db.upsert_participant(name, team)
            db.upsert_bonus_answers(participant_id, bonus)
        except ValueError as e:
            self._send_json(400, {"error": str(e)})
            return

        state = db.get_full_state()
        state["now"] = db.now_iso()
        state["lock_time"] = config.get("lock_time")
        state["locked"] = is_locked(config)
        self._send_json(200, state)

    def _handle_admin_login(self, body):
        config = db.load_config()
        password = str(body.get("password", ""))
        if password and password == config.get("admin_password"):
            token = secrets.token_hex(24)
            ADMIN_SESSIONS[token] = db.now_iso()
            self._send_json(200, {"token": token})
        else:
            self._send_json(401, {"error": "Incorrect password."})

    def _handle_admin_results(self, body):
        if not check_admin(self.headers):
            self._send_json(401, {"error": "Not authorized. Please log in again."})
            return

        matches_in = body.get("matches") or {}
        bonus_in = body.get("bonus_results") or {}

        # Validate + apply match winners in bracket order so third/final slots
        # can be validated against freshly-derived teams.
        current_results = {}
        conn = db.get_connection()
        try:
            current_results = db.get_match_results(conn)
        finally:
            conn.close()

        for key in db.MATCH_ORDER:
            if key not in matches_in:
                continue
            winner = matches_in[key]
            winner = None if winner in ("", None) else str(winner)
            working_results = dict(current_results)
            matches_snapshot = db.compute_match_slots(working_results)
            if winner is not None:
                valid = db.valid_teams_for_match(matches_snapshot, key)
                if valid and winner not in valid:
                    self._send_json(400, {"error": f"'{winner}' is not a valid winner for {key} yet."})
                    return
            db.set_match_winner(key, winner)
            current_results[key] = winner

        for key, value in bonus_in.items():
            if key not in db.BONUS_KEYS:
                continue
            value = None if value in ("", None) else str(value).strip()
            db.set_bonus_result(key, value)

        state = db.get_full_state()
        config = db.load_config()
        state["now"] = db.now_iso()
        state["lock_time"] = config.get("lock_time")
        state["locked"] = is_locked(config)
        self._send_json(200, state)

    def _handle_delete_participant(self, body):
        if not check_admin(self.headers):
            self._send_json(401, {"error": "Not authorized. Please log in again."})
            return
        name = str(body.get("name", "")).strip()
        if not name:
            self._send_json(400, {"error": "Name is required."})
            return
        db.delete_participant(name)
        state = db.get_full_state()
        self._send_json(200, state)

    def _handle_admin_restore(self, body):
        # Replays a previously-backed-up snapshot (participants + results) into
        # the database. Intentionally bypasses the pick-lock check below, since
        # this is restoring already-collected data after a data loss, not
        # accepting a fresh submission.
        if not check_admin(self.headers):
            self._send_json(401, {"error": "Not authorized. Please log in again."})
            return

        participants = body.get("participants") or []
        match_results = body.get("match_results") or {}
        bonus_results = body.get("bonus_results") or {}

        try:
            for p in participants:
                name = str(p.get("name", "")).strip()
                team = str(p.get("team", "")).strip()
                if not name or team not in db.TEAM_KEYS:
                    continue
                participant_id = db.upsert_participant(name, team)
                db.upsert_bonus_answers(participant_id, p.get("bonus") or {})
        except ValueError as e:
            self._send_json(400, {"error": str(e)})
            return

        for key in db.MATCH_ORDER:
            if key in match_results:
                db.set_match_winner(key, match_results[key])

        for key, value in bonus_results.items():
            if key in db.BONUS_KEYS:
                db.set_bonus_result(key, value)

        state = db.get_full_state()
        config = db.load_config()
        state["now"] = db.now_iso()
        state["lock_time"] = config.get("lock_time")
        state["locked"] = is_locked(config)
        self._send_json(200, state)


def main():
    db.init_db()
    db.load_config()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Red Six Race to the Cup running at http://localhost:{PORT}")
    print(f"Admin page at http://localhost:{PORT}/admin")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()
