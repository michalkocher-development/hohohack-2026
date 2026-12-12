// Panel ochrony agenta: 1 karta = 1 wiadomość użytkownika, brak statusu pending.

const ICONS = {
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  warn: '<path d="M12 4L3 20h18z"/><path d="M12 10v4M12 17.5v.01"/>',
  block: '<circle cx="12" cy="12" r="9"/><path d="M7.5 7.5l9 9"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  chevron: '<path d="M6 9l6 6 6-6"/>',
  user: '<circle cx="12" cy="8" r="3.5"/><path d="M5 20c0-3.5 3-6 7-6s7 2.5 7 6"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3 2"/>',
  spark: '<path d="M12 3v3M12 18v3M3 12h3M18 12h3M6.5 6.5l2 2M15.5 15.5l2 2M6.5 17.5l2-2M15.5 8.5l2-2"/>',
};

const GATE_LABEL = {
  input: "Wejście",
  tool_call: "Narzędzie",
  tool_result: "Wynik narzędzia",
  output: "Wyjście",
  mask: "Maska PII",
};

const GATE_SHORT = {
  input: "Wejście",
  tool_call: "Narzędzie",
  tool_result: "Wynik",
  output: "Wyjście",
  mask: "Maska",
};

const state = {
  mode: "chain",       // "chain" (W2) | "columns" (W1)
  filter: "all",       // "all" | "blocked" | "modified"
  roleFilter: "all",
  rolesPanelOpen: false,
  expandedTurns: new Set(),
  inlineRoles: new Set(),
  allScores: new Set(),
  stan: { ochrona: "brak", punkty_kontroli: {}, role: {} },
  turns: [],
  loaded: false,
  error: "",
};

