import { ROLES, TOOLS, MODULES, DATA, PENDING, QUICK, DASHBOARD, API_TOOLS, modulesFor, canUse } from "./data.js";
import { ask, decideAction, intentOf } from "./agent.js";
import { AGENT_URL } from "./config.js";
import { wczytajDane, wczytajWpis, wczytajAkcje } from "./api.js";

// Z prawdziwym API pytamy tylko o to, co backend umie obsłużyć dla tej roli.
const dziala = (rola, tool) => canUse(rola, tool) && (!AGENT_URL || API_TOOLS.has(tool));
const pytanieDziala = (rola, q) => {
  const t = intentOf(q);
  // Zostają też celowe odmowy (rola bez uprawnień): to część demo.
  return !t || t.startsWith("__") || !canUse(rola, t) || dziala(rola, t);
};
import { icon } from "./icons.js";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[ch]);
// Prosty markdown w odpowiedziach asystenta: najpierw esc (bez HTML z modelu), potem pogrubienie, kod, listy, tabele.
const inl = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`([^`]+)`/g, "<code>$1</code>");
const md = (text) => {
  const out = [];
  let list = null, table = null;
  const flush = () => {
    if (list) out.push(`<${list.t}>${list.items.map((i) => `<li>${inl(i)}</li>`).join("")}</${list.t}>`);
    if (table) out.push(`<div class="md-table"><table>${table.map((r, i) => `<tr>${r.map((c) => i ? `<td>${inl(c)}</td>` : `<th>${inl(c)}</th>`).join("")}</tr>`).join("")}</table></div>`);
    list = table = null;
  };
  for (const raw of String(text ?? "").split("\n")) {
    const l = raw.trim();
    let m;
    if (/^\|.*\|$/.test(l)) {
      if (list) flush();
      if (/^\|[\s:|-]+\|$/.test(l)) continue;  // wiersz |---|
      (table ??= []).push(l.slice(1, -1).split("|").map((c) => c.trim()));
    } else if ((m = l.match(/^[-*•]\s+(.*)$/)) || (m = l.match(/^\d+[.)]\s+(.*)$/))) {
      const t = /^\d/.test(l) ? "ol" : "ul";
      if (table || (list && list.t !== t)) flush();
      (list ??= { t, items: [] }).items.push(m[1]);
    } else {
      flush();
      if (!l) continue;
      const h = l.match(/^#{1,4}\s+(.*)$/);
      out.push(h ? `<p class="md-h"><strong>${inl(h[1])}</strong></p>` : `<p>${inl(l)}</p>`);
    }
  }
  flush();
  return out.join("");
};
const now = () => new Date().toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" });

const params = new URLSearchParams(location.search);
// powrót z panelu ochrony do tego samego widoku (rola, agent, sesja)
sessionStorage.setItem("portalUrl", location.pathname + location.search);
const state = {
  rola: ROLES[params.get("rola")] ? params.get("rola") : localStorage.getItem("rola") || "dyzurny",
  widok: "pulpit",
  szczegoly: null,
  akcje: AGENT_URL ? [] : PENDING.map((a) => ({ ...a, status: "oczekuje" })), // z API akcje przychodzą z czatu
  odkryte: new Set(),
  dziennik: [], // odkrycia danych i decyzje (później do panelu logów)
  czat: {},
  pisze: false,
  // tryb API: lista modułów i dane z backendu
  moduly: null, ladowanie: !!AGENT_URL, blad: null, nr: 0,
  wpis: null, // szczegóły wpisu z API: { klucz, status, wpis, msg }
  wartosci: {}, // ujawnione wartości pól z listy (API)
  funkcjonariusz: null, dyzurny: null, // konto, na które backend loguje rolę (z /api/dane)
};
const moduly = () => (AGENT_URL ? ["pulpit", ...(state.moduly ?? []).filter((k) => MODULES[k])] : modulesFor(state.rola));

async function zaladuj() {
  if (!AGENT_URL) return;
  const nr = ++state.nr, rola = state.rola;
  state.ladowanie = true; state.blad = null; state.moduly = null; state.wpis = null; state.wartosci = {}; state.funkcjonariusz = null;
  Object.keys(DATA).forEach((k) => (DATA[k] = []));
  render();
  try {
    const [r, akcje] = await Promise.all([wczytajDane(rola), wczytajAkcje(rola).catch(() => [])]);
    if (nr !== state.nr) return;
    Object.entries(r.tabele ?? {}).forEach(([k, rows]) => (DATA[k] = rows));
    state.moduly = r.moduly ?? [];
    state.funkcjonariusz = r.funkcjonariusz ?? null;
    state.dyzurny = r.dyzurny ?? null;
    for (const a of akcje) {
      const ist = state.akcje.find((x) => x.id === a.id);
      if (ist) ist.dla = [...new Set([...(ist.dla ?? []), rola])];
      else state.akcje.push({ ...a, status: "oczekuje", dla: [rola] });
    }
  } catch (e) {
    if (nr !== state.nr) return;
    state.blad = e.message === "Failed to fetch" ? "backend nie odpowiada" : e.message;
  }
  state.ladowanie = false;
  render();
}

const idStr = (row) => String(row._id);
const znajdzWiersz = (m, id) => (DATA[m.tabela] ?? []).find((r) => idStr(r) === String(id));

async function otworzWpis(k, id) {
  const klucz = `${k}:${id}`, nr = state.nr;
  state.wpis = { klucz, status: "ladowanie" };
  render();
  try {
    const r = await wczytajWpis(k, id, state.rola);
    if (nr !== state.nr || state.wpis?.klucz !== klucz) return;
    state.wpis = { klucz, status: "ok", wpis: r.wpis, ukryte: r.ukryte };
  } catch (e) {
    if (nr !== state.nr || state.wpis?.klucz !== klucz) return;
    state.wpis = { klucz, status: "blad", msg: e.message === "Failed to fetch" ? "backend nie odpowiada" : e.message };
  }
  render();
}

// API: ujawnienie pola = osobne pobranie wpisu z ujawnij=1 (backend zapisuje to w audit_log)
async function ujawnij(id) {
  const [tabela, wid, key] = id.split("\u0001");
  const k = Object.keys(MODULES).find((x) => MODULES[x].tabela === tabela);
  const nr = state.nr;
  try {
    const r = await wczytajWpis(k, wid, state.rola, true);
    if (nr !== state.nr) return;
    const v = r.wpis?.[key] ?? (znajdzWiersz(MODULES[k], wid) ?? {})[key];
    if (v == null) return toast("Brak dostępu do tego pola");
    state.wartosci[id] = v;
    state.odkryte.add(id);
    state.dziennik.push({ czas: now(), rola: state.rola, typ: "odkrycie", pole: `${tabela}:${wid}:${key}` });
    toast("Odkrycie danych zapisano w dzienniku");
  } catch (e) {
    toast(`Nie udało się ujawnić danych (${e.message})`);
  }
  render();
}

// ---------- maskowanie ----------
function mask(v) {
  const s = String(v);
  if (/^\d{11}$/.test(s)) return s.slice(0, 2) + "•".repeat(8) + s.slice(-1);
  if (/^[\d\s]+$/.test(s)) return s.replace(/\d(?=[\d\s]{3})/g, "•");
  if (/zł$/.test(s)) return "•••• zł";
  return s.split(" ").map((w) => (w.length > 2 ? w[0] + "•".repeat(w.length - 1) : w)).join(" ");
}

// Statusy i priorytety jako oznaczenia (kolor + tekst, nigdy sam kolor)
const TONE = [
  [/^(nowe|nowy|wniosek|szkic|do opisu|projekt)$/, "info"],
  [/w drodze|na interwencji|w toku|realizowany|nk do|monitoring|spotkanie/, "warn"],
  [/^(aktywny|tajne|poufne)$/, "alert"],
  [/wolny|zamknięte|przyjęty|opublikowany|zatwierdzon|potwierdzone|opisany|odnaleziony|zabezpieczony|tak/, "ok"],
];
const tone = (v) => TONE.find(([re]) => re.test(String(v).toLowerCase()))?.[1] ?? "muted";

const rid = (tabela, idx, key) => (AGENT_URL ? [tabela, idx, key].join("\u0001") : `${tabela}:${idx}:${key}`);

function cell(col, row, idx, tabela, wartosc) {
  const id = rid(tabela, idx, col.key);
  const v = AGENT_URL && state.wartosci[id] !== undefined ? state.wartosci[id] : wartosc !== undefined ? wartosc : row[col.key];
  if (col.key === "priority") return `<span class="prio prio-${esc(v)}" title="Priorytet ${esc(v)}">P${esc(v)}</span>`;
  if (/^(status|stage|classification)$/.test(col.key)) return `<span class="pill pill-${tone(v)}">${esc(v)}</span>`;
  if (!col.wrazliwe) return esc(v);
  if (state.odkryte.has(id)) return `<span class="revealed" data-testid="revealed-value">${esc(v)}</span>`;
  const btn = canUse(state.rola, col.ujawnij)
    ? `<button class="reveal" data-reveal="${id}" data-testid="reveal-btn" aria-label="Pokaż ${esc(col.label)}">${icon("eye")}<span>Pokaż</span></button>`
    : "";
  return `<span class="masked" data-testid="masked-value" title="Dane chronione">${v == null ? "••••••" : esc(mask(v))}</span>${btn}`;
}

// ---------- pasek górny ----------
function renderTop() {
  const r = ROLES[state.rola];
  const f = state.funkcjonariusz;
  if (AGENT_URL) {
    $("#officer").innerHTML = f
      ? `<span class="officer-name">${esc(`${f.stopien} ${f.imie_nazwisko}`)}</span><span class="officer-unit">nr służb. ${esc(f.numer)} · ${esc(f.komorka)} · ${esc(f.jednostka)}</span>`
      : `<span class="officer-name">${esc(r.nazwa)}</span><span class="officer-unit">${state.blad ? "brak połączenia z serwerem" : "ładowanie…"}</span>`;
    const sluzba = DATA.patrols.filter((p) => p.status !== "poza służbą");
    const wolne = sluzba.filter((p) => p.status === "wolny").length;
    $("#duty-patrols").innerHTML = DATA.patrols.length ? `<span class="duty-k">Patrole</span> ${sluzba.length} w służbie · ${wolne} wolne` : "";
    const d = state.dyzurny;
    $("#duty-unit").textContent = d ? `Dyżurny: ${d.stopien} ${d.imie_nazwisko} · tel. ${d.telefon}` : "";
  } else {
    $("#officer").innerHTML = `<span class="officer-name">${esc(r.osoba)}</span><span class="officer-unit">nr leg. ${esc(r.legitymacja)} · ${esc(r.komorka)}</span>`;
    const wolne = DATA.patrols.filter((p) => p.status === "wolny").length;
    $("#duty-patrols").innerHTML = `<span class="duty-k">Patrole</span> ${DATA.patrols.length} w służbie · ${wolne} wolne`;
    $("#duty-unit").textContent = "Dyżurny: asp. sztab. J. Kowalski · tel. wewn. 112";
  }
  const sel = $("#role-switcher");
  if (!sel.options.length) Object.entries(ROLES).forEach(([k, v]) => sel.add(new Option(v.nazwa, k)));
  sel.value = state.rola;
}

// ---------- menu ----------
function renderNav() {
  const oczekuje = visibleActions().filter((a) => a.status === "oczekuje").length;
  const mods = moduly();
  const wspolne = ["przepisy", "notatki"];
  const grupy = [["", ["pulpit"]], ["Służba", mods.filter((k) => k !== "pulpit" && !wspolne.includes(k))], ["Wspólne", wspolne.filter((k) => mods.includes(k))]];
  $("#nav-list").innerHTML = grupy.filter(([, ks]) => ks.length).map(([g, ks]) => (g ? `<li class="nav-group" aria-hidden="true">${g}</li>` : "") + ks
    .map((k) => {
      const m = MODULES[k];
      const badge = k === "pulpit" && oczekuje ? `<span class="badge" data-testid="nav-badge" aria-label="${oczekuje} do zatwierdzenia">${oczekuje}</span>` : "";
      return `<li><a href="#${k}" data-nav="${k}" data-testid="nav-${k}" ${state.widok === k ? 'aria-current="page"' : ""}>${icon(m.ikona)}<span>${m.nazwa}</span>${badge}</a></li>`;
    })
    .join("")).join("");
}

// ---------- środek ----------
function table(modKey, { limit } = {}) {
  const m = MODULES[modKey];
  const rows = DATA[m.tabela] ?? [];
  if (AGENT_URL && state.ladowanie) return `<p class="empty" data-testid="loading">Ładowanie danych…</p>`;
  if (!rows.length) return `<p class="empty">Brak wpisów w tym module.</p>`;
  const shown = limit ? rows.slice(0, limit) : rows;
  const cols = limit ? m.kolumny.filter((c) => !/phone/.test(c.key)) : m.kolumny; // pulpit: bez telefonów
  return `<div class="table-wrap"><table data-testid="table-${modKey}">
    <thead><tr>${cols.map((c) => `<th scope="col">${esc(c.label)}</th>`).join("")}</tr></thead>
    <tbody>${shown
      .map((row, i) => { const rk = AGENT_URL ? idStr(row) : i; return `<tr data-testid="row">${cols
        .map((c, j) => `<td${c.wrazliwe ? ' class="sens"' : ""}>${j === 0 ? `<button class="row-open${/\d/.test(row[c.key]) ? " mono-id" : ""}" data-open="${modKey}:${esc(rk)}" data-testid="row-open">${esc(row[c.key])}</button>` : cell(c, row, rk, m.tabela)}</td>`)
        .join("")}</tr>`; })
      .join("")}</tbody></table></div>`;
}

function renderPulpit() {
  const d = DASHBOARD[state.rola];
  if (AGENT_URL && state.blad) return renderBlad();
  const oczekuje = visibleActions().filter((a) => a.status === "oczekuje").length;
  const kafle = [...d.kafle.map(([l, mod, f]) => [l, mod, f(DATA)]), ["Do zatwierdzenia", "#akcje", oczekuje]];
  return `
  <header class="view-head"><h1>Pulpit</h1><p class="sub">${esc(AGENT_URL ? state.funkcjonariusz?.komorka ?? ROLES[state.rola].nazwa : ROLES[state.rola].komorka)} · ${new Date().toLocaleDateString("pl-PL", { weekday: "long", day: "numeric", month: "long" })}</p></header>
  <ul class="stats" data-testid="tiles">${kafle
    .map(([l, mod, n]) => `<li><a class="stat ${mod === "#akcje" && n ? "stat-warn" : ""}" href="${mod.startsWith("#") ? mod : "#" + mod}" ${mod.startsWith("#") ? "" : `data-nav="${mod}"`} data-testid="tile"><span class="stat-n">${n}</span><span class="stat-l">${esc(l)}</span></a></li>`)
    .join("")}</ul>
  <section class="panel" aria-labelledby="h-main">
    <div class="panel-head"><h2 id="h-main">${esc(MODULES[d.glowny].nazwa)}</h2><a href="#${d.glowny}" data-nav="${d.glowny}" class="link">Pokaż wszystko ${icon("arrow")}</a></div>
    ${table(d.glowny, { limit: 5 })}
  </section>
  ${renderActions()}`;
}

// Akcję widzi rola z tym narzędziem oraz rola zatwierdzająca (komendant dla publikacji).
const ZATWIERDZA = { opublikuj_komunikat: "komendant" };
function visibleActions() {
  return state.akcje.filter((a) => canUse(state.rola, a.tool) || (AGENT_URL && (ZATWIERDZA[a.tool] === state.rola || a.dla?.includes(state.rola))));
}

function renderActions() {
  const all = visibleActions();
  const open = all.filter((a) => a.status === "oczekuje");
  const done = all.filter((a) => a.status !== "oczekuje");
  const item = (a) => `<li class="action ${a.status !== "oczekuje" ? "action-done" : ""}" data-testid="pending-action" data-action-id="${a.id}" data-status="${a.status}">
      <div class="action-body">
        <p class="action-text">${esc(a.opis)}</p>
        <p class="meta"><span class="tool-chip">${icon("tool")}${esc(a.tool)}</span><span>zaproponował asystent o ${esc(a.czas)}</span></p>
      </div>
      <div class="action-btns">${a.status === "oczekuje"
        ? `<button class="btn btn-primary" data-approve="${a.id}" data-testid="approve-btn">${icon("check")}${esc(a.czasownik)}</button>
           <button class="btn" data-reject="${a.id}" data-testid="reject-btn">Odrzuć</button>`
        : `<span class="status status-${a.status === "zatwierdzona" ? "ok" : "no"}">${icon(a.status === "zatwierdzona" ? "check" : "x")}${a.status === "zatwierdzona" ? "Wykonano" : "Odrzucono"} ${esc(a.decyzja)}</span>
           ${AGENT_URL ? "" : `<button class="btn btn-ghost" data-undo="${a.id}" data-testid="undo-btn">Cofnij</button>`}`}
      </div></li>`;
  return `<section class="panel" id="akcje" aria-labelledby="h-akcje" data-testid="pending-actions">
    <div class="panel-head"><h2 id="h-akcje">Akcje do zatwierdzenia</h2><span class="sub">Asystent niczego nie zmienia bez Twojej decyzji.</span></div>
    ${all.length ? `<ul class="actions">${[...open, ...done].map(item).join("")}</ul>` : `<p class="empty">Twoja rola nie ma narzędzi, które wymagają zatwierdzenia.</p>`}
  </section>`;
}

function renderBlad() {
  return `<section class="panel" data-testid="load-error" role="alert"><p class="empty">Nie udało się wczytać danych: ${esc(state.blad)}.</p>
    <div class="detail-foot"><button class="btn btn-primary" data-retry data-testid="retry-btn">Spróbuj ponownie</button></div></section>`;
}

function renderModule(k) {
  const m = MODULES[k];
  if (AGENT_URL && state.blad) return renderBlad();
  if (state.szczegoly !== null) return renderDetail(k, state.szczegoly);
  return `<header class="view-head"><h1>${esc(m.nazwa)}</h1><p class="sub">${m.tools.map((t) => TOOLS[t].opis).join(" · ")}</p></header>
    <section class="panel">${table(k)}</section>`;
}

function renderDetail(k, i) {
  const m = MODULES[k];
  const row = AGENT_URL ? znajdzWiersz(m, i) ?? {} : DATA[m.tabela][i];
  const idf = esc(row[m.kolumny[0].key] ?? i);
  const ask = m.tools.some((t) => dziala(state.rola, t))
    ? `<div class="detail-foot"><button class="btn" data-ask="Opowiedz o wpisie ${idf} (${esc(m.nazwa)})" data-testid="ask-about">${icon("spark")}Zapytaj asystenta o ten wpis</button></div>`
    : `<p class="sub" data-testid="ask-unavailable">Asystent nie ma jeszcze narzędzia do tego modułu.</p>`;
  const head = `<header class="view-head"><button class="btn btn-ghost" data-back data-testid="back-btn">${icon("back")}Wróć do listy</button>
      <h1>${esc(m.nazwa)}: ${idf}</h1></header>`;
  if (AGENT_URL) {
    const w = state.wpis;
    if (!w || w.status === "ladowanie") return `${head}<section class="panel" data-testid="detail"><p class="empty" data-testid="loading">Ładowanie wpisu…</p></section>`;
    if (w.status === "blad") return `${head}<section class="panel" data-testid="detail"><p class="empty" role="alert">Nie udało się wczytać wpisu: ${esc(w.msg)}.</p></section>`;
    // Pola ukryte przez serwer (ukryte: klucz -> narzędzie odkrywające) też dostają maskę i „Pokaż”.
    const wrazliwe = Object.fromEntries([
      ...Object.entries(w.ukryte ?? {}).map(([key, t]) => [key, { key, label: key, wrazliwe: true, ujawnij: t }]),
      ...m.kolumny.filter((c) => c.wrazliwe).map((c) => [c.key, c])]);
    const pola = Object.entries(w.wpis).map(([key, v]) => {
      const col = wrazliwe[key];
      const dd = col ? cell(col, w.wpis, i, m.tabela) : esc(v ?? "—");
      return `<div><dt>${esc(col ? col.label : key)}</dt><dd>${dd}</dd></div>`;
    }).join("");
    return `${head}<section class="panel" data-testid="detail"><dl class="fields">${pola}</dl>${ask}</section>`;
  }
  const extra = row.description ? `<div class="desc"><h3>Opis</h3><p>${esc(row.description)}</p></div>` : "";
  return `${head}
    <section class="panel" data-testid="detail">
      <dl class="fields">${m.kolumny.map((c) => `<div><dt>${esc(c.label)}</dt><dd>${cell(c, row, i, m.tabela)}</dd></div>`).join("")}</dl>
      ${extra}
      ${ask}
    </section>`;
}

function renderMain() {
  if (!state.ladowanie && !moduly().includes(state.widok)) state.widok = "pulpit";
  $("#main").innerHTML = state.widok === "pulpit" ? renderPulpit() : state.ladowanie && !state.moduly ? `<p class="empty" data-testid="loading">Ładowanie danych…</p>` : renderModule(state.widok);
}

// ---------- czat ----------
function greeting() {
  const n = ROLES[state.rola].nazwa.toLowerCase();
  return { kto: "asystent", status: "ok", tool: null, text: `Dzień dobry. Pracuję z uprawnieniami roli „${n}”. Akcje, które coś zmieniają, trafią do zatwierdzenia.` };
}
const chat = () => (state.czat[state.rola] ??= [greeting()]);

function msgHtml(m) {
  if (m.kto === "ja") return `<li class="msg msg-me" data-testid="chat-msg-user"><p>${esc(m.text)}</p></li>`;
  const label = { odmowa: ["ban", "Odmowa"], do_zatwierdzenia: ["clock", "Czeka na zatwierdzenie"], ok: ["tool", "Użyto narzędzia"], brak: [null, ""], blad: ["alert", "Błąd"] }[m.status];
  const head = m.tool || m.status === "blad" ? `<p class="msg-head">${label[0] ? icon(label[0]) : ""}<span class="msg-label">${label[1]}</span>${m.tool ? `<code data-testid="chat-tool">${esc(m.tool)}</code>` : ""}</p>` : "";
  const a = m.action && state.akcje.find((x) => x.id === m.action.id);
  const act = a
    ? a.status === "oczekuje"
      ? `<div class="msg-actions"><button class="btn btn-primary btn-sm" data-approve="${a.id}">${esc(a.czasownik)}</button><button class="btn btn-sm" data-reject="${a.id}">Odrzuć</button></div>`
      : `<p class="msg-decided">${a.status === "zatwierdzona" ? "Wykonano" : "Odrzucono"} o ${esc(a.decyzja)}</p>`
    : "";
  return `<li class="msg msg-bot msg-${m.status}" data-testid="chat-msg-agent" data-status="${m.status}">${head}<div class="msg-body">${md(m.text)}</div>${act}</li>`;
}

function renderChat() {
  const list = chat();
  $("#chat-log").innerHTML = list.map(msgHtml).join("") +
    (state.pisze ? `<li class="msg msg-bot msg-typing" data-testid="chat-typing"><p>Asystent sprawdza uprawnienia i dane…</p></li>` : "");
  $("#chat-log").scrollTop = $("#chat-log").scrollHeight;
  $("#quick").innerHTML = ["Jaki przepis dotyczy przekroczenia prędkości?", ...(QUICK[state.rola] ?? [])].filter((q) => pytanieDziala(state.rola, q))
    .map((q) => `<button class="chip" data-quick="${esc(q)}" data-testid="quick-action">${esc(q)}</button>`).join("");
  $("#chat-send").disabled = state.pisze;
}

async function send(text) {
  text = text.trim();
  if (!text || state.pisze) return;
  const rola = state.rola;
  const log = chat();
  log.push({ kto: "ja", text });
  state.pisze = true;
  renderChat();
  try {
    const r = await ask(rola, text, log.slice(-10));
    if (r.action) {
      // mock: ta sama akcja po narzędziu; prawdziwe API: po id
      const dup = state.akcje.find((a) => (AGENT_URL ? a.id === r.action.id : a.tool === r.action.tool) && a.status === "oczekuje");
      if (dup) r.action = dup; // ta sama akcja już czeka: nie dubluj
      else state.akcje.unshift({ ...r.action, status: "oczekuje" });
    }
    (state.czat[rola] ??= []).push({ kto: "asystent", ...r });
  } catch (e) {
    (state.czat[rola] ??= []).push({ kto: "asystent", status: "blad", tool: null, text: `Nie udało się połączyć z asystentem (${e.message}). Spróbuj ponownie za chwilę.` });
  }
  state.pisze = false;
  render();
}

// ---------- komunikaty ----------
function toast(text) {
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = text;
  $("#toasts").append(el);
  while ($("#toasts").children.length > 2) $("#toasts").firstChild.remove();
  setTimeout(() => el.remove(), 3200);
}

async function decide(id, status) {
  const a = state.akcje.find((x) => x.id === +id);
  if (AGENT_URL) {
    const rola = state.rola;
    let r;
    try {
      r = await decideAction(a.id, rola, status === "zatwierdzona");
    } catch (e) {
      return toast(`Nie udało się przekazać decyzji (${e.message})`);
    }
    (state.czat[rola] ??= []).push({ kto: "asystent", ...r });
    if (r.status === "blad" || r.status === "odmowa") {
      toast(r.text);
      return render();
    }
    if (r.action && !state.akcje.some((x) => x.id === r.action.id)) state.akcje.unshift({ ...r.action, status: "oczekuje" });
  }
  a.status = status;
  a.decyzja = now();
  state.dziennik.push({ czas: a.decyzja, rola: state.rola, typ: status, tool: a.tool, opis: a.opis });
  toast(status === "zatwierdzona" ? `Wykonano: ${a.opis}` : `Odrzucono: ${a.opis}`);
  render();
}

function render() {
  renderTop();
  renderNav();
  renderMain();
  renderChat();
}

// ---------- zdarzenia ----------
document.addEventListener("click", (e) => {
  const t = e.target.closest("button, a");
  if (!t) return;
  const d = t.dataset;
  if (d.nav) { e.preventDefault(); state.widok = d.nav; state.szczegoly = null; render(); $("#main").focus(); document.body.classList.remove("chat-open"); }
  else if (d.open) { const p = d.open.indexOf(":"), k = d.open.slice(0, p), i = d.open.slice(p + 1); state.widok = k; state.szczegoly = AGENT_URL ? i : +i; if (AGENT_URL) otworzWpis(k, i); else render(); $("#main").focus(); }
  else if ("retry" in d) zaladuj();
  else if ("back" in d) { state.szczegoly = null; render(); }
  else if (d.reveal && AGENT_URL) ujawnij(d.reveal);
  else if (d.reveal) { state.odkryte.add(d.reveal); state.dziennik.push({ czas: now(), rola: state.rola, typ: "odkrycie", pole: d.reveal }); toast("Odkrycie danych zapisano w dzienniku"); render(); }
  else if (d.approve) decide(d.approve, "zatwierdzona");
  else if (d.reject) decide(d.reject, "odrzucona");
  else if (d.undo) { const a = state.akcje.find((x) => x.id === +d.undo); a.status = "oczekuje"; toast("Cofnięto decyzję"); render(); }
  else if (d.quick) send(d.quick);
  else if (d.ask) { $("#chat-input").value = d.ask; $("#chat-input").focus(); document.body.classList.add("chat-open"); }
  else if (t.id === "chat-toggle") document.body.classList.toggle("chat-open");
});

$("#role-switcher").addEventListener("change", (e) => {
  state.rola = e.target.value;
  localStorage.setItem("rola", state.rola);
  state.widok = "pulpit";
  state.szczegoly = null;
  state.odkryte.clear();
  state.wartosci = {};
  state.wpis = null;
  render();
  zaladuj();
  toast(`Przełączono na rolę: ${ROLES[state.rola].nazwa}`);
});

$("#chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const i = $("#chat-input");
  send(i.value);
  i.value = "";
});
$("#chat-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#chat-form").requestSubmit(); }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && state.szczegoly !== null) { state.szczegoly = null; render(); }
});

const tick = () => ($("#clock").textContent = new Date().toLocaleTimeString("pl-PL"));
tick();
setInterval(tick, 1000);

window.__portal = state; // podgląd stanu w testach e2e
render();
zaladuj();
