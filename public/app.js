const TEAM_NAME_KEY = "redsix_participant_name";

let state = null;
let selectedTeam = null;
let bonusAnswers = {};
let teamArt = {}; // key -> image path, only set once confirmed to load

function preloadTeamArt(teams) {
  teams.forEach(team => {
    const path = `assets/teams/${team.key}.jpg`;
    const img = new Image();
    img.onload = () => {
      teamArt[team.key] = path;
      renderTeamGrid();
    };
    img.src = path;
  });
}

function fmtDateTime(iso) {
  const d = new Date(iso);
  return d.toLocaleString(undefined, {
    weekday: "short", month: "short", day: "numeric",
    hour: "numeric", minute: "2-digit",
  });
}

function teamLabel(teams, key) {
  if (!key) return "TBD";
  const t = teams.find(t => t.key === key);
  return t ? `${t.flag} ${t.name}` : key;
}

let artPreloaded = false;

async function fetchState() {
  const res = await fetch("/api/state");
  state = await res.json();
  if (!artPreloaded) {
    artPreloaded = true;
    preloadTeamArt(state.teams);
  }
  render();
}

function render() {
  renderLockBanner();
  renderTeamGrid();
  renderBonusFields();
  renderMatches();
  renderLeaderboard();
  applyLockedUI();
}

function renderLockBanner() {
  const banner = document.getElementById("lockBanner");
  if (state.locked) {
    banner.className = "banner locked";
    banner.innerHTML = `<strong>Picks are locked.</strong> The first semifinal has kicked off. Good luck!`;
  } else {
    const lockTime = fmtDateTime(state.lock_time);
    banner.className = "banner";
    banner.innerHTML = `Picks lock at <strong>${lockTime}</strong> (France vs Spain kickoff). Submit or edit your pick before then!`;
  }
}

function renderTeamGrid() {
  const grid = document.getElementById("teamGrid");
  grid.innerHTML = "";
  state.teams.forEach(team => {
    const card = document.createElement("label");
    card.className = "team-card" + (selectedTeam === team.key ? " selected" : "");
    const inner = teamArt[team.key]
      ? `<img class="card-art" src="${teamArt[team.key]}" alt="${team.name}">`
      : `<span class="flag">${team.flag}</span><span>${team.name}</span>`;
    card.innerHTML = `
      <input type="radio" name="team" value="${team.key}" ${selectedTeam === team.key ? "checked" : ""}>
      ${inner}
    `;
    card.addEventListener("click", () => {
      selectedTeam = team.key;
      renderTeamGrid();
    });
    grid.appendChild(card);
  });
}

function renderBonusFields() {
  const container = document.getElementById("bonusFields");
  container.innerHTML = "";
  state.bonus_questions.forEach(q => {
    const wrapper = document.createElement("div");
    const labelEl = document.createElement("label");
    labelEl.textContent = `${q.label} (${q.points} pts)`;
    wrapper.appendChild(labelEl);

    if (q.type === "team") {
      const select = document.createElement("select");
      select.innerHTML = `<option value="">-- choose a team --</option>` +
        state.teams.map(t => `<option value="${t.key}" ${bonusAnswers[q.key] === t.key ? "selected" : ""}>${t.flag} ${t.name}</option>`).join("");
      select.addEventListener("change", () => { bonusAnswers[q.key] = select.value; });
      wrapper.appendChild(select);
    } else if (q.type === "yesno") {
      const toggle = document.createElement("div");
      toggle.className = "yesno-toggle";
      ["Yes", "No"].forEach(opt => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = opt;
        if (bonusAnswers[q.key] === opt) btn.classList.add("selected");
        btn.addEventListener("click", () => {
          bonusAnswers[q.key] = opt;
          renderBonusFields();
        });
        toggle.appendChild(btn);
      });
      wrapper.appendChild(toggle);
    } else if (q.type === "number") {
      const input = document.createElement("input");
      input.type = "number";
      input.min = "0";
      input.value = bonusAnswers[q.key] || "";
      input.addEventListener("input", () => { bonusAnswers[q.key] = input.value; });
      wrapper.appendChild(input);
    } else {
      const input = document.createElement("input");
      input.type = "text";
      input.maxLength = 60;
      input.value = bonusAnswers[q.key] || "";
      input.addEventListener("input", () => { bonusAnswers[q.key] = input.value; });
      wrapper.appendChild(input);
    }
    container.appendChild(wrapper);
  });
}

