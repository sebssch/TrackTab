// ── Regel-Editor fuer Smart Playlists in Rekordbox ────────────────────────
// Derselbe Dialog wie bei eigenen Smart Playlists (#rulesOverlay, openRulesDialog()), aber
// mit den Regeln, die Rekordbox selbst kennt: es berechnet den Inhalt, nicht TrackTab.
// Alle TrackTab-Felder stehen trotzdem in der Auswahl, die uebrigen gesperrt unter einer
// Ueberschrift, die Rekordbox als Grund nennt (Nutzervorgabe). Eine Regel ist hier
// {prop, op, unit, left, right} wie in Rekordbox (Server: rbsmart.py).
//
// key: das TrackTab-Feld (smartFields()), dem es entspricht -- von dort kommt die
// Beschriftung, sonst aus rbsmart.f_<prop>. open: Rekordbox kennt es, aber das Format der
// Werte ist noch nicht belegt (rbsmart.UNCONFIRMED), deshalb vorerst gesperrt.
const RB_SMART_FIELDS = [
  {prop: "artist", key: "a", kind: "text"}, {prop: "name", key: "t", kind: "text"},
  {prop: "album", key: "al", kind: "text"}, {prop: "albumArtist", key: "aa", kind: "text"},
  {prop: "producer", key: "cp", kind: "text"}, {prop: "genre", key: "ge", kind: "text"},
  {prop: "comments", key: "cm", kind: "text"}, {prop: "year", key: "yr", kind: "num"},
  {prop: "duration", key: "du", kind: "num", unit: "smart.unit_seconds"},
  {prop: "key", key: "ky", kind: "key"}, {prop: "stockDate", key: "da", kind: "date"},
  {prop: "bpm", key: "bp", kind: "bpm"},
  {prop: "originalArtist", kind: "text"}, {prop: "remixedBy", key: "rx", kind: "text"},
  {prop: "label", key: "lb", kind: "text"},
  {prop: "fileName", kind: "text"}, {prop: "counter", key: "pr", kind: "num"}, {prop: "myTag", kind: "mytag"},
  {prop: "rating", key: "rt", kind: "rating"}, {prop: "grouping", kind: "color"}, {prop: "dateReleased", kind: "date"},
  {prop: "mixName", open: true}, {prop: "dateCreated", open: true},
];
// Operatoren je Art: [Nummer in Rekordbox, Beschriftung].
// bpm steht in Rekordbox mal 100 (128,11 = "12811"), rating als Sterne 0 bis 5.
const RB_SMART_NUM = [[1, "smart.op_eq"], [2, "smart.op_ne"], [3, "smart.op_gt"], [4, "smart.op_lt"], [5, "rbsmart.op_between"]];
const RB_SMART_OPS = {
  text: [[8, "smart.op_contains"], [9, "smart.op_not_contains"], [1, "smart.op_is"], [2, "smart.op_is_not"],
    [10, "smart.op_starts"], [11, "smart.op_ends"]],
  num: RB_SMART_NUM, bpm: RB_SMART_NUM, rating: RB_SMART_NUM,
  date: [[6, "smart.op_in_last_days"], [7, "rbsmart.op_not_in_last"], [3, "rbsmart.op_after"], [4, "rbsmart.op_before"],
    [5, "rbsmart.op_between"], [1, "smart.op_is"], [2, "smart.op_is_not"]],
  key: [[1, "smart.op_is"], [2, "smart.op_is_not"]],
  color: [[1, "smart.op_is"], [2, "smart.op_is_not"]],
  mytag: [[8, "smart.op_has"], [9, "smart.op_has_not"]],
};
const RB_SMART_UNITS = ["day", "month"];

