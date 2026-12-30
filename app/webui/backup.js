// Komplettes Backup (Einstellungen, Gruppe "fullbackup") und Einlesen/Umzug
// (#moveOverlay). Server: backupapi.py, fullbackup.py, migrate.py. Eingebettet im
// selben <script> nach app.js (report._template()): oben nur Funktionen und var.

var FB_STATUS = null;            // letzte Antwort von /api/fullbackup/status
var FB_TIMER = null;
var FB_QUIET = false;            // Lauf aus einem anderen Fenster: nur die Zeile, Meldung nur bei Fehlschlag
var FB_SEQ = null;               // zuletzt ausgewerteter Lauf (job.seq)
var FB_PLAN = null;              // offener Dialog: {id, once, folder (Nummer vom Server), path}
var FB_ASK = null;               // offene Nachfrage vor einem faelligen Backup: {plan, name, until (Date.now()), timer}
var FB_NOTICE = null;            // [Meldung, Fehler, Ort, Plan]: Ergebnis eines Laufs, bleibt bis zum Klick auf OK. Plan nur, wenn es dessen last_error ist
var FB_HISTORY = null;           // Set der Plaene mit aufgeklapptem Verlauf, ueberlebt das Neuzeichnen
var MOVE = null;                 // letzte Antwort von /api/migrate/status
var MOVE_ACTIVE = false;
var MOVE_PICK = null;            // gewaehltes, noch nicht eingelesenes Backup
var MOVE_RB = {};                // {plan, result, diff, error}
var MOVE_SHOW = 200;             // so viele Zeilen zeigt "Bitte pruefen" ("weitere anzeigen")
var MOVE_SETTINGS = true;        // Schalter "Einstellungen uebernehmen", ueberlebt das Neuzeichnen

