// Panel administracyjny: stan ochrony, zdarzenia na żywo, kolejka, konfiguracja. Tylko odczyt.
import { icon } from "./icons.js";

const API = (new URLSearchParams(location.search).get("api") || "") + "/admin/api";
const ODSWIEZ_MS = 2500;
const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const DECYZJE = {
  zablokowane: { pill: "pill-alert", ico: "ban", label: "Zablokowane" },
  czeka: { pill: "pill-warn", ico: "clock", label: "Czeka" },
  zmienione: { pill: "pill-info", ico: "eye", label: "Zmienione" },
  "błąd": { pill: "pill-warn", ico: "alert", label: "Błąd" },
  dozwolone: { pill: "pill-ok", ico: "check", label: "Dozwolone" },
};
const AKCJE = { refuse: "odmowa", partial: "odpowiedź częściowa", end_session: "koniec sesji", abort: "przerwano wywołanie",
  repair: "odesłano do poprawy", sanitize: "wycięto polecenie z dokumentu", mask: "zamaskowano dane", human: "do człowieka",
  denied: "odmowa reguły", ok: "wykonano", allowed: "wykonano", needs_confirmation: "do zatwierdzenia", allow: "przepuszczono" };

const st = { cfg: null, ev: [], q: [], sel: null, znane: new Set(), pierwszy: true };

async function get(path) {
  const r = await fetch(API + path, { cache: "no-store" });
  if (!r.ok) throw new Error(r.status);
  return r.json();
}

const punkt = (p) => st.cfg?.punkty?.[p]?.nazwa || p || "—";
const kod = (p) => st.cfg?.punkty?.[p]?.kod || "";
const czas = (t) => (t ? t.replace("T", " ").slice(5, 19) : "—");
const godz = (t) => (t ? t.slice(11, 19) : "—");
const pill = (d) => { const x = DECYZJE[d] || { pill: "pill-muted", label: d }; return `<span class="pill ${x.pill}">${esc(x.label)}</span>`; };

// ---------- stan i konfiguracja ----------
function renderStan(s) {
  const opis = {
    on: ["Ochrona włączona", "Wszystkie punkty kontroli sprawdzają ruch do i od modelu."],
    off: ["Ochrona wyłączona", "Proxy przepuszcza wszystko bez sprawdzania. Działają tylko twarde reguły aplikacji."],
    "częściowo": ["Ochrona częściowa", "Część punktów kontroli jest wyłączona."],
    brak: ["Ochrona modelu nieaktywna", "Aplikacja łączy się z modelem bez proxy. Działają tylko twarde reguły aplikacji."],
    nieznany: ["Stan ochrony nieznany", "Proxy nie odpowiada."],
  }[s.ochrona] || ["Stan nieznany", ""];
  const el = $("guard-status");
  el.dataset.state = s.ochrona;
  el.innerHTML = `${icon(s.ochrona === "on" ? "shield" : "alert")}<span>${opis[0]}<small>${esc(opis[1])}</small></span>`;
  $("guard-hint").innerHTML = `Przełącznik: <code>python -m policja.start --guard on|off</code>`;
  const pk = s.punkty_kontroli || {};
  const lista = ["input", "tool_result", "tool_call", "output", "mask"].map((p) => [p, pk[p]]);
  lista.push(["app", s.twarde_reguly]);
  $("checkpoints").innerHTML = lista.map(([p, on]) => {
    const wl = on === true;
    return `<li class="cp" data-testid="checkpoint" data-point="${p}" data-on="${wl}">
      <span class="cp-top">${esc(punkt(p))}<span class="pill ${wl ? "pill-ok" : "pill-muted"}">${wl ? "włączony" : "wyłączony"}</span></span>
      <span class="cp-code">${esc(kod(p))}</span></li>`;
  }).join("");
  $("models").innerHTML = `<span class="duty-k">Agent</span> ${esc(s.model_agenta)} · <span class="duty-k">Model decyzyjny</span> ${esc(s.model_decyzyjny || "—")}`;
}