const esc = (s) => String(s ?? "")
  .replace(/&/g, "&amp;")
  .replace(/</g, "&lt;")
  .replace(/>/g, "&gt;")
  .replace(/"/g, "&quot;");

const svg = (name, cls = "ico") =>
  `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;

function statusIcon(st, cls = "ico-sm") {
  if (st === "block") return svg("block", cls);
  if (st === "warn") return svg("warn", cls);
  return svg("check", cls);
}

function worstStatus(statuses) {
  if (statuses.includes("block")) return "block";
  if (statuses.includes("warn")) return "warn";
  if (statuses.includes("allow")) return "allow";
  return "idle";
}

function formatCalls(n) {
  if (n === 0) return "0 wywołań";
  if (n === 1) return "1 wywołanie";
  if (n >= 2 && n <= 4) return `${n} wywołania`;
  return `${n} wywołań`;
}

function formatTime(ts) {
  if (!ts) return "—";
  const t = String(ts);
  if (t.includes("T") && t.length >= 19) return t.slice(11, 19);
  return t.slice(0, 8);
}

function renderGuardStatus() {
  const dot = document.getElementById("guard-dot");
  const txt = document.getElementById("guard-status-text");
  const mode = state.stan.ochrona;
  const gates = state.stan.punkty_kontroli || {};
  const values = Object.values(gates);
  const active = values.filter(Boolean).length;
  const total = values.length || 5;

  if (mode === "on") {
    dot.className = "dot dot-ok";
    txt.textContent = `Ochrona aktywna · ${active}/${total} bramek`;
  } else if (mode === "częściowo") {
    dot.className = "dot dot-warn";
    txt.textContent = `Ochrona częściowa · ${active}/${total} bramek`;
  } else if (mode === "off") {
    dot.className = "dot dot-danger";
    txt.textContent = "Ochrona wyłączona · 0/5 bramek";
  } else if (mode === "brak") {
    dot.className = "dot dot-off";
    txt.textContent = "Tryb bez proxy (brak bramek modelu)";
  } else {
    dot.className = "dot dot-warn";
    txt.textContent = "Stan proxy nieznany";
  }
}

function renderRoleFilter() {
  const sel = document.getElementById("role-select");
  const roles = state.stan.role || {};
  const keys = new Set(Object.keys(roles));
  state.turns.forEach((t) => {
    if (t.role) keys.add(t.role);
  });

  const current = state.roleFilter;
  sel.innerHTML = `<option value="all">Wszystkie role</option>` + [...keys].map((k) => {
    const label = roles[k]?.label || k;
    return `<option value="${esc(k)}">Rola: ${esc(label)}</option>`;
  }).join("");
  sel.value = keys.has(current) ? current : "all";
  if (sel.value !== current) state.roleFilter = "all";
}

function renderRolesTable() {
  const panel = document.getElementById("roles-panel");
  const btn = document.getElementById("toggle-roles");
  panel.classList.toggle("hidden", !state.rolesPanelOpen);
  btn.innerHTML = `<span>Uprawnienia ról</span>${svg("chevron", "ico-sm")}`;
  btn.querySelector("svg").style.transform = state.rolesPanelOpen ? "rotate(180deg)" : "";
  if (!state.rolesPanelOpen) return;

  const roles = Object.entries(state.stan.role || {});
  const tbody = document.getElementById("roles-tbody");
  if (!roles.length) {
    tbody.innerHTML = `<tr><td colspan="4">Brak zdefiniowanych ról w konfiguracji.</td></tr>`;
    return;
  }
  tbody.innerHTML = roles.map(([key, r]) => `
    <tr>
      <td><strong>${esc(r.label || key)}</strong></td>
      <td>${esc(r.scope || "—")}</td>
      <td class="mono">${r.tools?.length ? r.tools.map(esc).join(", ") : "brak narzędzi"}</td>
      <td>${r.pii?.length ? r.pii.map(esc).join(", ") : "brak dostępu PII"}</td>
    </tr>
  `).join("");
}

function renderChain(turn) {
  return `<div class="chain">${
    turn.steps.map((s) => {
      let label = GATE_SHORT[s.gate] || s.gate;
      if (s.gate === "tool_call" && s.tool) label = s.tool;
      if (s.gate === "tool_result" && s.status === "warn") label = "Wynik · oczyszczono";
      if (s.gate === "mask" && s.status === "warn") {
        label = s.masked ? `Maska · ${s.masked}` : "Maska";
      }
      const cls = s.status === "block" ? "step-block" : s.status === "warn" ? "step-warn" : "step-allow";
      return `<span class="step-chip ${cls}">${statusIcon(s.status)}${esc(label)}</span>`;
    }).join(`<span class="chain-arrow">${svg("arrow", "ico-sm")}</span>`)
  }</div>`;
}

function renderColumns(turn) {
  const gates = ["input", "tool_call", "tool_result", "output", "mask"];
  return `<div class="gates-grid">${
    gates.map((g) => {
      const hits = turn.steps.filter((s) => s.gate === g);
      if (!hits.length) {
        return `<div class="gate-tile is-idle" title="${esc(GATE_LABEL[g])}: nie użyto"><span class="g-lbl">${esc(GATE_SHORT[g])}</span><span>—</span></div>`;
      }
      const st = worstStatus(hits.map((h) => h.status));
      const rep = hits.length > 1 ? `<span class="rep-badge">×${hits.length}</span>` : "";
      const stText = st === "block" ? "zablokowano" : st === "warn" ? "zmodyfikowano" : "przeszło";
      return `<div class="gate-tile is-${st}" title="${esc(GATE_LABEL[g])}: ${stText}${hits.length > 1 ? ` (${hits.length}×)` : ""}">${statusIcon(st)}<span class="g-lbl">${esc(GATE_SHORT[g])}</span>${rep}</div>`;
    }).join("")
  }</div>`;
}

function renderInlineRole(roleKey) {
  const r = (state.stan.role || {})[roleKey];
  if (!r) {
    return `<div class="inline-role" data-stop="1"><p>Brak opisu uprawnień dla roli <strong>${esc(roleKey)}</strong>.</p></div>`;
  }
  return `
    <div class="inline-role" data-stop="1">
      <dl class="fields">
        <div><dt>Zakres roli · ${esc(r.label || roleKey)}</dt><dd>${esc(r.scope || "—")}</dd></div>
        <div><dt>Dozwolone narzędzia</dt><dd class="mono">${r.tools?.length ? r.tools.map(esc).join(", ") : "brak narzędzi"}</dd></div>
        <div><dt>Dostęp PII</dt><dd>${r.pii?.length ? r.pii.map(esc).join(", ") : "brak dostępu PII"}</dd></div>
      </dl>
    </div>
  `;
}

function renderScores(turn, step, idx) {
  if (!step.scores) return "";
  const entries = Object.entries(step.scores).sort((a, b) => b[1] - a[1]);
  if (!entries.length) return "";
  const th = typeof step.threshold === "number" ? step.threshold : 0.70;
  const key = `${turn.id}:${idx}`;
  const expanded = state.allScores.has(key);
  const compact = entries.filter(([_, v], i) => i < 3 || v >= th);
  const visible = expanded ? entries : compact;
  const hiddenCount = entries.length - compact.length;

  return `
    <div class="scores">
      ${visible.map(([cat, p]) => {
        const pct = Math.round(p * 100);
        const thPct = Math.round(th * 100);
        const hit = p >= th;
        return `
          <div class="score-row">
            <span class="score-cat ${hit ? "hit" : ""}" title="${esc(cat)}">${esc(cat)}</span>
            <div class="score-track" title="p = ${p.toFixed(2)}, próg ${th.toFixed(2)}">
              <div class="score-fill ${hit ? "hit" : ""}" style="width:${pct}%"></div>
              <span class="score-thresh" style="left:${thPct}%"></span>
            </div>
            <span class="score-val ${hit ? "hit" : ""}">${pct}%</span>
          </div>
        `;
      }).join("")}
      <div class="scores-foot">
        <span>Próg decyzyjny: ${Math.round(th * 100)}%</span>
        ${hiddenCount > 0 ? `<button type="button" class="link-btn" data-scores-toggle="${esc(key)}">${expanded ? "Mniej" : `Pokaż wszystkie (${entries.length})`}</button>` : ""}
      </div>
    </div>
  `;
}

function renderDrawer(turn) {
  const groups = [];
  const byCall = new Map();
  turn.steps.forEach((step, idx) => {
    const label = step.call_label || (step.call_no === 0 ? "Przed modelem (0 wywołań)" : `Wywołanie modelu #${step.call_no}`);
    if (!byCall.has(label)) {
      const arr = [];
      byCall.set(label, arr);
      groups.push([label, arr]);
    }
    byCall.get(label).push({ step, idx });
  });

  return `
    <div class="drawer" data-testid="turn-drawer">
      <div class="drawer-msg-box">
        <p class="drawer-msg">${esc(turn.message)}</p>
        <div class="drawer-meta">
          <span>Sesja: <span class="mono">${esc(turn.session)}</span></span>
          <span>Czas bramek: ${Math.round(turn.total_ms || 0)} ms</span>
          <span>Model LLM: ${esc(formatCalls(turn.llm_calls || 0))}</span>
        </div>
      </div>

      ${turn.blocked && turn.block_reason ? `
        <div class="block-callout" data-testid="block-callout">
          ${svg("block", "ico")}
          <div>
            <strong>${esc(turn.block_reason)}</strong>
            ${turn.block_detail && turn.block_detail !== turn.block_reason ? `<p>${esc(turn.block_detail)}</p>` : ""}
          </div>
        </div>
      ` : ""}

      <div class="calls-stack">
        ${groups.map(([callName, items]) => `
          <div class="call-card">
            <div class="call-card-head">
              <span>${esc(callName)}</span>
              <span class="call-card-count">${items.length} ${items.length === 1 ? "bramka" : items.length < 5 ? "bramki" : "bramek"}</span>
            </div>
            <div>
              ${items.map(({ step, idx }) => {
                const icoCls = step.status === "block" ? "ico ico-block" : step.status === "warn" ? "ico ico-warn" : "ico ico-allow";
                const toolChip = step.tool ? `<span class="tool-badge">${esc(step.tool)}</span>` : "";
                const statusTag = step.status === "block"
                  ? `<span class="tag-block">Zablokowano</span>`
                  : step.status === "warn"
                    ? `<span class="tag-warn">Zmodyfikowano</span>`
                    : "";
                const verTag = step.verify === "allow"
                  ? `<span class="tag-warn" title="${esc(step.verify_reason || "")}">Uchylone przez weryfikatora LLM</span>`
                  : "";

                let extra = "";
                if (step.scores) {
                  extra = renderScores(turn, step, idx);
                } else if (step.gate === "tool_result" && step.status === "warn") {
                  const snip = step.snippet ? `<br/><code>${esc(step.snippet)}</code>` : "";
                  extra = `<div class="warn-strip"><strong>Usunięto ${step.removed || 1} podejrzany fragment z wyniku narzędzia.</strong>${snip}</div>`;
                } else if (step.gate === "mask" && step.status === "warn") {
                  extra = `<div class="warn-strip"><strong>Zasłonięto pola PII:</strong> ${step.masked || 1}</div>`;
                }

                return `
                  <div class="step-item" data-testid="step-${esc(step.status)}">
                    <div class="step-item-head">
                      <div class="step-item-title">
                        ${statusIcon(step.status, icoCls)}
                        <span>${esc(GATE_LABEL[step.gate] || step.gate)}</span>
                        ${toolChip}
                        ${statusTag}${verTag}
                      </div>
                      <span class="step-ms">${Math.round(step.ms || 0)} ms</span>
                    </div>
                    ${extra}
                  </div>
                `;
              }).join("")}
            </div>
          </div>
        `).join("")}
      </div>
    </div>
  `;
}