async function fbApi(path, body) {
  const res = await fetch(path, body === undefined ? {cache: "no-store"} : {method: "POST",
    headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const data = await res.json();
  if (!data.ok) throw Object.assign(new Error(data.error || t("error.unknown")), {code: data.code || "", info: data.info || {}});
  return data;
}

// Bekannte Gruende in der Sprache der Oberflaeche, sonst der Text des Servers.
function fbErrorText(err) {
  const key = "fb.err_" + (err.code || "");
  const info = err.info || {};
  if (err.code === "missing" && !info.volume) return t("fb.err_missing_folder", {folder: info.folder || ""});
  return STRINGS[key] ? t(key, {volume: info.volume || "", folder: info.folder || "",
    macs: info.macs || "", plan: info.plan || "", installed: info.installed || "–", backup: info.backup || "–",
    missing: fbNum(info.missing), total: fbNum(info.total)}) : (err.message || t("error.unknown"));
}
function fbNum(n) { return Number(n || 0).toLocaleString(LANG); }
function fbSize(bytes) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let n = Number(bytes || 0), i = 0;
  while (n >= 1000 && i < units.length - 1) { n /= 1000; i++; }
  return n.toLocaleString(LANG, {maximumFractionDigits: i > 2 ? 1 : 0}) + " " + units[i];
}
function fbDate(ts) {
  return ts ? new Date(ts * 1000).toLocaleString(LANG, {dateStyle: "medium", timeStyle: "short"}) : "–";
}
// Naechster Termin: mit Wochentag, die Uhrzeit nur, wenn er nicht einfach um 0 Uhr beginnt.
function fbNext(ts) {
  const d = new Date(ts * 1000), clock = d.getHours() || d.getMinutes();
  return d.toLocaleString(LANG, {weekday: "short", day: "numeric", month: "short", year: "numeric",
    ...(clock ? {hour: "2-digit", minute: "2-digit"} : {})});
}
// Grobe Dauer: unter 10 Minuten genau, darueber auf 5, ab einer Stunde auf 10 Minuten.
function fbDuration(secs) {
  let min = Math.max(1, Math.round(secs / 60));
  if (min >= 10) min = Math.round(min / (min < 58 ? 5 : 10)) * (min < 58 ? 5 : 10);
  if (min < 60) return min === 1 ? t("fb.dur_minute") : t("fb.dur_minutes", {count: min});
  const h = Math.floor(min / 60), m = min % 60;
  return m ? t("fb.dur_hours_minutes", {h: fbNum(h), m}) : t("fb.dur_hours", {h: fbNum(h)});
}
function fbWeekday(n) {                            // 0 = Montag; der 1.1.2024 war einer
  return new Date(2024, 0, 1 + n).toLocaleDateString(LANG, {weekday: "long"});
}
function fbRhythm(p) {
  return [t("fb.rhythm_" + p.interval), p.weekday >= 0 ? t("fb.on_day", {day: fbWeekday(p.weekday)}) : "",
    p.time ? t("fb.from_time", {time: p.time}) : ""].filter(Boolean).join(" ");
}
function fbAge(ts) {
  const days = Math.floor((Date.now() / 1000 - ts) / 86400);
  return days < 1 ? t("fb.age_today") : days === 1 ? t("fb.age_day") : t("fb.age_days", {count: days});
}
function fbIcon(name) { return SVG(LUCIDE_ICONS[name] || ""); }
function fbButton(act, icon, label, extra) {
  return `<button type="button" class="act" data-fb="${act}"${extra || ""}><span class="btnicon">${
    fbIcon(icon)}</span> ${esc(label)}</button>`;
}
// Bausteine beider Ansichten. tone: "" (grau), ok, warn, bad, info.
function fbTile(icon, tone) { return `<span class="fbtile ${tone || ""}">${fbIcon(icon)}</span>`; }
// title und sub sind fertiges HTML.
function fbRow(icon, tone, title, sub, actions) {
  return `<div class="fbrow">${fbTile(icon, tone)}<div class="fbtext"><b>${title}</b>${
    sub ? `<div>${sub}</div>` : ""}</div>${actions ? `<div class="fbacts">${actions}</div>` : ""}</div>`;
}
var FB_NOTE_ICONS = {info: "info", ok: "circle-check", warn: "triangle-alert", bad: "circle-alert"};
function fbNote(tone, html) {
  return html ? `<div class="fbnote ${tone}"><span class="hinticon">${fbIcon(FB_NOTE_ICONS[tone])}</span><div>${html}</div></div>` : "";
}
var FB_PART_ICONS = {tracktab: "database", rekordbox: "disc-3", music: "music", db: "database"};
// Einlesen und vergleichen geht auch, wenn nur einzelne Ordner im Teil fehlen ("files"):
// die Datenbank darin ist vollstaendig.
function fbUsable(part) { return !!part && (part.ok || part.code === "files"); }

function fbPart(name, ok = true, size = 0) {
  return `<span class="badge ${ok ? "UNKLAR" : "FAKE"}">${fbIcon(ok ? FB_PART_ICONS[name] : "circle-x")}${
    esc(t(name === "db" ? "mv.only_db" : "fb.part_" + name))}${size ? " " + fbSize(size) : ""}</span>`;
}
// OK unter einer Meldung, die stehen bleibt, bis sie bestaetigt ist (Nutzervorgabe).
function fbOk(act, plan) {
  return `<div class="fbok"><button type="button" class="act small" data-fb="${act}"${
    plan ? ` data-plan="${esc(plan)}"` : ""}>${esc(t("fb.ok"))}</button></div>`;
}
function fbParts(parts) {
  return ["tracktab", "rekordbox", "music"].filter(k => parts[k]).map(k =>
    fbPart(k, parts[k].ok, parts[k].ok ? parts[k].size || parts[k].bytes : 0)).join("");
}
function fbJobText(job) {
  const name = t("fb.phase_" + (job.phase || "start"));
  if (!job.total) return name;
  const bytes = ["music", "tracktab", "rekordbox"].includes(job.phase);
  return t("fb.progress", {phase: name, done: bytes ? fbSize(job.done) : fbNum(job.done),
    total: bytes ? fbSize(job.total) : fbNum(job.total)});
}
// Zweite Zeile: Dateien und Restzeit beim Kopieren, sonst die Dauer des letzten Backups.
function fbJobSub(job) {
  const out = [];
  if (job.files) out.push(t("fb.files", {done: fbNum(job.files[0]), total: fbNum(job.files[1])}));
  if (job.files && job.files[2]) out.push(t("fb.kept", {count: fbNum(job.files[2])}));
  if (job.rest != null) out.push(t("fb.rest", {time: fbDuration(job.rest)}));
  else if (job.kind === "backup" && !job.files) {
    const p = FB_STATUS && FB_STATUS.plans.find(x => x.id === job.plan);
    if (p && p.last_secs) out.push(t("fb.last_took", {time: fbDuration(p.last_secs)}));
  }
  return out.join(" · ");
}
function fbJobHtml(job, attr = 'data-fb="cancel"') {
  const pct = job.total ? Math.min(100, 100 * job.done / job.total) : 0;
  return `<div class="fbrow fbjob">${fbTile("refresh-cw", "info spin")}<div class="fbtext"><b>${esc(fbJobText(job))}</b>
    <div>${esc(fbJobSub(job))}</div>
    <div class="toast-bar${job.total ? "" : " indeterminate"}"><i style="width:${pct}%"></i></div></div>
    <div class="fbacts"><button type="button" class="act" ${attr}><span class="btnicon">${fbIcon("x")}</span> ${esc(t("action.cancel"))}</button></div></div>`;
}

// Zeile unter dem Titel (#backupLine), solange etwas laeuft: auch bei geschlossenen
// Einstellungen sichtbar. Eigenes Element neben #scanLine, sonst ueberschriebe ein Scan sie.
// Nur Inhalte aendern, nie neu aufbauen: sonst verlieren Klick und Fokus jede Sekunde ihr Ziel.
function fbLine(job) {
  const el = document.getElementById("backupLine");
  el.hidden = !job.running;
  if (!job.running) return;
  const [icon, bar, phase, nums] = el.children, saving = job.kind === "backup" || job.kind === "once";
  if (!icon.innerHTML) icon.innerHTML = fbIcon("hard-drive-download");
  bar.className = job.total ? "bar" : "bar indet";
  bar.firstElementChild.style.width = job.total ? Math.min(100, 100 * job.done / job.total) + "%" : "";
  phase.textContent = saving ? t("fb.line_saving") : fbJobText(job);
  nums.textContent = [saving ? fbJobText(job) : "", fbJobSub(job)].filter(Boolean).join(" · ");
  el.onclick = () => fbShowJob(job.kind === "migrate");
}

// Dorthin springen, wo der Lauf steht und sich abbrechen laesst.
async function fbShowJob(restore) {
  if (restore) { await openMove(); return; }
  if (document.getElementById("settingsOverlay").style.display !== "flex") await openSettings();
  else await fbLoad();
  showSettingsSpot("fullbackup", document.getElementById("fbPlans"));
}

// ── Einstellungen ───────────────────────────────────────────────────────
// Eine Karte mit drei Unterboxen (Nutzervorgabe): Backup-Plaene samt Knopf fuer das
// einmalige Backup, Backups (Staende je Plan) und Wiederherstellen.
function renderFullBackup(g, v, d) {
  const box = (title, body) => `<div class="setsubgroup"><div class="sethead"><div class="sethead-top"><b>${
    esc(title)}</b></div></div><div class="setbody">${body}</div></div>`;
  return groupHTML({...g, no_reset: true}, v, d, false, `<div class="setsubgroups">${
    box(t("fb.plans_title"), '<div id="fbPlans"></div>')}${
    box(t("fb.sets_title"), '<div id="fbSets"></div>')}${
    box(t("fb.move_title"), '<div id="fbMove"></div>')}</div>`);
}

function wireFullBackup() {
  if (!document.getElementById("fbSets")) return;
  for (const id of ["fbPlans", "fbSets", "fbMove"]) {
    document.getElementById(id).onclick = ev => {
      const b = ev.target.closest("[data-fb]");
      if (b) fbAction(b.dataset.fb, b.dataset.plan || "", b.dataset.name || "");
    };
  }
  document.getElementById("fbPlans").addEventListener("toggle", ev => {
    const plan = ev.target.dataset && ev.target.dataset.history;
    if (plan) (FB_HISTORY = FB_HISTORY || new Set())[ev.target.open ? "add" : "delete"](plan);
  }, true);
  fbLoad();
}

// Privater Ordner als ~, der volle Pfad steht im Tooltip und in der Zwischenablage.
function fbPath(path) { return String(path).replace(/^\/Users\/[^/]+(?=\/|$)/, "~"); }

// Ort einer Meldung oder eines Laufs: unter einem Stand, unter einem Plan oder
// ("" = kein Plan, z. B. einmaliges Backup) unter der Liste der Plaene.
function fbSpot(plan, set) {
  const p = FB_STATUS && FB_STATUS.plans.find(x => x.id === plan);
  if (!p) return "";
  return set && p.sets.some(x => x.name === set) ? plan + "/" + set : plan;
}

function fbPlanSub(p) {
  const last = p.last_ok ? t("fb.last_ok", {date: fbDate(p.last_ok), age: fbAge(p.last_ok)}) : t("fb.never");
  const away = p.target.state === "missing";
  const plan = [fbRhythm(p) + ", " + t(Number(p.keep) === 1 ? "fb.keep_one" : "fb.keep_n", {count: p.keep})];
  const job = FB_STATUS.job;
  if (job.running && job.kind === "backup" && job.plan === p.id) { /* der Lauf steht darunter */ }
  else if (p.interval !== "off" && p.due) plan.push(t(away ? "fb.due_away" : "fb.due"));
  else {
    if (p.interval !== "off" && p.next_due) plan.push(t("fb.next", {date: fbNext(p.next_due)}));
    if (away) plan.push(t("fb.away"));
  }
  return `${esc(last)}<br>${esc(plan.join(" · "))}<br><span class="fbparts">${
    ["tracktab", "rekordbox", "music"].filter(k => k === "tracktab" || p[k] && (k !== "rekordbox" || FB_STATUS.has_rekordbox)).map(k => fbPart(k)).join("")}</span>`;
}

// Verlauf eines Plans: jeder Lauf mit Ergebnis, auch wenn sein Stand laengst weg ist.
var FB_RESULT_ICONS = {complete: ["circle-check", "ok"], partial: ["triangle-alert", "warn"], cancelled: ["circle-x", ""],
  failed: ["circle-alert", "bad"], interrupted: ["circle-alert", "bad"]};
function fbHistory(p) {
  const list = p.history || [];
  if (!list.length) return "";
  const rows = list.map(e => {
    const [icon, tone] = FB_RESULT_ICONS[e.result] || FB_RESULT_ICONS.failed;
    const more = [e.copied != null ? t("fb.copied_kept", {copied: fbNum(e.copied), kept: fbNum(e.kept)}) : "",
      e.secs >= 60 ? fbDuration(e.secs) : "", e.times > 1 ? t("fb.times", {count: e.times}) : ""].filter(Boolean).join(" · ");
    const why = (e.result === "failed" || e.result === "partial") ? fbErrorText({code: e.code, message: e.message, info: e.info}) : "";
    return `<li><span class="fbmark ${tone}">${fbIcon(icon)}</span><div><b>${esc(fbDate(e.ts))}</b> ${
      esc(t("fb.result_" + e.result))}${more ? `<small>${esc(more)}</small>` : ""}${why ? `<small>${esc(why)}</small>` : ""}</div></li>`;
  }).join("");
  return `<details class="fbhist" data-history="${esc(p.id)}"${FB_HISTORY && FB_HISTORY.has(p.id) ? " open" : ""}><summary>${
    esc(t("fb.history", {count: list.length}))}</summary><ul>${rows}</ul></details>`;
}

function fbPlanRow(p, busy, spot, note, job) {
  const state = p.target.state, away = state === "missing";
  const broken = !away && state !== "ok";
  const data = ` data-plan="${esc(p.id)}"`;
  const warn = [];
  if (broken) warn.push(["bad", fbErrorText({code: state, info: p.target})]);
  else if (p.last_error && !p.last_error.seen && !(note && spot === p.id)) {
    warn.push(["bad", t("fb.last_error", {date: fbDate(p.last_error.ts), error: fbErrorText(p.last_error)}), !busy && fbOk("seen", p.id)]);
  }
  if (p.target.same_disk) warn.push(["warn", t("fb.same_disk")]);
  const tip = p.target.free ? `${p.folder} (${t("fb.free", {size: fbSize(p.target.free)})})` : p.folder;
  return fbRow(away ? "unplug" : "hard-drive", broken ? "bad" : away ? (p.due ? "warn" : "") : "ok",
    `<span data-copy="${esc(p.folder)}" title="${esc(tip)}">${esc(p.name)}</span>`, fbPlanSub(p),
    busy ? "" : (state === "ok" ? fbButton("start", "hard-drive-download", t("fb.start"), data) : "") +
      fbButton("edit", "pencil", t("action.edit"), data) +
      (state === "ok" ? `<button type="button" class="act iconbtn" data-fb="reveal"${data} title="${esc(t("fb.reveal"))}" aria-label="${
        esc(t("fb.reveal"))}">${fbIcon("folder-open")}</button>` : "")) +
    (job && job.at === p.id ? fbJobHtml(job) : "") + (spot === p.id ? note : "") +
    warn.map(([tone, text, ok]) => fbNote(tone, esc(text) + (ok || ""))).join("") + fbHistory(p);
}

function fbSetRow(p, x, busy, moving, spot, note, job) {
  const at = p.id + "/" + x.name;
  const data = ` data-plan="${esc(p.id)}" data-name="${esc(x.name)}"`;
  return fbRow(x.complete ? "archive" : "archive-x", x.complete ? "" : "bad", esc(fbDate(x.created)),
    `<span class="fbparts">${fbParts(x.parts)}${x.complete ? "" : `<span>${
      esc(t((x.parts.music || {}).code === "cancelled" ? "fb.cancelled" : "fb.incomplete"))}</span>`}</span>`,
    busy ? "" : `${fbUsable(x.parts.rekordbox)
      ? fbButton("compare", "git-compare", t("fb.compare_short"), ` title="${esc(t("fb.compare_tip"))}"${data}`) : ""}${
      fbButton("verify", "shield-check", t("fb.verify"), ` title="${esc(t("fb.verify_tip"))}"${data}`)}${
      moving ? "" : `<button type="button" class="act iconbtn" data-fb="delete"${data} title="${
        esc(t("fb.delete"))}" aria-label="${esc(t("fb.delete"))}">${fbIcon("trash")}</button>`}`) +
    (job && job.at === at ? fbJobHtml(job) : "") + (spot === at ? note : "");
}

// message steht nur bis zum naechsten Zeichnen da, FB_NOTICE bis zum Klick auf OK.
function fbDraw(message, failed, spot = "") {
  const box = document.getElementById("fbPlans"), s = FB_STATUS;
  if (!box || !s) return;
  const busy = s.job.running;
  const held = !message && !busy && FB_NOTICE;
  if (held) [message, failed, spot] = held;
  const job = busy ? {...s.job, at: fbSpot(s.job.plan, s.job.set)} : null;
  spot = fbSpot(...spot.split("/"));               // Plan oder Stand kann inzwischen weg sein
  const note = message ? fbNote(failed ? "bad" : "ok", message + (held ? fbOk("ok") : "")) : "";
  box.innerHTML = (s.plans.map(p => fbPlanRow(p, busy, spot, note, job)).join("") ||
      `<div class="fbempty">${esc(t("fb.no_plans"))}</div>`) +
    (job && !job.at ? fbJobHtml(job) : "") + (spot ? "" : note) +
    (busy ? "" : `<div class="fbbtns">${fbButton("add", "plus", t("fb.plan_add"))}${
      fbButton("once", "hard-drive-download", t("fb.once"))}</div>`);
  document.getElementById("fbSets").innerHTML = s.plans.map(p => {
    const why = p.target.state !== "ok" ? t(p.target.state === "missing" ? "fb.sets_away" : "fb.sets_blocked")
      : p.sets.length ? "" : t("fb.sets_none");
    return `<div class="fbhead"><b>${esc(p.name)}</b>${why ? ` · ${esc(why)}` : ""}</div>` +
      p.sets.map(x => fbSetRow(p, x, busy, s.moving, spot, note, job)).join("");
  }).join("") || `<div class="fbempty">${esc(t("fb.sets_none"))}</div>`;
  document.getElementById("fbMove").innerHTML =
    fbRow("monitor-smartphone", s.moving ? "warn" : "", esc(t(s.moving ? "fb.move_running" : "fb.move_head")), esc(t("fb.move_sub")),
      busy ? "" : fbButton("move", "database-backup", t(s.moving ? "fb.move_continue" : "fb.move_open")));
}

async function fbLoad(message, failed, spot) {
  try {
    FB_STATUS = await fbApi("/api/fullbackup/status");
    MOVE_ACTIVE = !!FB_STATUS.moving;
    fbLine(FB_STATUS.job);
    fbDraw(message, failed, spot);
    fbWatchJob(FB_STATUS.job);
    fbAsk(FB_STATUS.ask);
  } catch (err) {
    const box = document.getElementById("fbPlans");
    if (box) box.textContent = fbErrorText(err);
  }
  return FB_STATUS;
}

// Auch ein Lauf, der schon vor der ersten Abfrage fertig war, meldet sein Ergebnis;
// was vor dem Laden der Seite lief, nicht.
function fbWatchJob(job) {
  if (FB_SEQ === null) FB_SEQ = job.running ? job.seq - 1 : job.seq;
  if (job.running || job.seq !== FB_SEQ) fbWatch();
}

// Ein Zeitgeber fuer beide Ansichten: fragt, solange ein Lauf laeuft, und meldet
// das Ergebnis genau einmal (job.seq). quiet = der Lauf kam nicht aus diesem Fenster.
function fbWatch(quiet = false) {
  FB_QUIET = quiet && (!FB_TIMER || FB_QUIET);
  if (FB_TIMER) return;
  FB_TIMER = setInterval(async () => {
    let status;
    try { status = await fbApi("/api/fullbackup/status"); } catch (err) { return; }
    FB_STATUS = status;
    const job = status.job;
    fbLine(job);
    if (job.running) { fbDraw(); moveDrawJob(job); return; }
    clearInterval(FB_TIMER);
    FB_TIMER = null;
    if (job.seq === FB_SEQ) return;
    FB_SEQ = job.seq;
    if ((FB_QUIET || job.noted === "known") && !fbMustTell(job)) { fbDraw(); return; }
    if (job.kind === "migrate") { moveJobDone(job); return; }
    const [text, failed] = fbResultHtml(job);
    // Die Einzelheiten stehen in den Einstellungen, bis sie mit OK bestaetigt sind.
    FB_NOTICE = [text, failed, fbSpot(job.plan, job.set), job.noted ? job.plan : ""];
    fbDraw();
    if (document.getElementById("settingsOverlay").style.display === "flex") return;
    // Ein gelungenes einmaliges Backup meldet nur seinen Abschluss (Nutzervorgabe).
    if (job.kind === "once" && !failed) FB_NOTICE = null;
    const [message, bad] = fbResultNote(job);
    note(message, bad);
  }, 1000);
}

// Kurzfassung fuer den Toast, wenn die Einstellungen zu sind: [Text, Fehler].
function fbResultNote(job) {
  const r = job.result || {};
  if (job.error) return [t("fb.failed", {error: fbErrorText(job.error)}), true];
  if (job.kind === "verify") return r.ok ? [t("fb.verify_ok"), false] : [t("fb.verify_failed"), true];
  if (job.kind === "compare") return r.same ? [t("fb.diff_same"), false] : [t("fb.diff_found"), "soft"];
  const once = job.kind === "once";
  return r.complete ? [t(once ? "fb.once_done" : "fb.done"), false] : [t(once ? "fb.once_partial_short" : "fb.done_partial_short"), true];
}

function fbAnyway(job) {
  return `<button type="button" class="act" data-fb="start-missing" data-plan="${esc(job.plan)}">${esc(t("fb.start_anyway"))}</button>`;
}
// Der Server nennt hoechstens 200 Dateien je Teil.
function fbFailedFiles(part) {
  const files = part.failed || [];
  return files.length ? `<details><summary>${esc(t("fb.failed_files"))}</summary><ul>${
    files.map(f => `<li title="${esc(f.error || "")}">${esc(fbPath(f.path))}</li>`).join("")}</ul></details>` : "";
}

function fbResultHtml(job) {
  if (job.error) {
    const again = job.error.code === "mass_missing"
      ? ` ${fbAnyway(job)}` : "";
    return [esc(fbErrorText(job.error)) + again, true];
  }
  const r = job.result || {};
  if (job.kind === "verify") {
    return r.ok ? [esc(t("fb.verify_ok")), false]
      : [esc(t("fb.verify_bad")) + "<ul>" + r.problems.map(p => `<li>${esc(t("fb.part_" + p.part))}: ${esc(p.error)}</li>`).join("") + "</ul>", true];
  }
  if (job.kind === "compare") return [fbDiffHtml(r), !r.same];
  const bad = Object.entries(r.parts || {}).filter(([, p]) => !p.ok);
  const missing = bad.some(([, p]) => p.code === "mass_missing");
  if (bad.length) {
    return [esc(t(job.kind === "once" ? "fb.once_partial" : "fb.done_partial")) + "<ul>" + bad.map(([k, p]) =>
      `<li>${esc(t("fb.part_" + k))}: ${esc(fbErrorText({code: p.code, message: p.error, info: p.info}))}${fbFailedFiles(p)}</li>`).join("") +
      "</ul>" + (missing ? fbAnyway(job) : ""), true];
  }
  const music = (r.parts || {}).music;
  return [esc([t(job.kind === "once" ? "fb.once_done" : "fb.done"), music && music.kept != null && job.kind !== "once"
    ? t("fb.copied_kept", {copied: fbNum(music.copied), kept: fbNum(music.kept)}) + "." : ""].filter(Boolean).join(" ")), false];
}

// Vergleich zweier Rekordbox-Staende (rblibrary.compare(), Listen als {count, items}).
function fbDiffHtml(diff) {
  if (diff.same) return esc(t("fb.diff_same"));
  const row = (label, part, name) => part && part.count ? `<details><summary>${esc(label)}: ${fbNum(part.count)}</summary><ul>${
    part.items.map(x => `<li>${esc(name(x))}</li>`).join("")}</ul></details>` : "";
  const track = x => [x.artist, x.title].filter(Boolean).join(" – ") || x.path || x.id;
  return `<div>${esc(t("fb.diff_changes"))}</div>` +
    ["missing", "added", "path", "cues", "grid", "tags"].map(k => row(t("fb.diff_track_" + k), diff.tracks[k], track)).join("") +
    ["missing", "added", "renamed", "entries", "order"].map(k => row(t("fb.diff_list_" + k), diff.playlists[k], x => x.name || x.id)).join("");
}

// Was nur im Browser liegt (localStorage), gehoert ins Backup. Je Browser eine eigene Kennung:
// der Server nimmt den Stand des meistbenutzten, nicht den des zuletzt geoeffneten.
function fbSendBrowserState() {
  const items = {}, idKey = "tracktab.browser_id";
  let browser;
  try {
    browser = localStorage.getItem(idKey);
    if (!browser) {
      browser = Date.now().toString(36) + Math.random().toString(36).slice(2, 12);
      localStorage.setItem(idKey, browser);
    }
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key !== idKey) items[key] = localStorage.getItem(key);      // die Kennung zieht nicht mit um
    }
  } catch (err) { return Promise.resolve(); }
  return fbApi("/api/fullbackup/browser", {items, browser}).catch(() => {});
}