function renderMatches() {
  const list = document.getElementById("matchList");
  list.innerHTML = "";
  ["sf1", "sf2", "third", "final"].forEach(key => {
    const m = state.matches[key];
    const card = document.createElement("div");
    card.className = "match-card";
    const teams = `${teamLabel(state.teams, m.team_a)} vs ${teamLabel(state.teams, m.team_b)}`;
    card.innerHTML = `
      <div>
        <div class="match-teams">${m.label}: ${teams}</div>
        <div class="match-meta">${m.display_time} &middot; ${m.venue}</div>
      </div>
      ${m.winner ? `<div class="match-winner">WINNER: ${teamLabel(state.teams, m.winner)}</div>` : ""}
    `;
    list.appendChild(card);
  });
}

function renderLeaderboard() {
  const body = document.getElementById("leaderboardBody");
  body.innerHTML = "";
  if (state.leaderboard.length === 0) {
    body.innerHTML = `<tr><td colspan="8" style="text-align:center; color:#777;">No picks yet. Be the first!</td></tr>`;
    return;
  }
  state.leaderboard.forEach(row => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="rank-badge">${row.rank}</td>
      <td>${row.name}</td>
      <td>${teamLabel(state.teams, row.team)}</td>
      <td>${row.sf_points}</td>
      <td>${row.third_points}</td>
      <td>${row.final_points}</td>
      <td>${row.bonus_points}</td>
      <td class="total-col">${row.total}</td>
    `;
    body.appendChild(tr);
  });
}

function applyLockedUI() {
  const submitBtn = document.getElementById("submitBtn");
  submitBtn.disabled = !!state.locked;
  submitBtn.textContent = state.locked ? "PICKS ARE LOCKED" : "LOCK IN MY PICK";
}

function loadSavedPick() {
  const savedName = localStorage.getItem(TEAM_NAME_KEY);
  if (!savedName) return;
  document.getElementById("nameInput").value = savedName;
  const existing = state.participants.find(p => p.name.toLowerCase() === savedName.toLowerCase());
  if (existing) {
    selectedTeam = existing.team;
    bonusAnswers = { ...existing.bonus };
    renderTeamGrid();
    renderBonusFields();
  }
}

document.getElementById("pickForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const msg = document.getElementById("formMsg");
  msg.textContent = "";
  msg.className = "form-msg";

  const name = document.getElementById("nameInput").value.trim();
  if (!name) {
    msg.textContent = "Please enter your name.";
    msg.className = "form-msg error";
    return;
  }
  if (!selectedTeam) {
    msg.textContent = "Please pick a team.";
    msg.className = "form-msg error";
    return;
  }

  try {
    const res = await fetch("/api/pick", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, team: selectedTeam, bonus: bonusAnswers }),
    });
    const data = await res.json();
    if (!res.ok) {
      msg.textContent = data.error || "Something went wrong.";
      msg.className = "form-msg error";
      return;
    }
    localStorage.setItem(TEAM_NAME_KEY, name);
    state = data;
    render();
    msg.textContent = "Your pick is locked in. Good luck!";
    msg.className = "form-msg success";
  } catch (err) {
    msg.textContent = "Network error, please try again.";
    msg.className = "form-msg error";
  }
});

function initPressStart() {
  const el = document.getElementById('pressStart');
  if (!el) return;
  el.addEventListener('click', () => {
    window.open('minigame.html', 'redsixPenaltyShootout', 'width=720,height=540');
  });
}

async function init() {
  await fetchState();
  loadSavedPick();
  initPressStart();
  setInterval(fetchState, 20000);
}

init();