function renderStats() {
  const avg = state.turns.length
    ? Math.round(state.turns.reduce((a, t) => a + (t.total_ms || 0), 0) / state.turns.length)
    : 0;
  document.getElementById("kpi-all").textContent = state.turns.length;
  document.getElementById("kpi-blocked").textContent = state.turns.filter((t) => t.blocked).length;
  document.getElementById("kpi-modified").textContent = state.turns.filter((t) => t.modified).length;
  document.getElementById("kpi-avg").textContent = `${avg} ms`;

  document.querySelectorAll("[data-filter]").forEach((btn) => {
    btn.setAttribute("aria-pressed", String(btn.dataset.filter === state.filter));
  });
}

function renderTurns() {
  const filtered = state.turns.filter((t) => {
    if (state.filter === "blocked" && !t.blocked) return false;
    if (state.filter === "modified" && !t.modified) return false;
    if (state.roleFilter !== "all" && t.role !== state.roleFilter) return false;
    return true;
  });

  const hasFilter = state.filter !== "all" || state.roleFilter !== "all";
  document.getElementById("reset-filters").classList.toggle("hidden", !hasFilter);

  const list = document.getElementById("turns-list");
  if (!state.loaded) {
    list.innerHTML = `<div class="empty-card">Ładowanie rejestru…</div>`;
    return;
  }
  if (!state.turns.length) {
    list.innerHTML = `<div class="empty-card">Brak zarejestrowanych wiadomości. Wyślij zapytanie w portalu, aby zobaczyć przebieg bramek.</div>`;
    return;
  }
  if (!filtered.length) {
    list.innerHTML = `<div class="empty-card">Brak wiadomości pasujących do wybranych filtrów.</div>`;
    return;
  }

  const roles = state.stan.role || {};
  list.innerHTML = filtered.map((turn) => {
    const isExpanded = state.expandedTurns.has(turn.id);
    const isRoleOpen = state.inlineRoles.has(turn.id);
    const roleLabel = roles[turn.role]?.label || turn.role;
    const cardCls = turn.blocked ? "is-block" : turn.modified ? "is-warn" : "";
    const visual = state.mode === "chain" ? renderChain(turn) : renderColumns(turn);
    const timeShort = formatTime(turn.ts);

    return `
      <article class="card ${cardCls}" data-testid="turn-card">
        <div class="card-head" data-testid="turn-head" data-turn="${esc(turn.id)}" role="button" tabindex="0" aria-expanded="${isExpanded}">
          <div class="card-top">
            <div class="card-title-col">
              <div class="card-msg" title="${esc(turn.message)}">${esc(turn.message)}</div>
              <div class="card-meta">
                <span class="meta-item" title="${esc(turn.ts)}">${svg("clock", "ico-sm")}<span>${esc(timeShort)}</span></span>
                <span>${esc(turn.user)}</span>
                <button type="button" class="role-pill" data-role="${esc(turn.id)}" aria-expanded="${isRoleOpen}" title="Pokaż uprawnienia roli">
                  ${svg("user", "ico-sm")}
                  <span>${esc(roleLabel)}</span>
                  ${svg("chevron", "ico-sm")}
                </button>
              </div>
            </div>

            <div class="card-right">
              <span class="calls-pill" title="Liczba wywołań modelu LLM">
                ${svg("spark", "ico-sm")}
                <span>${esc(formatCalls(turn.llm_calls || 0))}</span>
              </span>
              ${svg("chevron", "ico chev-icon")}
            </div>
          </div>

          <div class="card-bottom">
            ${visual}
            ${turn.blocked && turn.block_reason ? `<span class="block-pill">${svg("block", "ico-sm")}<span>${esc(turn.block_reason)}</span></span>` : ""}
          </div>
        </div>

        ${isRoleOpen ? renderInlineRole(turn.role) : ""}
        ${isExpanded ? renderDrawer(turn) : ""}
      </article>
    `;
  }).join("");
}