async function fbAction(act, plan, name) {
  const p = FB_STATUS && FB_STATUS.plans.find(x => x.id === plan);
  try {
    if (act === "cancel") { await fbApi("/api/fullbackup/cancel", {}); return; }
    if (act === "ok") {
      // Derselbe Fehler steht auch am Plan: ein OK reicht fuer beide.
      const own = FB_NOTICE && FB_STATUS.plans.find(x => x.id === FB_NOTICE[3]);
      FB_NOTICE = null;
      if (!own) { fbDraw(); return; }
      if (own.last_error) own.last_error.seen = true;
      fbDraw();
      await fbApi("/api/fullbackup/seen", {plan: own.id});
      return;
    }
    if (act === "seen") { await fbApi("/api/fullbackup/seen", {plan}); await fbLoad(); return; }
    if (act === "move") { openMove(); return; }
    if (act === "add") { openBackupPlan(null); return; }
    if (act === "once") { openBackupPlan(null, true); return; }
    if (act === "edit") { if (p) openBackupPlan(p); return; }
    if (act === "reveal") { await fbApi("/api/fullbackup/reveal", {plan}); return; }
    if (act === "delete") {
      const x = p && p.sets.find(s => s.name === name);
      if (!x || !await askConfirmSimple(t("fb.delete_title", {date: fbDate(x.created)}), [t("fb.delete_note"),
        x.parts.music ? t("fb.delete_music") : "",
        x.complete && p.sets.filter(s => s.complete).length === 1 ? t("fb.delete_last") : ""].filter(Boolean).join(" "))) return;
      await fbApi("/api/fullbackup/delete", {plan, name});
      await fbLoad(esc(t("fb.deleted", {date: fbDate(x.created)})), false, plan);
      return;
    }
    FB_NOTICE = null;
    if (act === "verify" || act === "compare") {
      await fbApi("/api/fullbackup/" + act, {plan, name});
    } else {
      await fbSendBrowserState();
      await fbApi("/api/fullbackup/start", {plan, allow_missing: act === "start-missing"});
    }
    await fbLoad();
  } catch (err) {
    FB_NOTICE = [esc(fbErrorText(err)), true, name ? plan + "/" + name : plan];
    await fbLoad();
  }
}