function rbSmartLabel(prop) {
  const f = RB_SMART_FIELDS.find(x => x.prop === prop);
  if (!f) return prop;
  const own = f.key && smartFieldByKey(f.key);
  return own ? own.label : t(`rbsmart.f_${prop}`);
}
// Feld einer Regel, wenn TrackTab sie bearbeiten kann, sonst null (bleibt, wie sie ist).
function rbSmartFieldOf(rule) {
  const f = RB_SMART_FIELDS.find(x => x.prop === rule.prop && !x.open);
  if (!f || !RB_SMART_OPS[f.kind].some(o => o[0] === rule.op)) return null;
  return (rule.op === 6 || rule.op === 7) && !RB_SMART_UNITS.includes(rule.unit) ? null : f;
}
// Auswahl der Felder: erst, was Rekordbox kennt, darunter gesperrt der Rest mit Grund.
function rbSmartFieldGroups() {
  const byLabel = (a, b) => cmpText(a.label, b.label);
  const known = new Set(RB_SMART_FIELDS.map(f => f.key).filter(Boolean));
  const own = open => RB_SMART_FIELDS.filter(f => !!f.open === open)
    .map(f => ({value: f.prop, label: rbSmartLabel(f.prop)})).sort(byLabel);
  return [
    {label: t("rbsmart.group_known"), locked: false, items: own(false)},
    {label: t("rbsmart.group_unknown"), locked: true,
     items: smartFields().filter(f => !known.has(f.key)).map(f => ({value: `x-${f.key}`, label: f.label})).sort(byLabel)},
    {label: t("rbsmart.group_open"), locked: true, items: own(true)},
  ];
}
function rbSmartNewRule(prop, options) {
  const f = RB_SMART_FIELDS.find(x => x.prop === prop), op = RB_SMART_OPS[f.kind][0][0];
  const first = f.kind === "key" ? options.keys[0] : f.kind === "mytag" ? (options.mytags[0] || {}).id
    : f.kind === "rating" ? "5" : f.kind === "color" ? "0" : "";
  return {prop, op, unit: op === 6 ? "day" : "", left: op === 6 ? "30" : first || "", right: ""};
}
// Neuer Operator: der Wert bleibt, solange er noch dieselbe Art hat.
function rbSmartSetOp(rule, op) {
  const span = x => x === 6 || x === 7;
  if (span(op) !== span(rule.op)) Object.assign(rule, span(op) ? {left: "30", unit: "day"} : {left: "", unit: ""});
  // Rekordbox fuellt ein ungenutztes rechtes Feld teils mit "0": nie als Obergrenze zeigen.
  if (op !== 5 || rule.op !== 5) rule.right = "";
  rule.op = op;
}

function rbSmartRowHtml(rule, i, options) {
  const buttons = `<button type="button" class="rulebtn" data-ruleadd="${i}" title="${esc(t("smart.add_rule"))}">+</button>
    <button type="button" class="rulebtn" data-ruledel="${i}" title="${esc(t("smart.remove_rule"))}">&minus;</button>`;
  const field = rbSmartFieldOf(rule);
  if (!field) {
    // In Rekordbox angelegt, hier nicht bearbeitbar: bleibt beim Speichern unveraendert.
    return `<div class="rulerow"><span class="rulekept">${SVG(LUCIDE_ICONS.lock)}<b>${esc(rbSmartLabel(rule.prop))}</b> ${
      esc([rule.left, rule.right].filter(Boolean).join(" – "))} <span>${esc(t("rbsmart.kept"))}</span></span>${buttons}</div>`;
  }
  const opt = (value, label, on, off) => `<option value="${esc(value)}"${on ? " selected" : ""}${off ? " disabled" : ""}>${esc(label)}</option>`;
  const shown = side => field.kind === "bpm" && rule[side] !== "" ? rule[side] / 100 : rule[side];
  const input = (type, side) => `<input class="ruleval" type="${type}"${type === "number" ? ` min="0" step="${field.kind === "bpm" ? "0.01" : "1"}"` : ""} data-rulevalue="${i}" data-side="${side}" value="${esc(shown(side))}">`;
  const pick = (list, side) => `<select class="ruleval" data-rulevalue="${i}" data-side="${side}">${list.some(o => o.id === rule[side]) ? ""
    : opt(rule[side], t("rbsmart.value_missing"), true)}${list.map(o => opt(o.id, o.name, o.id === rule[side])).join("")}</select>`;
  const span = rule.op === 6 || rule.op === 7;
  let value;
  if (field.kind === "rating") {
    const stars = [0, 1, 2, 3, 4, 5].map(n => ({id: String(n), name: n ? "★".repeat(n) : t("rbsmart.no_rating")}));
    value = pick(stars, "left") + (rule.op === 5 ? `<span class="ruleunit">${esc(t("rbsmart.and"))}</span>${pick(stars, "right")}` : "");
  } else if (field.kind === "color") {
    value = pick([{id: "0", name: t("rbsmart.no_color")}, ...options.colors], "left");
  } else if (field.kind === "key" || field.kind === "mytag") {
    const list = field.kind === "key" ? options.keys.map(k => ({id: k, name: k})) : options.mytags;
    const missing = list.some(o => o.id === rule.left) ? ""
      : opt(rule.left, rule.left && field.kind === "key" ? rule.left : t("rbsmart.value_missing"), true);
    const groups = [...new Set(list.map(o => o.group || ""))];
    value = `<select class="ruleval" data-rulevalue="${i}" data-side="left">${missing}${groups.map(g => {
      const items = list.filter(o => (o.group || "") === g).map(o => opt(o.id, o.name, o.id === rule.left)).join("");
      return g ? `<optgroup label="${esc(g)}">${items}</optgroup>` : items;
    }).join("")}</select>`;
  } else {
    const type = span || field.kind === "num" || field.kind === "bpm" ? "number" : field.kind === "date" ? "date" : "text";
    value = input(type, "left") + (rule.op === 5 ? `<span class="ruleunit">${esc(t("rbsmart.and"))}</span>${input(type, "right")}` : "")
      + (span ? `<select data-ruleunit="${i}">${RB_SMART_UNITS.map(u => opt(u, t(`rbsmart.unit_${u}`), u === rule.unit)).join("")}</select>` : "");
  }
  return `<div class="rulerow">
    <select class="rulefield" data-rulefield="${i}">${rbSmartFieldGroups().map(g =>
      `<optgroup label="${esc(g.label)}">${g.items.map(o => opt(o.value, o.label, o.value === rule.prop, g.locked)).join("")}</optgroup>`).join("")}</select>
    <select class="ruleop" data-ruleop="${i}">${RB_SMART_OPS[field.kind].map(([op, label]) => opt(op, t(label), op === rule.op)).join("")}</select>
    <span class="ruleval-wrap rulevals">${value}</span>
    ${field.unit ? `<span class="ruleunit">${esc(t(field.unit))}</span>` : ""}
    ${buttons}
  </div>`;
}

