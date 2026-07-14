"""
Backup and restore picks/results between the live Render deployment and this machine.

Usage:
  python3 backup.py backup              # fetch live state, save a local snapshot
  python3 backup.py restore [path]      # push a local snapshot back to the live site
                                         # (defaults to backups/latest_good.json, the most
                                         # recent snapshot that actually had participants in it)
"""
import json
import os
import sys
import time
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
LATEST_PATH = os.path.join(BACKUP_DIR, "latest.json")
LATEST_GOOD_PATH = os.path.join(BACKUP_DIR, "latest_good.json")
LIVE_URL = "https://red-six-race-to-the-cup.onrender.com"


def load_local_admin_password():
    config_path = os.path.join(BASE_DIR, "data", "config.json")
    if os.path.exists(config_path):
        with open(config_path) as f:
            return json.load(f).get("admin_password")
    return None


def http_get(url):
    with urllib.request.urlopen(url, timeout=20) as resp:
        return json.loads(resp.read().decode())


def http_post(url, payload, token=None):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode())


def do_backup():
    state = http_get(f"{LIVE_URL}/api/state")
    os.makedirs(BACKUP_DIR, exist_ok=True)
    snapshot = {
        "participants": state["participants"],
        "match_results": {k: v["winner"] for k, v in state["matches"].items()},
        "bonus_results": state["bonus_results"],
        "saved_at": state["now"],
    }
    count = len(snapshot["participants"])
    ts = time.strftime("%Y%m%d-%H%M%S")
    dated_path = os.path.join(BACKUP_DIR, f"snapshot-{ts}.json")
    with open(dated_path, "w") as f:
        json.dump(snapshot, f, indent=2)
    with open(LATEST_PATH, "w") as f:
        json.dump(snapshot, f, indent=2)

    # Only overwrite the "known-good" restore target when there's actually
    # something in it. Otherwise a spin-down/reset wipes the live site AND
    # silently clobbers the last good backup on the very next scheduled run.
    if count > 0:
        with open(LATEST_GOOD_PATH, "w") as f:
            json.dump(snapshot, f, indent=2)
        print(f"[{ts}] backed up {count} participant(s) -> {dated_path}")
    else:
        print(f"[{ts}] WARNING: live site returned 0 participants — NOT touching latest_good.json. "
              f"(raw snapshot saved to {dated_path} for reference)")


def do_restore(snapshot_path=None):
    path = snapshot_path or LATEST_GOOD_PATH
    with open(path) as f:
        snapshot = json.load(f)

    password = load_local_admin_password()
    if not password:
        print("Could not find admin password in data/config.json")
        sys.exit(1)

    login = http_post(f"{LIVE_URL}/api/admin/login", {"password": password})
    token = login["token"]

    http_post(
        f"{LIVE_URL}/api/admin/restore",
        {
            "participants": snapshot["participants"],
            "match_results": snapshot["match_results"],
            "bonus_results": snapshot["bonus_results"],
        },
        token=token,
    )
    print(f"Restored {len(snapshot['participants'])} participant(s) to the live site (from {path}).")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "backup":
        do_backup()
    elif cmd == "restore":
        do_restore(sys.argv[2] if len(sys.argv) > 2 else None)
    else:
        print(__doc__)
        sys.exit(1)