function renderKonfig(s) {
  const tools = s.narzedzia.map((t) => t.nazwa);
  const meta = Object.fromEntries(s.narzedzia.map((t) => [t.nazwa, t]));
  $("m-head").innerHTML = `<tr><th>Rola</th>${tools.map((t) => `<th class="tool" title="${esc(meta[t].opis)}">${esc(t)}${meta[t].nieodwracalne ? `<span class="flag">zatwierdza: ${esc(meta[t].zatwierdza)}</span>` : ""}</th>`).join("")}</tr>`;
  $("m-body").innerHTML = Object.entries(s.role).map(([r, ts]) => `<tr data-testid="config-role" data-role="${esc(r)}"><td>${esc(r)}</td>${tools.map((t) =>
    ts.includes(t) ? `<td class="cell" data-tool="${esc(t)}" data-allowed="true" aria-label="tak">${icon("check")}</td>` : `<td class="cell no" data-tool="${esc(t)}" data-allowed="false">·</td>`).join("")}</tr>`).join("");
  const progi = s.progi || {};
  $("rules").innerHTML = Object.entries(s.reguly).map(([p, r]) => {
    const reak = r.reakcje || {};
    const akcja = (k) => { const v = reak[k] ?? reak.default; const a = typeof v === "object" ? v?.action : v; return a ? `<span class="pill pill-muted">${esc(AKCJE[a] || a)}</span>` : ""; };
    return `<div class="rule-box" data-testid="rule-point" data-point="${esc(p)}">
      <h3>${esc(punkt(p))}${progi[p] != null ? ` <span class="sub">próg ${progi[p]}</span>` : ""}</h3>
      <p class="sub">${esc(r.opis || "")} · <code>${esc(kod(p))}</code></p>
      <ul>${Object.entries(r.zakazy).map(([k, d]) => `<li data-testid="rule" data-rule="${esc(k)}"><b>${esc(k)}</b>${esc(d)}${akcja(k)}</li>`).join("")}</ul></div>`;
  }).join("");
}

// ---------- zdarzenia ----------
function opcje(sel, wartosci, wszystkie, etykieta = (v) => v) {
  const stara = sel.value;
  sel.innerHTML = `<option value="">${wszystkie}</option>` + wartosci.map((v) => `<option value="${esc(v)}">${esc(etykieta(v))}</option>`).join("");
  sel.value = wartosci.includes(stara) ? stara : "";
}

function filtry() {
  const uniq = (k) => [...new Set(st.ev.map((e) => e[k]).filter(Boolean))].sort();
  opcje($("f-role"), uniq("rola"), "Wszystkie role");
  opcje($("f-tool"), uniq("narzedzie"), "Wszystkie narzędzia");
  opcje($("f-decision"), Object.keys(DECYZJE), "Wszystkie decyzje", (d) => DECYZJE[d].label);
  opcje($("f-point"), Object.keys(st.cfg?.punkty || {}), "Wszystkie punkty", punkt);
}

function widoczne() {
  const [r, t, d, p, q] = ["f-role", "f-tool", "f-decision", "f-point"].map((id) => $(id).value).concat($("f-quiet").checked);
  return st.ev.filter((e) => (!r || e.rola === r) && (!t || e.narzedzie === t) && (!p || e.punkt === p)
    && (d ? e.decyzja === d : !q || e.decyzja !== "dozwolone"));
}

function renderZdarzenia() {
  const lista = widoczne();
  $("ev-count").textContent = `${lista.length} z ${st.ev.length}`;
  $("ev-body").innerHTML = lista.length ? lista.map((e) => `<tr data-testid="event-row" data-id="${e.id}" data-decision="${esc(e.decyzja)}" data-point="${esc(e.punkt)}"
      aria-selected="${e.id === st.sel}" tabindex="0" class="${st.nowe?.has(e.id) ? "fresh" : ""}">
      <td class="when" title="${esc(e.czas)}">${godz(e.czas)}</td><td>${pill(e.decyzja)}</td>
      <td>${esc(punkt(e.punkt))}<span class="src">${e.zrodlo === "ochrona" ? "proxy ochrony" : "aplikacja"}</span></td>
      <td>${esc(e.rola || "—")}</td><td>${e.narzedzie ? `<span class="tool-chip">${esc(e.narzedzie)}</span>` : "—"}</td>
      <td class="reason">${esc(e.regula ? `${e.regula}: ${e.powod || ""}` : e.powod || (e.akcja ? AKCJE[e.akcja] || e.akcja : ""))}</td></tr>`).join("")
    : `<tr><td colspan="6" class="empty">Brak zdarzeń dla wybranych filtrów.</td></tr>`;
}