// node = null: neue Smart Playlist im Ordner parentId (null = oberste Ebene).
async function openRbSmartDialog(node, parentId = null) {
  if (node && node.preview) { note(t("rbplan.copy_waits"), "soft"); return; }
  let options;
  try {
    // Eben angelegt: warten, bis die Warteschlange ihre echte Kennung kennt.
    while (rbOpenJobs().length) await new Promise(r => setTimeout(r, 100));
    const id = node ? `?id=${encodeURIComponent(rbShownId(node.id))}` : "";
    options = await fetch(`/api/rekordbox-smart${id}`, {cache: "no-store"}).then(r => r.json());
    if (!options.ok) throw new Error(options.error || "?");
  } catch (err) { note(t("rbsmart.load_failed", {error: err.message}), true); return; }

  const el = id => document.getElementById(id), ov = el("rulesOverlay"), base = options.rules;
  let rules = base ? base.conditions.map(c => ({...c})) : [rbSmartNewRule("genre", options)];
  const limitIds = ["rulesLimitOn", "rulesLimitValue", "rulesLimitKind", "rulesLimitBy"], limit = ov.querySelector(".ruleslimit");
  const spec = () => ({match: el("rulesMatch").value, conditions: rules});

  el("rulesTitle").textContent = t(node ? "rbsmart.title_edit" : "rbsmart.title_new");
  el("rulesName").value = node ? node.name : "";
  el("rulesMatch").value = base ? base.match : "all";
  el("rulesLimitOn").checked = false;
  limitIds.forEach(id => { el(id).disabled = true; });
  limit.classList.add("off", "locked");
  ov.classList.add("rbrules");
  limit.title = t("rbsmart.no_limit");
  el("rulesHint").textContent = t("rbsmart.hint");
  el("rulesHint").hidden = false;

  let count = null, asked = 0, timer = 0;
  const drawPreview = () => {
    clearTimeout(timer);
    const mine = ++asked;
    timer = setTimeout(async () => {
      const data = await rbPost("/api/rekordbox-smart-count", {rules: spec(), base}).catch(() => ({count: null}));
      if (mine !== asked) return;
      count = data.count;
      el("rulesPreview").textContent = data.invalid || (count == null ? t("rbsmart.preview_none") : t("rbsmart.preview", {
        count: count.toLocaleString("de-DE"), track_word: t(count === 1 ? "tree.track_singular" : "tree.track_plural")}));
    }, 250);
  };
  const draw = () => {
    const host = el("rulesRows");
    host.innerHTML = rules.map((r, i) => rbSmartRowHtml(r, i, options)).join("")
      + (rules.some(r => r.prop === "bpm" && r.op === 1) ? `<div class="fieldhint">${esc(t("rbsmart.bpm_exact"))}</div>` : "");
    host.querySelectorAll("[data-rulefield]").forEach(x => x.onchange = () => {
      rules[+x.dataset.rulefield] = rbSmartNewRule(x.value, options);
      draw();
    });
    host.querySelectorAll("[data-ruleop]").forEach(x => x.onchange = () => { rbSmartSetOp(rules[+x.dataset.ruleop], +x.value); draw(); });
    host.querySelectorAll("[data-ruleunit]").forEach(x => x.onchange = () => { rules[+x.dataset.ruleunit].unit = x.value; drawPreview(); });
    host.querySelectorAll("[data-rulevalue]").forEach(x => {
      const rule = rules[+x.dataset.rulevalue];
      x.oninput = x.onchange = () => {
        rule[x.dataset.side] = rule.prop === "bpm" && x.value !== "" ? String(Math.round(x.value * 100)) : x.value;
        drawPreview();
      };
      if (rule.prop === "genre") attachAutocomplete(x, "ge");
    });
    host.querySelectorAll("[data-ruleadd]").forEach(x => x.onclick = () => {
      rules.splice(+x.dataset.ruleadd + 1, 0, rbSmartNewRule("artist", options));
      draw();
    });
    host.querySelectorAll("[data-ruledel]").forEach(x => x.onclick = () => {
      if (rules.length > 1) { rules.splice(+x.dataset.ruledel, 1); draw(); }
    });
    drawPreview();
  };
  draw();
  el("rulesMatch").onchange = drawPreview;

  const close = () => {
    ov.style.display = "none";
    document.onkeydown = null;
    clearTimeout(timer); asked++;
    // Derselbe Dialog dient den eigenen Listen: alles Gesperrte wieder freigeben.
    limitIds.forEach(id => { el(id).disabled = false; });
    limit.classList.remove("off", "locked");
    ov.classList.remove("rbrules");
    limit.removeAttribute("title");
    el("rulesHint").hidden = true;
  };
  el("rulesNo").onclick = close;
  el("rulesYes").onclick = async () => {
    const name = el("rulesName").value.trim();
    if (!name) { note(t("tree.name_required"), "soft"); return; }
    // Vor dem Schliessen pruefen, sonst waere die Eingabe weg.
    const check = await rbPost("/api/rekordbox-smart-count", {rules: spec(), base}).catch(err => ({invalid: err.message}));
    if (check.invalid) { note(check.invalid, "soft"); return; }
    if (ov.style.display === "none") return;             // zweiter Klick
    count = check.count;
    close();
    if (node) await rbSaveSmart(node, name, base, spec(), count);
    else await rbCreateSmart(parentId, name, spec(), count);
  };
  document.onkeydown = ev => { if (ev.key === "Escape") close(); };
  ov.style.display = "flex";
  if (!node) el("rulesName").focus();
}

