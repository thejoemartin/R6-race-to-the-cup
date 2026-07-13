# Red Six Race to the Cup

Office pool for the 2026 World Cup Final Four: France, Spain, England, Argentina.

## Run it

Requires only Python 3 (no installs needed).

```
python3 server.py
```

Then open:
- Leaderboard / pick page: http://localhost:8000
- Admin page: http://localhost:8000/admin

## Share it with the office

To let others on the same office WiFi join from their own phone/laptop:

1. Find this machine's local IP (System Settings > Network, or run `ipconfig getifaddr en0` on a Mac).
2. Share `http://<that-ip>:8000` with the office instead of `localhost`.
3. Keep this terminal/server running while the pool is active.

## Config

`data/config.json` (created automatically on first run) holds:
- `admin_password` — change this any time, takes effect immediately (no restart needed).
- `lock_time` — UTC timestamp when picks lock (defaults to France vs Spain kickoff, July 14 2026 2:00 PM CT / 19:00 UTC).

All picks and results are stored in `data/app.db` (SQLite). Back it up if you want to preserve results.

## Scoring

- Semifinal win: 10 pts
- Third-place match win: 5 pts
- Final win (champion): 20 pts
- Bonus questions: 2-5 pts each (see the app for the current list)

## Deploy to Render (so the office can reach it from anywhere)

This app is deployed as a free Render web service. **Known tradeoff:** the free tier has no persistent disk — if the service goes idle (~15 min with no traffic) it spins down, and the next visit spins up a fresh container with an empty database. All picks, match results, and bonus answers entered since the last restart are lost and would need to be re-entered via the admin page. If that becomes a problem mid-week, upgrading to a paid "Starter" instance + a small disk (a couple dollars for the tournament week) makes storage permanent — ask and this can be reconfigured.

**First-time setup:**

1. Push this repo to GitHub (see below).
2. On [render.com](https://render.com), sign up/log in, click **New > Blueprint**, and point it at the GitHub repo. Render will read `render.yaml` and configure the service automatically (free plan, `python3 server.py` as the start command).
   - If Blueprint setup doesn't pick up the config, create it manually instead: **New > Web Service** → select the repo → Runtime: `Python 3` → Build Command: `pip install -r requirements.txt` → Start Command: `python3 server.py` → Plan: `Free`.
3. Once deployed, Render gives you a public URL like `https://red-six-race-to-the-cup.onrender.com` — share that with the office instead of the local IP.
4. Visit `/admin` on that URL and confirm the password still works (defaults to what's in `db.py`'s `load_config()` unless changed).

Every `git push` to the connected branch auto-redeploys.

## Branding

Team pick cards use the postcard art in `public/assets/teams/` (`england.jpg`, `france.jpg`, `spain.jpg`, `argentina.jpg`) — `app.js` auto-detects and displays whichever exist. The animated title screen uses `public/assets/cover/stadium-bg.jpg`, `robot.png`, and `trophy.png` (the robot/trophy need transparent backgrounds to layer correctly).