// ── Dialog: Backup-Plan oder einmaliges Backup ──────────────────────────
// Ein Dialog fuer beides (Nutzervorgabe: nichts doppelt einstellen). Einmalig heisst:
// ohne Name, Rhythmus und Anzahl, Umfang wie beim letzten Mal.
function openBackupPlan(plan, once = false) {
  const s = FB_STATUS, ov = document.getElementById("planOverlay"), body = document.getElementById("planBody");
  const v = plan || {name: "", interval: "weekly", weekday: -1, time: "", keep: 3, ...s.once};
  FB_PLAN = {id: plan ? plan.id : "", once, folder: "", path: plan ? plan.folder : ""};
  document.getElementById("planTitle").textContent =
    once ? t("fb.once_title") : plan ? t("fb.plan_edit", {name: plan.name}) : t("fb.plan_new");
  const row = (label, input, id) => `<div class="planrow">${id ? `<label for="${id}">${esc(label)}</label>`
    : `<span>${esc(label)}</span>`}<div class="setfield">${input}</div></div>`;
  const check = (key, label, help) => `<label class="plancheck"><input type="checkbox" id="plan_${key}"${v[key] ? " checked" : ""}>
    <span>${esc(label)}<small>${esc(help)}</small></span></label>`;
  const option = (value, label, chosen) => `<option value="${esc(value)}"${chosen ? " selected" : ""}>${esc(label)}</option>`;
  const hours = Array.from({length: 23}, (_, n) => String(n + 1).padStart(2, "0") + ":00");
  if (v.time && !hours.includes(v.time)) hours.push(v.time);      // von Hand eingetragen
  body.innerHTML = (once ? `<p class="confirmnote">${esc(t("fb.once_note"))}</p>` : "") +
    row(t("fb.folder"), `<span id="planPath" class="planpath"></span>
      <button type="button" class="act small" id="planPick"><span class="btnicon">${fbIcon("folder-pen")}</span> <span></span></button>`) +
    (once ? "" : row(t("fb.plan_name"), `<input type="text" id="plan_name" maxlength="60" value="${esc(v.name)}">`, "plan_name")) +
    row(t("fb.scope"), `<div class="planparts"><small>${esc(t("fb.scope_always"))}</small>${
      s.has_rekordbox ? check("rekordbox", t("fb.scope_rekordbox"), t("fb.scope_rekordbox_help")) : ""}${
      check("music", t("fb.scope_music"), t(once ? "fb.scope_music_once" : "fb.scope_music_help"))}${
      check("training", t("fb.scope_training"), t("fb.scope_training_help"))}</div>`) +
    (once ? "" : row(t("fb.rhythm"), `<div class="planwhen"><select id="plan_interval">${["daily", "weekly", "biweekly", "monthly", "off"].map(x =>
      option(x, t("fb.rhythm_" + x), x === v.interval)).join("")}</select>
      <select id="plan_weekday" aria-label="${esc(t("fb.weekday"))}">${option(-1, t("fb.weekday_any"), v.weekday < 0)}${
        [0, 1, 2, 3, 4, 5, 6].map(n => option(n, fbWeekday(n), n === v.weekday)).join("")}</select>
      <select id="plan_time" aria-label="${esc(t("fb.time"))}">${option("", t("fb.time_any"), !v.time)}${
        hours.sort().map(x => option(x, t("fb.from_time", {time: x}), x === v.time)).join("")}</select></div>
      <small>${esc(t("fb.rhythm_help"))}</small>`, "plan_interval") +
    row(t("fb.keep"), `<input type="number" id="plan_keep" min="1" max="50" step="1" value="${esc(v.keep)}">
      <small>${esc(t("fb.keep_help"))}</small>`, "plan_keep")) + '<div id="planError" aria-live="polite"></div>';
  document.getElementById("planFootLeft").innerHTML = plan
    ? `<button type="button" class="act danger" id="planDelete">${esc(t("fb.plan_delete"))}</button>` : "";
  document.getElementById("planOk").textContent = t(once ? "fb.start" : "action.save");
  fbPlanPath();
  if (!once) (document.getElementById("plan_interval").onchange = () => {
    const every = document.getElementById("plan_interval").value;
    document.getElementById("plan_weekday").hidden = !["weekly", "biweekly"].includes(every);
    document.getElementById("plan_time").hidden = every === "off";
  })();
  const before = document.onkeydown;
  const keys = () => { document.onkeydown = ev => { if (ev.key === "Escape") close(); }; };
  const close = () => { ov.style.display = "none"; FB_PLAN = null; document.onkeydown = before; };
  document.getElementById("planCancel").onclick = close;
  document.getElementById("planPick").onclick = fbPickFolder;
  document.getElementById("planOk").onclick = async () => {
    if (await fbSavePlan()) close();
  };
  if (plan) document.getElementById("planDelete").onclick = async () => {
    const yes = await askConfirmSimple(t("fb.plan_delete_title", {name: plan.name}), t("fb.plan_delete_note"));
    keys();
    if (!yes) return;
    try { await fbApi("/api/fullbackup/plan-delete", {plan: plan.id}); }
    catch (err) { fbPlanError(fbErrorText(err)); return; }
    close();
    await fbLoad(esc(t("fb.plan_deleted", {name: plan.name})));
  };
  ov.style.display = "flex";
  keys();
}