async function rbCreateSmart(parentId, name, rules, count) {
  if (parentId) state.treeClosed = state.treeClosed.filter(id => id !== `rekordbox:${rbShownId(parentId)}`);
  state.treeClosed = state.treeClosed.filter(id => id !== EXT_SOURCES.rekordbox.root);
  const tmp = rbNewTmpId();
  await rbEnqueue({
    node: tmp, tmp, label: t("rbqueue.job_create", {name}),
    apply: nodes => extAddLocal(nodes, {id: rbShownId(tmp), parent: rbShownId(parentId), kind: "smart", count, name, seq: 1e9}),
    plan: () => ({op: "create", name, parent_id: rbShownId(parentId), tmp_id: tmp, rules}),
    run: session => extNodeEdit("rekordbox", {op: "create", name, parent_id: rbRealId(parentId), rules, session}),
    done: data => note(t("tree.created", {name: data.name || name})),
    failed: err => note(t("tree.create_failed", {error: err.message}), true, !!err.sticky),
  });
}

async function rbSaveSmart(node, name, base, rules, count) {
  if (JSON.stringify(rules) !== JSON.stringify(base)) {
    await rbEnqueue({
      node: node.id, touch: node.id, label: t("rbqueue.job_rules", {name: node.name}),
      apply: nodes => {
        const hit = nodes.find(n => String(n.id) === rbShownId(node.id));
        if (hit) hit.count = count;
      },
      plan: () => ({op: "rules", id: rbShownId(node.id), node_name: node.name, rules, base}),
      run: session => extNodeEdit("rekordbox", {op: "rules", id: rbRealId(node.id), rules, base, session}),
      done: () => note(t("smart.saved", {name})),
      failed: err => note(t("smart.save_failed", {error: err.message}), true, !!err.sticky),
    });
  }
  if (name !== node.name) await renameExtJob("rekordbox", node, name);
}