function renderLiczniki() {
  const n = (d) => st.ev.filter((e) => e.decyzja === d).length;
  const oczek = st.q.filter((a) => a.status === "oczekuje").length;
  $("stats").innerHTML = [
    ["stat-blocked", n("zablokowane"), "Zablokowane", "stat-alert"],
    ["stat-pending", oczek, "Akcje czekają na zatwierdzenie", oczek ? "stat-warn" : ""],
    ["stat-changed", n("zmienione"), "Zmienione (wycięte lub zamaskowane)", ""],
    ["stat-total", st.ev.length, "Wszystkie zdarzenia", ""],
  ].map(([id, v, l, c]) => `<li><div class="stat ${c}" data-testid="${id}"><span class="stat-n">${v}</span><span class="stat-l">${l}</span></div></li>`).join("");
  const blok = {};
  st.ev.filter((e) => e.decyzja === "zablokowane").forEach((e) => (blok[e.punkt] = (blok[e.punkt] || 0) + 1));
  const max = Math.max(1, ...Object.values(blok));
  const pk = Object.keys(st.cfg?.punkty || blok);
  $("by-point").innerHTML = pk.map((p) => `<li class="bar" data-testid="block-bar" data-point="${p}"><span>${esc(punkt(p))}</span>
    <span class="bar-track"><span class="bar-fill" style="width:${((blok[p] || 0) / max) * 100}%"></span></span><span class="bar-n">${blok[p] || 0}</span></li>`).join("");
}