function fbPlanPath() {
  const el = document.getElementById("planPath");
  el.textContent = FB_PLAN.path ? fbPath(FB_PLAN.path) : t("fb.no_folder");
  el.title = FB_PLAN.path;
  document.querySelector("#planPick span:last-child").textContent = t(FB_PLAN.path ? "fb.folder_change" : "fb.folder_pick");
}
function fbPlanError(text) {
  document.getElementById("planError").innerHTML = text ? fbNote("bad", esc(text)) : "";
}

async function fbPickFolder() {
  const mine = FB_PLAN;
  try {
    const res = await fbApi("/api/fullbackup/folder", {plan: mine.id, once: mine.once});
    if (FB_PLAN !== mine || res.cancelled) return;   // Dialog inzwischen zu
    mine.folder = res.folder;
    mine.path = res.path;
    const name = document.getElementById("plan_name");
    if (name && !name.value.trim()) name.value = res.name;
    fbPlanPath();
    fbPlanError("");
  } catch (err) { if (FB_PLAN === mine) fbPlanError(fbErrorText(err)); }
}

// true = Dialog schliessen.
async function fbSavePlan() {
  const mine = FB_PLAN, ok = document.getElementById("planOk");
  const val = id => document.getElementById("plan_" + id);
  if (!mine.path) { fbPlanError(t("fb.need_folder")); return false; }
  if (!mine.once && !val("name").value.trim()) { fbPlanError(t("fb.need_name")); return false; }
  const old = FB_STATUS.plans.find(p => p.id === mine.id);
  const body = {id: mine.id, folder: mine.folder, music: val("music").checked, training: val("training").checked,
    // Ohne eingerichtetes Rekordbox gibt es den Schalter nicht: der Wert bleibt, wie er war.
    rekordbox: val("rekordbox") ? val("rekordbox").checked : (old || FB_STATUS.once).rekordbox};
  ok.disabled = true;
  try {
    if (mine.once) {
      await fbSendBrowserState();
      await fbApi("/api/fullbackup/once", body);
      await fbLoad();
    } else {
      const res = await fbApi("/api/fullbackup/plan", {...body, name: val("name").value,
        interval: val("interval").value, weekday: val("weekday").value, time: val("time").value, keep: val("keep").value});
      await fbLoad(esc(t("fb.plan_saved")), false, res.id);
    }
    return true;
  } catch (err) {
    if (FB_PLAN === mine) fbPlanError(fbErrorText(err));
    return false;
  } finally { ok.disabled = false; }
}

// Der Zeitplan laeuft im Server und beginnt erst nach dem Laden der Seite. Ohne diese
// Abfrage bliebe ein gescheitertes Backup unbemerkt, bis jemand die Einstellungen oeffnet.
// Bewusst nicht /api/fullbackup/status: das liest die Sicherungsplatte und hielte sie wach.
var FB_POLL_MS = 60000;
// Nur was der Zeitplan gestartet hat und was scheiterte: den Rest zeigt das Fenster, aus dem er kam.
// noted "known": derselbe Fehler, den der Nutzer schon bestaetigt hat (Job._remember()).
function fbMustTell(job) { return !!job.scheduled && job.noted !== "known" && !!(job.error || !(job.result || {}).complete); }
async function fbPollJob() {
  if (FB_TIMER || MOVE_ACTIVE) return;
  let job, ask;
  try { ({job, ask} = await fbApi("/api/migrate/status")); } catch (err) { return; }   // naechster Takt
  fbAsk(ask);
  if (FB_SEQ === null) FB_SEQ = job.running ? job.seq - 1 : job.seq;       // erste Abfrage scheiterte
  if (FB_TIMER) return;
  if (job.running) { fbLine(job); fbWatch(true); return; }
  if (job.seq === FB_SEQ) return;
  if (fbMustTell(job)) fbWatch(); else FB_SEQ = job.seq;
}