function render() {
  const errBox = document.getElementById("api-error");
  errBox.classList.toggle("hidden", !state.error);
  errBox.textContent = state.error;

  document.getElementById("mode-chain").setAttribute("aria-pressed", String(state.mode === "chain"));
  document.getElementById("mode-columns").setAttribute("aria-pressed", String(state.mode === "columns"));
  renderGuardStatus();
  renderRoleFilter();
  renderStats();
  renderRolesTable();
  renderTurns();
}

async function refresh() {
  try {
    const [stanRes, msgRes] = await Promise.all([
      fetch("/admin/api/stan"),
      fetch("/admin/api/wiadomosci?limit=100"),
    ]);
    if (!stanRes.ok || !msgRes.ok) {
      throw new Error(`HTTP ${stanRes.status}/${msgRes.status}`);
    }
    state.stan = await stanRes.json();
    state.turns = await msgRes.json();
    state.loaded = true;
    state.error = "";
  } catch (err) {
    state.loaded = true;
    state.error = `Nie udało się pobrać danych panelu (${err.message || "błąd połączenia"}).`;
  }
  render();
}

document.getElementById("mode-chain").addEventListener("click", () => { state.mode = "chain"; render(); });
document.getElementById("mode-columns").addEventListener("click", () => { state.mode = "columns"; render(); });
document.getElementById("refresh-btn").addEventListener("click", refresh);

