const TOKEN_KEY = "redsix_admin_token";

let state = null;
let token = sessionStorage.getItem(TOKEN_KEY);
let pendingMatchWinners = {};
let pendingBonusResults = {};

function teamOptions(teams, selected) {
  return `<option value="">-- not decided --</option>` +
    teams.map(t => `<option value="${t.key}" ${selected === t.key ? "selected" : ""}>${t.flag} ${t.name}</option>`).join("");
}

function teamLabel(teams, key) {
  if (!key) return "TBD";
  const t = teams.find(t => t.key === key);
  return t ? `${t.flag} ${t.name}` : key;
}

async function apiGet(path) {
  const res = await fetch(path);
  return res.json();
}

async function apiPost(path, body, auth) {
  const headers = { "Content-Type": "application/json" };
  if (auth) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(path, { method: "POST", headers, body: JSON.stringify(body) });
  const data = await res.json();
  if (res.status === 401 && auth) {
    sessionStorage.removeItem(TOKEN_KEY);
    token = null;
    document.getElementById("adminContent").style.display = "none";
    document.getElementById("loginPanel").style.display = "block";
    document.getElementById("loginMsg").textContent = "Session expired, please log in again.";
    document.getElementById("loginMsg").className = "form-msg error";
  }
  return { ok: res.ok, data };
}

async function fetchState() {
  state = await apiGet("/api/state");
  render();
}

function render() {
  renderMatchAdmin();
  renderBonusAdmin();
  renderParticipants();
}

function renderMatchAdmin() {
  const container = document.getElementById("matchAdminList");
  container.innerHTML = "";
  ["sf1", "sf2", "third", "final"].forEach(key => {
    const m = state.matches[key];
    const row = document.createElement("div");
    row.className = "match-admin-row";
    const teamsLabel = `${teamLabel(state.teams, m.team_a)} vs ${teamLabel(state.teams, m.team_b)}`;
    const selectedWinner = key in pendingMatchWinners ? pendingMatchWinners[key] : (m.winner || "");
    row.innerHTML = `
      <div>
        <label style="margin-top:0;">${m.label}</label>
        <div class="match-meta" style="margin-bottom:6px;">${teamsLabel} &middot; ${m.display_time}</div>
      </div>
      <div>
        <label style="margin-top:0;">Winner</label>
        <select data-match="${key}">${teamOptions(state.teams.filter(t => [m.team_a, m.team_b].includes(t.key)), selectedWinner)}</select>
      </div>
    `;
    const select = row.querySelector("select");
    select.addEventListener("change", () => {
      pendingMatchWinners[key] = select.value;
    });
    container.appendChild(row);
  });
}

function renderBonusAdmin() {
  const container = document.getElementById("bonusAdminList");
  container.innerHTML = "";
  state.bonus_questions.forEach(q => {
    if (q.key === "final_winner") return; // derived automatically from Final result
    const wrapper = document.createElement("div");
    const labelEl = document.createElement("label");
    labelEl.textContent = `${q.label}`;
    wrapper.appendChild(labelEl);

    const currentValue = q.key in pendingBonusResults ? pendingBonusResults[q.key] : (state.bonus_results[q.key] || "");

    let input;
    if (q.type === "team") {
      input = document.createElement("select");
      input.innerHTML = teamOptions(state.teams, currentValue);
    } else if (q.type === "yesno") {
      input = document.createElement("select");
      input.innerHTML = `<option value="">-- not decided --</option>
        <option value="Yes" ${currentValue === "Yes" ? "selected" : ""}>Yes</option>
        <option value="No" ${currentValue === "No" ? "selected" : ""}>No</option>`;
    } else if (q.type === "number") {
      input = document.createElement("input");
      input.type = "number";
      input.value = currentValue;
    } else {
      input = document.createElement("input");
      input.type = "text";
      input.value = currentValue;
    }
    input.addEventListener("input", () => { pendingBonusResults[q.key] = input.value; });
    input.addEventListener("change", () => { pendingBonusResults[q.key] = input.value; });
    wrapper.appendChild(input);
    container.appendChild(wrapper);
  });
}

function renderParticipants() {
  document.getElementById("participantCount").textContent = state.participants.length;
  const container = document.getElementById("participantList");
  container.innerHTML = "";
  if (state.participants.length === 0) {
    container.innerHTML = `<div class="match-meta">No picks submitted yet.</div>`;
    return;
  }
  state.participants.forEach(p => {
    const row = document.createElement("div");
    row.className = "participant-row";
    row.innerHTML = `
      <span>${p.name} &mdash; ${teamLabel(state.teams, p.team)}</span>
      <button data-name="${p.name}">Remove</button>
    `;
    row.querySelector("button").addEventListener("click", async () => {
      if (!confirm(`Remove ${p.name}'s pick?`)) return;
      const { ok, data } = await apiPost("/api/admin/delete-participant", { name: p.name }, true);
      if (ok) { state = data; render(); }
    });
    container.appendChild(row);
  });
}

document.getElementById("loginBtn").addEventListener("click", async () => {
  const password = document.getElementById("passwordInput").value;
  const msg = document.getElementById("loginMsg");
  const { ok, data } = await apiPost("/api/admin/login", { password }, false);
  if (ok) {
    token = data.token;
    sessionStorage.setItem(TOKEN_KEY, token);
    showAdmin();
  } else {
    msg.textContent = data.error || "Login failed.";
    msg.className = "form-msg error";
  }
});

document.getElementById("saveResultsBtn").addEventListener("click", async () => {
  const msg = document.getElementById("resultsMsg");
  const { ok, data } = await apiPost("/api/admin/results", { matches: pendingMatchWinners }, true);
  if (ok) {
    state = data;
    pendingMatchWinners = {};
    render();
    msg.textContent = "Match results saved.";
    msg.className = "form-msg success";
  } else {
    msg.textContent = data.error || "Failed to save.";
    msg.className = "form-msg error";
  }
});

document.getElementById("saveBonusBtn").addEventListener("click", async () => {
  const msg = document.getElementById("bonusMsg");
  const { ok, data } = await apiPost("/api/admin/results", { bonus_results: pendingBonusResults }, true);
  if (ok) {
    state = data;
    pendingBonusResults = {};
    render();
    msg.textContent = "Bonus answers saved.";
    msg.className = "form-msg success";
  } else {
    msg.textContent = data.error || "Failed to save.";
    msg.className = "form-msg error";
  }
});

document.getElementById("logoutBtn").addEventListener("click", () => {
  sessionStorage.removeItem(TOKEN_KEY);
  token = null;
  document.getElementById("adminContent").style.display = "none";
  document.getElementById("loginPanel").style.display = "block";
});

function showAdmin() {
  document.getElementById("loginPanel").style.display = "none";
  document.getElementById("adminContent").style.display = "block";
  fetchState();
}

if (token) {
  showAdmin();
}