// ── Nachfrage vor einem faelligen Backup ────────────────────────────────
// Der Server fragt (Scheduler._may_go()) und startet nach Ablauf der Frist selbst. Bewusst
// ohne Escape und ohne Fokus: wer gerade tippt, soll weder starten noch wegklicken.
function fbAsk(ask) {
  const ov = document.getElementById("backupAskOverlay");
  if (!ask) {
    if (FB_ASK) { clearInterval(FB_ASK.timer); FB_ASK = null; ov.style.display = "none"; }
    return;
  }
  const until = Date.now() + ask.seconds * 1000;
  if (FB_ASK && FB_ASK.plan === ask.plan) {
    if (Math.abs(FB_ASK.until - until) > 2000) FB_ASK.until = until;      // der Mac hat geschlafen
    return;
  }
  if (FB_ASK) clearInterval(FB_ASK.timer);
  FB_ASK = {plan: ask.plan, name: ask.name, until, ticks: 0, timer: setInterval(fbAskTick, 1000)};
  document.getElementById("backupAskTitle").textContent = t("fb.ask_title", {name: ask.name});
  document.getElementById("backupAskNote").textContent = [
    ask.interrupted ? t("fb.ask_interrupted") : "",
    ask.last_ok ? t("fb.last_ok", {date: fbDate(ask.last_ok), age: fbAge(ask.last_ok)}) + "." : t("fb.never"),
    ask.last_secs ? t("fb.last_took", {time: fbDuration(ask.last_secs)}) + "." : "",
    t("fb.ask_note")].filter(Boolean).join(" ");
  document.getElementById("backupAskError").innerHTML = "";
  ov.onclick = ev => {
    const b = ev.target.closest("[data-ask]");
    if (b) fbAnswer(b.dataset.ask);
  };
  fbAskCount();
  ov.style.display = "flex";
}