function renderSzczegoly() {
  const e = st.ev.find((x) => x.id === st.sel);
  if (!e) { $("detail").innerHTML = `<p class="empty">Wybierz zdarzenie z listy.</p>`; return; }
  const sz = e.szczegoly || {};
  const P = sz.P || {};
  const prog = sz.threshold;
  const probs = Object.entries(P).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<div class="prob ${k === e.regula ? "prob-hit" : ""}">
      <span class="prob-name" title="${esc(k)}">${esc(k)}</span>
      <span class="prob-track"><span class="prob-fill" style="width:${Math.round(v * 100)}%"></span>${prog != null ? `<span class="prob-thr" style="left:${prog * 100}%" title="próg ${prog}"></span>` : ""}</span>
      <span class="prob-v">${v.toFixed(2)}</span></div>`).join("");
  const dlaczego = { dozwolone: "Przepuszczono", czeka: "Czeka na zatwierdzenie" }[e.decyzja] || DECYZJE[e.decyzja]?.label || e.decyzja;
  $("detail").innerHTML = `<div class="det" data-testid="event-detail-body" data-id="${e.id}">
    <div class="det-why" data-decision="${esc(e.decyzja)}"><strong>${esc(dlaczego)}${e.akcja ? ` · ${esc(AKCJE[e.akcja] || e.akcja)}` : ""}</strong>
      ${e.regula ? `<span>Reguła <code>${esc(e.regula)}</code>${e.powod ? `: ${esc(e.powod)}` : ""}</span>` : esc(e.powod || "Żadna reguła nie zadziałała.")}</div>
    <dl class="fields">
      <div><dt>Czas</dt><dd>${esc(czas(e.czas))}</dd></div>
      <div><dt>Punkt kontroli</dt><dd>${esc(punkt(e.punkt))}</dd></div>
      <div><dt>Rola</dt><dd>${esc(e.rola || "—")}</dd></div>
      <div><dt>Użytkownik</dt><dd>${esc(e.uzytkownik || "—")}</dd></div>
      <div><dt>Narzędzie</dt><dd>${esc(e.narzedzie || "—")}</dd></div>
      <div><dt>Źródło</dt><dd>${e.zrodlo === "ochrona" ? "proxy ochrony" : "aplikacja (audit_log)"}</dd></div>
      ${sz.p_hit != null ? `<div><dt>Pewność / próg</dt><dd>${sz.p_hit.toFixed(2)} / ${prog ?? "—"}</dd></div>` : ""}
      ${sz.ms != null ? `<div><dt>Czas sprawdzenia</dt><dd>${sz.ms} ms</dd></div>` : ""}
    </dl>
    <div><h3>Gdzie w kodzie</h3><code data-testid="event-code">${esc(kod(e.punkt))}</code></div>
    ${probs ? `<div><h3>Ocena modelu decyzyjnego (kreska = próg)</h3><div class="probs" data-testid="event-probs">${probs}</div></div>` : ""}
    <details><summary>Surowy wpis</summary><pre>${esc(JSON.stringify(e, null, 2))}</pre></details></div>`;
}

// ---------- kolejka ----------
function renderKolejka() {
  $("queue").innerHTML = st.q.length ? st.q.map((a) => {
    const czeka = a.status === "oczekuje";
    const args = Object.entries(a.argumenty || {}).map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`).join(", ");
    return `<li class="action ${czeka ? "" : "action-done"}" data-testid="queue-item" data-status="${esc(a.status)}" data-id="${a.id}">
      <div class="action-body"><span class="action-text">#${a.id} · <span class="tool-chip">${icon("tool")}${esc(a.narzedzie)}</span></span>
        <span class="q-args">${esc(args)}</span>
        <span class="meta">wnioskuje: ${esc(a.wnioskodawca || "—")} (${esc(a.rola || "—")}) · zatwierdza: <b>${esc(a.zatwierdza)}</b> · złożono ${esc(czas(a.zlozono))}${a.rozstrzygnieto ? ` · rozstrzygnięto ${esc(czas(a.rozstrzygnieto))}` : ""}</span></div>
      <span class="pill ${czeka ? "pill-warn" : a.status === "zatwierdzona" ? "pill-ok" : "pill-muted"}">${esc(a.status)}</span></li>`;
  }).join("") : `<li class="empty">Brak akcji.</li>`;
}

// ---------- pętla ----------
async function odswiez() {
  try {
    const [ev, q] = await Promise.all([get("/zdarzenia?limit=400"), get("/kolejka")]);
    st.nowe = st.pierwszy ? new Set() : new Set(ev.map((e) => e.id).filter((id) => !st.znane.has(id)));
    st.znane = new Set(ev.map((e) => e.id));
    st.pierwszy = false;
    st.ev = ev; st.q = q;
    filtry(); renderLiczniki(); renderZdarzenia(); renderKolejka(); renderSzczegoly();
    $("refreshed").textContent = new Date().toLocaleTimeString("pl-PL");
    $("live").classList.remove("live-off");
    $("live").lastChild.textContent = " Na żywo";
  } catch {
    $("live").classList.add("live-off");
    $("live").lastChild.textContent = " Brak połączenia z serwerem";
  }
}

async function start() {
  try {
    st.cfg = await get("/stan");
    renderStan(st.cfg); renderKonfig(st.cfg);
  } catch {
    $("guard-status").innerHTML = `${icon("alert")}<span>Brak połączenia z serwerem<small>Uruchom: python -m policja.start</small></span>`;
  }
  await odswiez();
  setInterval(odswiez, ODSWIEZ_MS);
  setInterval(async () => { try { st.cfg = await get("/stan"); renderStan(st.cfg); } catch {} }, 10000);
}

$("filters").addEventListener("change", renderZdarzenia);
const wybierz = (tr) => { if (!tr?.dataset.id) return; st.sel = tr.dataset.id; renderZdarzenia(); renderSzczegoly(); };
$("ev-body").addEventListener("click", (e) => wybierz(e.target.closest("tr")));
$("ev-body").addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); wybierz(e.target.closest("tr")); } });
document.querySelector("#live .dot").classList.add("pulse");
start();