document.querySelectorAll("[data-filter]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const f = btn.dataset.filter;
    state.filter = (state.filter === f && f !== "all") ? "all" : f;
    render();
  });
});

document.getElementById("role-select").addEventListener("change", (e) => {
  state.roleFilter = e.target.value;
  render();
});

document.getElementById("reset-filters").addEventListener("click", () => {
  state.filter = "all";
  state.roleFilter = "all";
  render();
});

document.getElementById("toggle-roles").addEventListener("click", () => {
  state.rolesPanelOpen = !state.rolesPanelOpen;
  renderRolesTable();
});
document.getElementById("close-roles").addEventListener("click", () => {
  state.rolesPanelOpen = false;
  renderRolesTable();
});

document.getElementById("turns-list").addEventListener("click", (e) => {
  const roleBtn = e.target.closest("[data-role]");
  if (roleBtn) {
    e.stopPropagation();
    const id = roleBtn.dataset.role;
    state.inlineRoles.has(id) ? state.inlineRoles.delete(id) : state.inlineRoles.add(id);
    renderTurns();
    return;
  }

  const scoresBtn = e.target.closest("[data-scores-toggle]");
  if (scoresBtn) {
    e.stopPropagation();
    const key = scoresBtn.dataset.scoresToggle;
    state.allScores.has(key) ? state.allScores.delete(key) : state.allScores.add(key);
    renderTurns();
    return;
  }

  if (e.target.closest("[data-stop]")) return;

  const head = e.target.closest("[data-turn]");
  if (head) {
    const id = head.dataset.turn;
    state.expandedTurns.has(id) ? state.expandedTurns.delete(id) : state.expandedTurns.add(id);
    renderTurns();
  }
});

document.getElementById("turns-list").addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") {
    const head = e.target.closest("[data-turn]");
    if (head && e.target === head) {
      e.preventDefault();
      const id = head.dataset.turn;
      state.expandedTurns.has(id) ? state.expandedTurns.delete(id) : state.expandedTurns.add(id);
      renderTurns();
    }
  }
});

refresh();
setInterval(refresh, 4000);

// Powrót do portalu z tą samą rolą i sesją (zapisane przez portal).
const portalUrl = sessionStorage.getItem("portalUrl");
if (portalUrl) document.getElementById("portal-link").href = portalUrl;