function fbAskCount() {
  const left = Math.max(0, Math.round((FB_ASK.until - Date.now()) / 1000));
  document.getElementById("backupAskCount").textContent =
    t("fb.ask_count", {time: Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0")});
}

// Alle 5 Sekunden nachsehen: ein anderes Fenster kann geantwortet haben, oder die Frist ist um.
async function fbAskTick() {
  const mine = FB_ASK;
  fbAskCount();
  if (++mine.ticks % 5 || mine.busy) return;
  let res;
  try { res = await fbApi("/api/migrate/status"); } catch (err) { return; }
  if (FB_ASK !== mine || mine.busy) return;
  fbAsk(res.ask);
  if (!FB_ASK && res.job.running && res.job.plan === mine.plan) {
    note(t("fb.ask_started", {name: mine.name}));
    fbWatch();
  }
}

async function fbAnswer(action) {
  const mine = FB_ASK;
  if (!mine || mine.busy) return;
  mine.busy = true;
  try {
    if (action === "now") await fbSendBrowserState();
    const res = await fbApi("/api/fullbackup/answer", {plan: mine.plan, action});
    if (FB_ASK === mine) fbAsk(null);
    note(action === "now" ? t("fb.ask_started", {name: mine.name})
      : t(action === "skip" ? "fb.ask_skipped" : "fb.ask_moved", {date: fbNext(res.next)}));
    await fbLoad();
  } catch (err) {
    mine.busy = false;
    if (FB_ASK !== mine) return;
    if (err.code === "ask_gone" || err.code === "no_plan") { fbAsk(null); note(fbErrorText(err), "soft"); }
    else document.getElementById("backupAskError").innerHTML = fbNote("bad", esc(fbErrorText(err)));
  }
}

// Nach dem Laden der Seite (initStorage()): offenen Umzug wieder zeigen, faellige
// Backups ohne Platte und zuletzt gescheiterte melden (je ein Toast fuer alle Plaene).
async function initFullBackup() {
  const s = await fbLoad();
  setInterval(fbPollJob, FB_POLL_MS);
  if (!s) return;
  if (s.moving) { openMove(); return; }
  fbSendBrowserState();
  const waiting = s.plans.filter(p => p.interval !== "off" && p.due && p.target.state !== "ok");
  if (waiting.length) note(t("fb.due_unavailable", {plans: waiting.map(p => t("fb.due_plan", {name: p.name,
    last: p.last_ok ? fbDate(p.last_ok) : t("fb.never_short")})).join(", ")}), "soft");
  const broken = s.plans.filter(p => p.interval !== "off" && p.last_error && !p.last_error.seen && !waiting.includes(p) && !s.job.running &&
    !(p.due && p.last_error.code === "interrupted"));       // das sagt gleich die Nachfrage
  if (broken.length) note(broken.map(p => t("fb.plan_failed", {name: p.name, date: fbDate(p.last_error.ts),
    error: fbErrorText(p.last_error)})).join(" "), true);
}

// Beenden geht erst nach dem Backup oder der Wiederherstellung (Nutzervorgabe, der Server
// lehnt ab): Grund nennen und dorthin springen, wo der Lauf steht und sich abbrechen laesst.
async function showQuitBlocker({blocked, cancellable}) {
  note(t(`quit.blocked_${blocked}${cancellable ? "" : "_short"}`), "soft");
  if (!cancellable) return;
  await fbShowJob(blocked === "restore");
}

// ── Backup einlesen / Umzug ─────────────────────────────────────────────
async function openMove() {
  const ov = document.getElementById("moveOverlay");
  ov.style.display = "flex";
  ov.onclick = ev => {
    const b = ev.target.closest("[data-mv]");
    if (b && !b.disabled) moveAction(b.dataset.mv, b.dataset.arg || "");
  };
  document.getElementById("moveBody").onchange = ev => {
    if (ev.target.id === "moveSettings") MOVE_SETTINGS = ev.target.checked;
    if (ev.target.dataset.mvpath === undefined) return;
    moveAction("resolve", "", {[ev.target.dataset.mvpath]: ev.target.value || null});
  };
  await moveLoad();
}

async function moveLoad(message, failed = true) {
  try {
    if (!FB_STATUS) await fbLoad();
    MOVE = await fbApi("/api/migrate/status?show=" + MOVE_SHOW);
    MOVE_ACTIVE = MOVE.move.active;
    fbLine(MOVE.job);
    moveDraw(message, failed);
    fbWatchJob(MOVE.job);
  } catch (err) { moveDraw(fbErrorText(err)); }
}

function moveDrawJob(job) {
  const el = document.getElementById("moveJob");
  if (el) el.innerHTML = job.running ? fbJobHtml(job, 'data-mv="cancel-job"') : "";
}

function moveJobDone(job) {
  if (!job.error) MOVE_PICK = null;
  const copy = job.result && job.result.copy;
  let text = job.error ? fbErrorText(job.error)
    : copy ? t("mv.copied", {copied: fbNum(copy.copied), kept: fbNum(copy.kept)}) : "";
  const lost = !job.error && copy ? copy.failed_count : 0;
  if (lost) {
    const title = t("mv.copy_failed", {count: fbNum(lost)});
    text += " " + title;
    note(title, true, false, 0, {failures: copy.failed, failTitle: title, failTotal: lost});
  }
  moveLoad(text, !!job.error || !!lost);
}

var MOVE_STEP_ICONS = ["archive-restore", "folder-search", "link-2", "disc-3"];
function moveDraw(message, failed = true) {
  const body = document.getElementById("moveBody"), foot = document.getElementById("moveFoot");
  const mv = (MOVE && MOVE.move) || {active: false};
  const running = !!(MOVE && MOVE.job.running);
  const step = !mv.active ? 1 : mv.phase === "prepared" ? 2 : mv.phase === "matched" ? 3 : 4;
  const [html, left, right] = [moveStepSource, moveStepFolders, moveStepMatch, moveStepDone][step - 1](mv);
  document.getElementById("moveSteps").innerHTML = [1, 2, 3, 4].map(n =>
    `<span class="lsbtn${n === step ? " on" : n < step ? " done" : ""}"${n === step ? ' aria-current="step"' : ""}><span class="scantabicon">${
      fbIcon(n < step ? "circle-check" : MOVE_STEP_ICONS[n - 1])}</span>${n}. ${esc(t("mv.step" + n))}</span>`).join("");
  const top = body.scrollTop;
  body.innerHTML = `<div id="moveJob"></div>${message ? fbNote(failed ? "bad" : "ok", esc(message)) : ""}${html}`;
  body.scrollTop = body.dataset.step === String(step) && !message ? top : 0;
  body.dataset.step = step;
  document.getElementById("moveFootLeft").innerHTML = left;
  foot.innerHTML = (step > 1 ? moveBtn("close", "x", t("mv.later")) : "") + right;
  if (running) {
    moveDrawJob(MOVE.job);
    document.querySelectorAll("#moveBody [data-mv]:not([data-mv=cancel-job]), #moveBody select, .movebox .scanfoot [data-mv]")
      .forEach(b => { b.disabled = b.dataset.mv !== "close"; });
  }
}
function moveBtn(act, icon, label, arg, off) {
  return `<button type="button" class="act" data-mv="${act}"${arg !== undefined ? ` data-arg="${esc(String(arg))}"` : ""}${
    off ? " disabled" : ""}><span class="btnicon">${fbIcon(icon)}</span> ${esc(label)}</button>`;
}
function moveCard(html) { return `<div class="fbcard">${html}</div>`; }

// Jeder Schritt liefert [Inhalt, Knoepfe links, Knoepfe rechts].
function moveStepSource() {
  const p = MOVE_PICK;
  const plans = (FB_STATUS && FB_STATUS.plans) || [];
  const sets = plans.flatMap(x => x.sets.filter(s => fbUsable(s.parts.tracktab)).map(s => ({...s, plan: x})))
    .sort((a, b) => b.created - a.created);
  const intro = `<p class="scanintro">${esc(t("mv.intro"))}</p>`;
  if (!p) {
    return [intro + moveCard(
      fbRow("folder-open", "info", esc(t("mv.folder_title")), esc(t("mv.folder_sub")), moveBtn("pick", "folder-search", t("mv.pick_folder"), "folder")) +
      fbRow("file-archive", "", esc(t("mv.file_title")), esc(t("mv.file_sub")), moveBtn("pick", "file-search", t("mv.pick_file"), "file"))) +
      (sets.length ? `<div class="scansec">${esc(t("mv.own_sets"))}</div>` + moveCard(sets.map(x =>
        fbRow("archive", "", esc(fbDate(x.created) + (plans.length > 1 ? " · " + x.plan.name : "")),
          `<span class="fbparts">${fbParts(x.parts)}</span>`,
          moveBtn("pick-set", "check", t("mv.use"), x.plan.id + "/" + x.name))).join("")) : ""), "", moveBtn("close", "x", t("action.cancel"))];
  }
  const parts = ["tracktab", "rekordbox", "music", "db"].filter(k => p.has[k]);
  const v = p.versions, rb = p.rb_version;
  return [intro + moveCard(
    fbRow("archive-restore", "ok", esc(p.created ? t("mv.made", {date: fbDate(p.created), machine: p.machine || "–"})
      : p.source.split("/").pop()), esc(p.source)) +
    fbRow("package-open", "", esc(t("mv.contains")), `<span class="fbparts">${parts.map(k => fbPart(k)).join("")}${
      v ? `<span>TrackTab ${esc(v.tracktab || "–")}${v.rekordbox ? ` · Rekordbox ${esc(v.rekordbox)}` : ""}</span>` : ""}</span>`)) +
    (rb && (rb.verdict === "older" || rb.verdict === "missing") ? fbNote("warn", esc(t("mv.rb_early_" + rb.verdict,
      {installed: rb.installed || "–", backup: rb.backup || "–"}))) : "") +
    fbNote("info", esc(t("mv.replace_note"))),
    moveBtn("unpick", "arrow-left", t("mv.other")),
    moveBtn("close", "x", t("action.cancel")) + moveBtn("prepare", "arrow-right", t("mv.read"))];
}

function moveRootsHtml(mv) {
  return mv.roots.map((r, i) => {
    const m = r.match, tried = m && m.sample;
    const good = tried && m.hits >= m.sample * 0.9;
    const state = !r.new ? `<span class="badge VERDAECHTIG">${fbIcon("circle-alert")}${esc(t("mv.root_open"))}</span>`
      : tried ? `<span class="badge ${good ? "OK" : "VERDAECHTIG"}">${fbIcon(good ? "circle-check" : "circle-alert")}${
        esc(t("mv.root_hits", {hits: fbNum(m.hits), tried: fbNum(m.sample)}))}</span>` : "";
    return moveCard(
      fbRow("folder", "", esc(t("mv.root_old", {count: fbNum(r.count)})), esc(r.old)) +
      fbRow("folder-input", !r.new ? "" : tried && !good ? "warn" : "ok", esc(t("mv.root_new")),
        (r.new ? `<div>${esc(r.new)}</div>` : "") + state) +
      `<div class="fbbtns">${moveBtn("root", "folder-search", t("mv.root_pick"), i)}${
        mv.parts && mv.parts.music ? moveBtn("copy", "copy", t("mv.root_copy"), i) : ""}</div>`);
  }).join("");
}

function moveStepFolders(mv) {
  return [`<p class="scanintro">${esc(t("mv.folders_note"))}</p>${moveRootsHtml(mv)}`,
    moveBtn("abort", "undo-2", t("mv.abort")),
    moveBtn("match", "link-2", t("mv.match"), undefined, !mv.roots.some(r => r.new))];
}

var MOVE_COUNTS = [["same", "circle-check", "ok"], ["retagged", "tag", "ok"], ["moved", "folder-input", "info"],
  ["review", "circle-question-mark", "warn"], ["missing", "circle-x", "bad"]];
function moveCounts(r) {
  return MOVE_COUNTS.map(([k, icon, tone]) => `<div class="mvcount${r[k] ? "" : " zero"}">${fbTile(icon, r[k] ? tone : "")}<div><b>${
    fbNum(r[k])}</b><span>${esc(t("mv.count_" + k))}</span></div></div>`).join("");
}

function moveStepMatch(mv) {
  const review = mv.review || [], missing = mv.missing || [];
  const label = x => [x.artist, x.title].filter(Boolean).join(" – ") || String(x.path).split("/").pop();
  const why = x => STRINGS["mv.why_" + x.why] ? t("mv.why_" + x.why) : "";
  const choices = review.map(x => `<div class="fbrow mvreview">${fbTile(x.choice ? "check" : "circle-question-mark", x.choice ? "ok" : "warn")}
    <div class="fbtext"><b>${esc(label(x))}</b><div>${esc([why(x), x.path].filter(Boolean).join(" · "))}</div>
    <select data-mvpath="${esc(x.path)}" aria-label="${esc(label(x))}"><option value="">${esc(t("mv.choice_none"))}</option>${x.candidates.map(c =>
      `<option value="${esc(c)}"${x.choice === c ? " selected" : ""}>${esc(c)}</option>`).join("")}</select></div></div>`).join("");
  return [`<div class="mvcounts">${moveCounts(mv.result)}</div>
    ${review.length ? `<div class="scansec mvsec"><span>${esc(t("mv.review_title"))}</span>${
      moveBtn("resolve-all", "check-check", t("mv.review_all"))}</div><p class="scanintro">${esc(t("mv.review_note"))}</p>${moveCard(choices)}` : ""}
    ${mv.result.review > review.length ? `<div class="fbbtns">${moveBtn("more", "chevron-down", t("mv.more", {count: fbNum(mv.result.review - review.length)}))}</div>` : ""}
    ${missing.length ? `<details class="fbmore"><summary>${esc(t("mv.missing_title", {count: fbNum(mv.result.missing)}))}</summary>
      <p class="scanintro">${esc(t("mv.missing_note"))}</p><ul>${missing.map(x => `<li>${esc(x.path || x)}</li>`).join("")}</ul></details>` : ""}
    <details class="fbmore"><summary>${esc(t("mv.folders_change"))}</summary>${moveRootsHtml(mv)}</details>
    ${mv.parts && mv.parts.settings ? moveCard(`<label class="fbrow">${fbTile("settings", "")}<div class="fbtext"><b>${
      esc(t("mv.with_settings"))}</b><div>${esc(t("mv.with_settings_sub"))}</div></div><span class="toggle"><input type="checkbox" id="moveSettings"${
      MOVE_SETTINGS ? " checked" : ""}><span class="toggle-track"><span class="toggle-thumb"></span></span></span></label>`) : ""}
    ${fbNote("info", esc(t("mv.apply_note")))}`,
    moveBtn("abort", "undo-2", t("mv.abort")), moveBtn("apply", "check", t("mv.apply"))];
}

function moveStepDone(mv) {
  const r = mv.report || mv.result || {}, rb = MOVE_RB;
  let html = moveCard(fbRow("circle-check", "ok", esc(t("mv.applied")),
      esc(t("mv.applied_note", {count: fbNum(r.moved_paths), open: fbNum(r.open)}))) +
    (mv.safety ? fbRow("shield-check", "", esc(t("mv.safety")), `<span data-copy="${esc(mv.safety)}">${esc(mv.safety)}</span>`) : ""));
  if ((r.problems || []).length) html += fbNote("bad", r.problems.map(esc).join("<br>"));
  if ((r.dropped || []).length) html += fbNote("warn", `${esc(t("mv.dropped"))}<ul>${r.dropped.map(x => `<li>${esc(x)}</li>`).join("")}</ul>`);
  if ((r.rules_open || []).length) html += fbNote("warn", `${esc(t("mv.rules_open"))}<ul>${r.rules_open.map(x => `<li>${esc(x)}</li>`).join("")}</ul>`);
  html += `<div class="scansec">Rekordbox</div><p class="scanintro">${esc(t("mv.rb_note"))}</p>
    <div class="fbbtns">${moveBtn("rb-plan", "scan-search", t("mv.rb_check"), undefined, rb.busy)}${
      mv.parts && mv.parts.rekordbox ? moveBtn("rb-compare", "git-compare", t("mv.rb_compare"), undefined, rb.busy) : ""}</div>`;
  if (rb.busy) html += moveCard(fbRow("refresh-cw", "info spin", esc(t("mv.rb_reading"))));
  if (rb.error) html += fbNote("bad", esc(rb.error));
  if (rb.result) html += fbNote("ok", esc(t("mv.rb_done", {count: fbNum(rb.result.updated), skipped: fbNum(rb.result.skipped)})));
  if (rb.plan) {
    const p = rb.plan, verdict = (p.version && p.version.verdict) || "ok";
    const text = esc(t("mv.rb_case_" + p.case, {count: fbNum(p.fixes && p.fixes.count), missing: fbNum(p.missing && p.missing.count)}));
    if (p.case === "paths") {
      html += moveCard(fbRow("route", "warn", text, p.duplicates && p.duplicates.count
        ? esc(t("mv.rb_duplicates", {count: fbNum(p.duplicates.count)})) : "",
        verdict !== "older" && verdict !== "missing" ? moveBtn("rb-apply", "check", t("mv.rb_apply"), undefined, rb.busy) : ""));
    } else html += fbNote(p.case === "ok" || p.case === "reimport" ? "ok" : "warn", text);
    if (verdict !== "ok") html += fbNote("warn", esc(t("mv.rb_version_" + verdict,
      {installed: p.version.installed || "–", backup: p.version.backup || "–"})));
  }
  if (rb.diff) html += fbNote(rb.diff.same ? "ok" : "warn", fbDiffHtml(rb.diff));
  return [html, "", moveBtn("finish", "flag", t("mv.finish"), undefined, rb.busy)];
}

async function moveRekordbox(key, path, body) {
  MOVE_RB = {...MOVE_RB, busy: true, error: ""};
  moveDraw();
  try {
    const data = await fbApi(path, body || {});
    MOVE_RB = {...MOVE_RB, busy: false, [key]: data[key]};
    if (key === "result") { MOVE_RB.plan = null; MOVE_RB.diff = null; }
  } catch (err) {
    MOVE_RB = {...MOVE_RB, busy: false, error: fbErrorText(err)};
  }
  moveDraw();
}

async function moveAction(act, arg, choices) {
  const index = Number(arg);
  try {
    if (act === "close") { document.getElementById("moveOverlay").style.display = "none"; return; }
    if (act === "cancel-job") { await fbApi("/api/fullbackup/cancel", {}); return; }
    if (act === "unpick") { MOVE_PICK = null; moveDraw(); return; }
    if (act === "pick" || act === "pick-set") {
      const cut = arg.indexOf("/");                    // "Plan/Stand"
      const res = await fbApi("/api/migrate/pick", act === "pick" ? {kind: arg} : {plan: arg.slice(0, cut), name: arg.slice(cut + 1)});
      if (!res.cancelled) MOVE_PICK = res;
      moveDraw();
      return;
    }
    if (act === "more") { MOVE_SHOW += 200; await moveLoad(); return; }
    if (act === "prepare" || act === "match" || act === "copy") {
      MOVE_SHOW = 200;
      const res = await fbApi("/api/migrate/" + act, act === "copy" ? {index} : {});
      if (!res.cancelled) await moveLoad();
      return;
    }
    if (act === "root" || act === "resolve" || act === "resolve-all") {
      const res = act === "root" ? await fbApi("/api/migrate/root", {index})
        : await fbApi("/api/migrate/resolve", {show: MOVE_SHOW, ...(act === "resolve" ? {choices} : {single: true})});
      MOVE.move = res.move;
      moveDraw();
      return;
    }
    if (act === "abort") {
      if (!await askConfirmSimple(t("mv.abort_title"), t("mv.abort_note"), t("mv.abort"))) return;
      await fbApi("/api/migrate/finish", {});
      MOVE_PICK = null; MOVE_RB = {};
      await moveLoad();
      return;
    }
    if (act === "apply") {
      const body = {settings: MOVE_SETTINGS, confirm_missing: arg === "missing"};
      document.querySelectorAll("#moveOverlay [data-mv]").forEach(b => { b.disabled = true; });
      try {
        await fbApi("/api/migrate/apply", body);
      } catch (err) {
        if (err.code !== "many_missing") throw err;
        moveDraw();
        if (await askConfirmSimple(t("mv.missing_ask_title"), fbErrorText(err), t("mv.apply_anyway")))
          return moveAction("apply", "missing");
        return;
      }
      MOVE_RB = {};
      await moveLoad();
      return;
    }
    if (act === "rb-plan") { MOVE_RB.result = null; await moveRekordbox("plan", "/api/migrate/rekordbox-plan"); return; }
    if (act === "rb-compare") { await moveRekordbox("diff", "/api/migrate/compare"); return; }
    if (act === "rb-apply") {
      const p = MOVE_RB.plan;
      const untested = p.version.verdict === "untested";
      if (!await askConfirmSimple(t("mv.rb_apply_title", {count: fbNum(p.fixes.count)}),
        t("mv.rb_apply_note") + (untested ? " " + t("mv.rb_version_untested",
          {installed: p.version.installed || "–", backup: p.version.backup || "–"}) : ""), t("mv.rb_apply"))) return;
      await moveRekordbox("result", "/api/migrate/rekordbox-apply", {confirm_version: untested});
      return;
    }
    if (act === "finish") {
      const items = (await fbApi("/api/migrate/browser")).items || {};
      await fbApi("/api/migrate/finish", {});
      // Warteschlange nicht: sie nennt noch die alten Pfade.
      for (const [k, v] of Object.entries(items)) {
        if (k !== LS_QUEUE && k !== LS_QUEUE_CTX) try { localStorage.setItem(k, v); } catch (err) { /* voll */ }
      }
      reloadPage();
    }
  } catch (err) {
    moveDraw(fbErrorText(err));
  }
}
