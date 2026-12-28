// ── Suchen & Ersetzen + Ersetzungsregeln ─────────────────────────────────
// Laeuft wie generator.js/dj.js im selben <script> NACH app.js. app.js ruft
// ruleIssuesOf()/issueLabel() schon beim ersten render() auf, also bevor
// diese Datei ausgewertet ist: auf oberster Ebene deshalb nur
// Funktionsdeklarationen und var OHNE Startwert (siehe CLAUDE.md, generator.js).
//
// Die Treffer-Logik (parseReplaceTerms()/replaceInValue()) steht NUR hier --
// der Dialog, die Auffaelligkeiten "rule:<id>" (je Regel eine eigene
// Kategorie), die Vorschlaege im Tags-Dialog und die Einzelpruefungen nutzen
// dieselben zwei Funktionen. Der Server kennt die Syntax nicht;
// /api/tag-replace prueft nur, ob der alte Wert noch dem DB-Stand entspricht.

var REPLACE_RULES;        // gespeicherte Regeln (/api/settings -> replace_rules)
var RULE_COMPILED;        // {sig, rules: [{rule, terms}]} der aktiven Regeln
var RULE_EVAL_CACHE;      // WeakMap Zeile -> {sig, key, ev}, siehe ruleEval()
var RP;                   // offener Dialog
var RP_LAST;              // zuletzt gewaehlte Felder/Optionen (nur diese Sitzung)
var TAG_SYNC_QUEUE;       // Pfade fuer /api/tag-replace-finish (Quick Fix)
var tagSyncTimer;
var rrDraft;              // Entwurf im Einstellungs-Block

// Felder: Schluessel wie /api/tags bzw. tags.write_tags(), Zeilenschluessel
// wie TAGS_BULK_FIELD_MAP, Eingabefeld/Vorschlagsknopf des Tags-Dialogs.
function replaceFields() {
  return [
    {key: "title", rk: "t", input: "tagsTitle", sug: "tagsSuggestTitle"},
    {key: "artist", rk: "a", input: "tagsArtist", sug: "tagsSuggestArtist"},
    {key: "album", rk: "al", input: "tagsAlbum", sug: "tagsSuggestAlbum"},
    {key: "album_artist", rk: "aa", input: "tagsAlbumArtist", sug: "tagsSuggestAlbumArtist"},
    {key: "composer", rk: "cp", input: "tagsComposer", sug: "tagsSuggestComposer"},
    {key: "remixer", rk: "rx", input: "tagsRemixer", sug: "tagsSuggestRemixer"},
    {key: "label", rk: "lb", input: "tagsLabel", sug: "tagsSuggestLabel"},
    {key: "genre", rk: "ge", input: "tagsGenre", sug: "tagsSuggestGenre"},
    {key: "comment", rk: "cm", input: "tagsComment", sug: "tagsSuggestComment"},
  ];
}
// Eigene Tags (nur DB, nie in der Datei) sind ein zusaetzliches Feld hinter den Textfeldern.
var REPLACE_TAGS_KEY = "user_tags";
function replaceTextKeys() { return replaceFields().map(f => f.key); }
function replaceFieldKeys() { return [...replaceTextKeys(), REPLACE_TAGS_KEY]; }
function replaceFieldLabel(key) { return key === REPLACE_TAGS_KEY ? t("tags.user_tags") : t("field." + key); }
function replaceFieldsLabel(keys) {
  const all = replaceFieldKeys();
  if (all.every(k => keys.includes(k))) return t("replace.field_all");
  return all.filter(k => keys.includes(k)).map(replaceFieldLabel).join(", ");
}

// Optionen einer Suche bzw. Regel. Eine weitere Option kommt hier dazu (und in
// settings.validate_replace_rules() sowie ruleOpts()/replaceFold()); Dialog und
// Einstellungen zeichnen die Leiste aus dieser Liste. Alle stehen standardmaessig aus.
function replaceOptionDefs() {
  return [
    {key: "case", short: "Aa", label: t("replace.opt_case"), tip: t("replace.opt_case_tip")},
    {key: "accents", short: "é", label: t("replace.opt_accents"), tip: t("replace.opt_accents_tip")},
    {key: "bracket", short: "( )", label: t("replace.opt_bracket"), tip: t("replace.opt_bracket_tip")},
  ];
}

// ── Treffer-Logik ─────────────────────────────────────────────────────────
// Suchtext -> [{needle, mode}]. Komma trennt Begriffe (ausserhalb von
// Anfuehrungszeichen). Ohne Zeichen = ganzes Wort, „…“/"…" = genaue Phrase
// (ebenfalls ganzes Wort, darf Komma und Leerzeichen am Rand enthalten),
// *x* = Teilstueck, x* = Wortanfang, *x = Wortende.
function parseReplaceTerms(text) {
  const out = [];
  const OPEN = "„\"“", CLOSE = "“”\"";
  let cur = "", quoted = false, inQuote = false;
  const push = () => {
    let s = quoted ? cur : cur.trim();
    if (s) {
      let mode = "word";
      if (!quoted) {
        const lead = s.startsWith("*"), trail = s.endsWith("*") && s.length > 1;
        s = s.replace(/^\*+/, "").replace(/\*+$/, "");
        mode = lead && trail ? "part" : lead ? "suffix" : trail ? "prefix" : "word";
      }
      if (s) out.push({needle: s, mode});
    }
    cur = ""; quoted = false;
  };
  for (const ch of String(text || "")) {
    if (inQuote) {
      if (CLOSE.includes(ch)) inQuote = false; else cur += ch;
    } else if (OPEN.includes(ch) && !cur.trim()) {
      inQuote = true; quoted = true; cur = "";
    } else if (ch === ",") {
      push();
    } else if (!quoted) {
      cur += ch;
    }
  }
  push();
  return out;
}

// Gefaltete Kopie (klein, ohne Akzente -- je nach Schalter) mit Indexkarte
// zurueck ins Original: map[k] = Startindex des Originalzeichens, aus dem das
// k-te gefaltete Zeichen stammt; map[Laenge] = Laenge des Originals.
// Zeichenweise gefaltet, weil NFD/toLowerCase die Laenge aendern koennen.
function replaceFold(s, opts) {
  let out = "";
  const map = [];
  let i = 0;
  for (const ch of s) {
    let f = opts.caseSensitive ? ch : ch.toLowerCase();
    if (!opts.accentSensitive) f = foldDiacritics(f);
    for (let k = 0; k < f.length; k++) map.push(i);
    out += f;
    i += ch.length;
  }
  map.push(s.length);
  return {s: out, map};
}
function replaceFoldNeedle(s, opts) {
  let f = opts.caseSensitive ? s : s.toLowerCase();
  return opts.accentSensitive ? f : foldDiacritics(f);
}
function isWordChar(ch) { return !!ch && /[\p{L}\p{N}]/u.test(ch); }

// Option "Nur ganze Zusaetze" (opts.bracket): Treffer sind Klammern (…)/[…], deren
// Inhalt lueckenlos aus Suchbegriffen besteht ("(Official Video)"), und am Ende ein
// solcher Zusatz nach " - " bzw. " | " aus mindestens zwei Woertern (ein einzelnes
// Wort dahinter ist oft der Titel: "Artist - Video"). -> [[s, e]], aufsteigend.
function replaceBracketHits(value, terms, opts) {
  if (!/[(\[]|[-–|]\s/.test(value)) return [];
  const words = s => replaceFoldNeedle(s, opts).match(/[\p{L}\p{N}]+/gu) || [];
  const list = terms.map(x => ({w: words(x.needle), mode: x.mode})).filter(x => x.w.length);
  const fits = (tok, x, k) => {
    const left = k === 0 && (x.mode === "suffix" || x.mode === "part");
    const right = k === x.w.length - 1 && (x.mode === "prefix" || x.mode === "part");
    return left && right ? tok.includes(x.w[k]) : left ? tok.endsWith(x.w[k])
      : right ? tok.startsWith(x.w[k]) : tok === x.w[k];
  };
  // Zahl der Woerter, wenn sie sich ganz in Suchbegriffe zerlegen lassen, sonst 0.
  const covered = text => {
    const tok = words(text), ok = [true];
    for (let i = 0; i < tok.length; i++) {
      if (!ok[i]) continue;
      for (const x of list) {
        if (i + x.w.length <= tok.length && x.w.every((_, k) => fits(tok[i + k], x, k))) ok[i + x.w.length] = true;
      }
    }
    return ok[tok.length] ? tok.length : 0;
  };
  const hits = [];
  for (const m of value.matchAll(/[(\[]([^()\[\]]*)[)\]]/g)) {
    if (covered(m[1])) hits.push([m.index, m.index + m[0].length]);
  }
  let end = value.length, n = hits.length;
  while (n && !value.slice(hits[n - 1][1], end).trim()) end = hits[--n][0];
  const tail = value.slice(0, end).match(/[-–|]\s+([^-–|()\[\]]+)$/);
  if (tail && covered(tail[1]) > 1) hits.splice(n, 0, [tail.index, end]);
  return hits;
}
// Faellt ein Zusatz am Rand ersatzlos weg, gehen haengende Trenner mit
// ("Song - (HD)" -> "Song").
function trimHitEdges(value, hits) {
  const sep = /[\s\-–|,;:_]/;
  let edge = value.length;
  for (let i = hits.length - 1; i >= 0 && [...value.slice(hits[i][1], edge)].every(c => sep.test(c)); i--) {
    hits[i][1] = edge;
    edge = hits[i][0];
    while (edge > (i ? hits[i - 1][1] : 0) && sep.test(value[edge - 1])) edge--;
    hits[i][0] = edge;
  }
  edge = 0;
  for (let i = 0; i < hits.length && [...value.slice(edge, hits[i][0])].every(c => sep.test(c)); i++) {
    hits[i][0] = edge;
    edge = hits[i][1];
    while (edge < (i + 1 < hits.length ? hits[i + 1][0] : value.length) && sep.test(value[edge])) edge++;
    hits[i][1] = edge;
  }
}

// value -> {value, hits: [[s, e]] im Original, out: [[s, e]] im Ergebnis}.
// Treffer ueberlappen sich nicht; bei gleichem Start gewinnt der laengste
// Begriff ("ft." vor "ft"). Endet der Ersatz auf ein Satzzeichen, das direkt
// hinter dem Treffer schon steht, wird es mitgenommen ("ft" -> "feat." in
// "ft. X" ergibt "feat. X", nicht "feat.. X"). Ein leerer Ersatz entfernt den
// Treffer samt EINEM angrenzenden Leerzeichen, wenn sonst zwei aufeinander
// stuenden ("Song (Original Mix) X" -> "Song X"). Leerzeichen am Rand des Ersatzes
// verdoppeln vorhandene nicht, und ein Trenner (Leerzeichen auf beiden Seiten,
// " - ") entfaellt am Anfang und Ende des Werts ("__Song" -> "Song").
function replaceInValue(value, terms, repl, opts) {
  value = String(value || "");
  if (!value || !terms.length) return {value, hits: [], out: []};
  opts = opts || {};
  const found = opts.bracket ? replaceBracketHits(value, terms, opts) : [];
  if (opts.bracket && found.length && !repl) trimHitEdges(value, found);
  // Reine Zeichen-Begriffe ("_") ohne Vorkommen: gar nicht erst falten.
  const plain = !opts.bracket && terms.some(x => /[\p{L}\p{N}]/u.test(x.needle) || value.includes(x.needle));
  const hay = plain ? replaceFold(value, opts) : null;
  for (const term of plain ? terms : []) {
    const needle = replaceFoldNeedle(term.needle, opts);
    if (!needle) continue;
    const startWord = isWordChar(term.needle[0]), endWord = isWordChar(term.needle[term.needle.length - 1]);
    let from = 0;
    while (true) {
      const k = hay.s.indexOf(needle, from);
      if (k < 0) break;
      from = k + 1;
      const s = hay.map[k], e = hay.map[k + needle.length];
      const checkStart = term.mode === "word" || term.mode === "prefix";
      const checkEnd = term.mode === "word" || term.mode === "suffix";
      if (checkStart && startWord && isWordChar(value[s - 1])) continue;
      if (checkEnd && endWord && isWordChar(value[e])) continue;
      found.push([s, e]);
    }
  }
  if (!found.length) return {value, hits: [], out: []};
  found.sort((a, b) => a[0] - b[0] || (b[1] - b[0]) - (a[1] - a[0]));
  const hits = [];
  let last = -1;
  for (const h of found) if (h[0] >= last) { hits.push(h); last = h[1]; }
  const tail = repl.slice(-1);
  const padL = /^\s/.test(repl), padR = /\s$/.test(repl);
  let res = "", pos = 0;
  const out = [];
  for (const h of hits) {
    let e = h[1];
    if (tail && !isWordChar(tail) && tail.trim() && value[e] === tail) e++;
    res += value.slice(pos, h[0]);
    if (!repl && /\s/.test(value[e] || "") && (!res || /\s$/.test(res))) e++;
    let ins = repl;
    if (padL && padR && repl.trim() && (!res.trim() || !value.slice(e).trim())) ins = "";
    if (padL && (!res || /\s$/.test(res))) ins = ins.replace(/^\s+/, "");
    if (padR) while (/\s/.test(value[e] || "")) e++;
    out.push([res.length, res.length + ins.length]);
    res += ins;
    pos = e;
    h[1] = e;
  }
  res += value.slice(pos);
  return {value: res, hits, out};
}

// ── Gespeicherte Regeln ──────────────────────────────────────────────────
// Alte Regeln hatten ein einzelnes 'field' ("all" = alle); jetzt eine Liste.
function normalizeRule(r) {
  let fields = Array.isArray(r.fields) ? r.fields : null;
  if (!fields) fields = !r.field || r.field === "all" ? replaceTextKeys() : [r.field];
  return {id: r.id || "", name: r.name || "", on: r.on !== false, terms: r.terms || "", fields,
          replace: r.replace || "", ...ruleOptionValues(r)};
}
// {case, accents, bracket} einer Regel bzw. der Dialog-Auswahl.
function ruleOptionValues(r) { return Object.fromEntries(replaceOptionDefs().map(o => [o.key, !!r[o.key]])); }
function sameRuleOptions(a, b) { return replaceOptionDefs().every(o => !!a[o.key] === !!b[o.key]); }
// Anzeigename einer mitgelieferten Regel (config.standard_replace_rules()), sonst "".
function standardRuleName(rule) {
  const key = "rule." + rule.id;
  return String(rule.id || "").startsWith("std_") && key in STRINGS ? t(key) : "";
}
// Titel einer Regel: der eigene, sonst der mitgelieferte, sonst "" (dann stehen
// ueberall die Suchbegriffe).
function ruleTitle(rule) { return String(rule.name || "").trim() || standardRuleName(rule); }
function replaceRules() { return Array.isArray(REPLACE_RULES) ? REPLACE_RULES : []; }
function ruleOpts(rule) { return {caseSensitive: !!rule.case, accentSensitive: !!rule.accents, bracket: !!rule.bracket}; }
function compiledRules() {
  const active = replaceRules().filter(r => r.on && r.terms && r.fields.length);
  const sig = JSON.stringify(active);
  if (!RULE_COMPILED || RULE_COMPILED.sig !== sig) {
    RULE_COMPILED = {sig, rules: active.map(rule => ({rule, terms: parseReplaceTerms(rule.terms)}))};
  }
  return RULE_COMPILED;
}
function ruleLabel(rule) {
  return ruleTitle(rule) ||
    `${rule.terms} → ${rule.replace || t("replace.remove_label")} (${replaceFieldsLabel(rule.fields)})`;
}

// Auffaelligkeit je Regel: Code "rule:<id>", eigene Kategorie in der Liste
// "Auffaelligkeiten" (Bubble-Reihe, Sortierung, Ignorieren). Quick Fix ist
// immer moeglich.
function isRuleCode(code) { return typeof code === "string" && code.startsWith("rule:"); }
function isAutoFixCode(code) { return AUTO_FIXABLE_TAG_ISSUE_CODES.has(code) || isRuleCode(code); }
function issueLabel(code) {
  if (!isRuleCode(code)) return t("tagissue." + code);
  const rule = replaceRules().find(r => r.id === code.slice(5));
  return rule ? t("tagissue.rule", {rule: ruleTitle(rule) || `${rule.terms} → ${rule.replace || t("replace.remove_label")}`})
              : t("tagissue.rule_unknown");
}

// Alle aktiven Regeln nacheinander auf EINEN Wert (so schreibt es auch der
// Quick Fix): -> {value, rules: [wirksame Regeln]}. Ein Ergebnis ohne Inhalt
// zaehlt nicht (das Feld bliebe leer). 'allow' (Set von Regel-IDs) grenzt auf
// diese Regeln ein (Quick Fix einer einzelnen Auffaelligkeit, quickFixPlan()).
function applyRulesToValue(value, field, row, allow) {
  let cur = String(value || "").trim();
  const orig = cur;
  const used = [];
  for (const {rule, terms} of compiledRules().rules) {
    if (!rule.fields.includes(field)) continue;
    if (allow && !allow.has(rule.id)) continue;
    if (row && issueIgnored(row, "rule:" + rule.id)) continue;       // am Track ignorierte Regel
    const res = replaceInValue(cur, terms, rule.replace || "", ruleOpts(rule));
    const nv = res.value.trim();
    if (res.hits.length && nv && nv !== cur) { cur = nv; used.push(rule); }
  }
  const changed = cur !== orig;
  return {value: changed ? cur : String(value || ""), rules: changed ? used : []};
}
// Je Zeile: {fields: {feld: neu} nach ALLEN Regeln | null, tags: [{old, new}] der eigenen
// Tags nach ALLEN Regeln | null, issues: [je Regel eine]}. Eine Meldung traegt die Aenderungen
// NUR dieser Regel: fields (Textfelder) und tagChanges ([{orig, new}], orig = Tag in der DB).
//
// Gemerkt je Zeilenobjekt, gueltig solange Regeln (sig) UND der gelesene Inhalt
// der Zeile (key: Textfelder + eigene Tags) gleich sind. Frueher hing der Eintrag
// nur an den Regeln, deshalb verwarf jede Zeilenaenderung (invalidateFieldValueCache(),
// neue eigene Tags, Einzelpruefungen) den ganzen Speicher -- das naechste Zaehlen
// der Auffaelligkeiten im Seitenbaum kostete dann ~250 ms (6 Regeln, 11.073 Zeilen),
// beim Seitenstart zweimal. Jetzt rechnet nur neu, was sich wirklich geaendert hat.
function ruleRowKey(r, fields) {
  const tags = USER_TAGS.get(r.p);
  let key = tags && tags.length ? tags.join("\u0001") : "";
  for (const f of fields) key += "\u0002" + (r[f.rk] || "");
  return key;
}
function ruleEval(r) {
  const none = {fields: null, tags: null, issues: []};
  if (!r || r.gone || r.ext || !r.p) return none;
  const compiled = compiledRules();
  const sig = compiled.sig;
  if (!compiled.rules.length) return none;
  const fields = replaceFields();
  const key = ruleRowKey(r, fields);
  if (!RULE_EVAL_CACHE) RULE_EVAL_CACHE = new WeakMap();
  const hit = RULE_EVAL_CACHE.get(r);
  if (hit && hit.sig === sig && hit.key === key) return hit.ev;
  let running = null, runTags = null;
  const issues = [];
  for (const {rule, terms} of compiled.rules) {
    let own = null, ownTags = null;
    for (const f of fields) {
      if (!rule.fields.includes(f.key)) continue;
      const cur = running && f.key in running ? running[f.key] : (r[f.rk] || "").trim();
      if (!cur) continue;
      const res = replaceInValue(cur, terms, rule.replace || "", ruleOpts(rule));
      const nv = res.value.trim();
      if (!res.hits.length || !nv || nv === cur) continue;
      (running = running || {})[f.key] = nv;
      (own = own || {})[f.key] = nv;
    }
    if (rule.fields.includes(REPLACE_TAGS_KEY)) {
      const base = runTags || (USER_TAGS.get(r.p) || []).map(tag => ({orig: tag, cur: tag}));
      for (const e of base) {
        const res = replaceInValue(e.cur, terms, rule.replace || "", ruleOpts(rule));
        const nv = res.value.trim().replace(/\s+/g, " ");
        if (!res.hits.length || !nv || nv === e.cur) continue;
        e.cur = nv;
        (ownTags = ownTags || []).push({orig: e.orig, new: nv});
      }
      if (ownTags) runTags = base;
    }
    if (own || ownTags) {
      issues.push({code: "rule:" + rule.id, field: own ? Object.keys(own)[0] : REPLACE_TAGS_KEY,
                   fields: own || {}, tagChanges: ownTags || []});
    }
  }
  const tags = runTags ? runTags.filter(e => e.cur !== e.orig).map(e => ({old: e.orig, new: e.cur})) : null;
  const ev = running || (tags && tags.length) ? {fields: running, tags: tags && tags.length ? tags : null, issues} : none;
  RULE_EVAL_CACHE.set(r, {sig, key, ev});
  return ev;
}
function ruleFieldsFor(r) { return ruleEval(r).fields; }
function ruleIssuesOf(r) { return ruleEval(r).issues; }
// Felder fuer den Quick Fix: nur Regeln, deren Meldung an diesem Track nicht ignoriert ist.
function ruleFixFields(r) {
  let out = null;
  for (const i of ruleEval(r).issues) {
    if (issueIgnored(r, i.code)) continue;
    if (Object.keys(i.fields).length) out = Object.assign(out || {}, i.fields);
  }
  return out;
}
// Eigene-Tags-Aenderungen derselben Regeln: [{old, new}] (je urspruenglichem Tag der letzte Stand).
function ruleFixTags(r) {
  const byOrig = new Map();
  for (const i of ruleEval(r).issues) {
    if (issueIgnored(r, i.code)) continue;
    for (const c of i.tagChanges) byOrig.set(c.orig, c.new);
  }
  return byOrig.size ? [...byOrig].map(([old, nv]) => ({old, new: nv})) : null;
}
function ruleFixCodes(r) { return ruleEval(r).issues.filter(i => !issueIgnored(r, i.code)).map(i => i.code); }
// Tag-Aenderungen eines Tracks schreiben (nur Datenbank, nichts geht an Datei, Music.app oder Rekordbox).
async function applyRuleTags(r, changes) {
  await saveUserTags({paths: [r.p], add: changes.map(c => c.new), remove: changes.map(c => c.old)});
}

// Vorschlag des Tags-Dialogs: Regeln auf den Server-Vorschlag bzw. den
// aktuellen Feldinhalt. -> {value, rules} oder null.
function tagsRuleSuggestion(field, base, row) {
  if (!compiledRules().rules.length || !base) return null;
  const res = applyRulesToValue(base, field, row);
  return res.rules.length ? res : null;
}

function adoptReplaceRules(rules) {
  REPLACE_RULES = Array.isArray(rules) ? rules.map(normalizeRule) : [];
  RULE_COMPILED = null;
}
async function postReplaceRules(rules) {
  const res = await fetch("/api/replace-rules", {method: "POST",
    headers: {"Content-Type": "application/json"}, body: JSON.stringify({rules})});
  const data = await res.json();
  if (!data.ok) throw new Error(data.error || t("error.unknown"));
  adoptReplaceRules(data.replace_rules);
  // Geloeschte bzw. in Suchbegriff/Ersatz geaenderte Regeln: der Server hat deren
  // Ignorierungen entfernt (settings.stale_rule_codes()), hier dasselbe nachziehen.
  const cleared = new Set(Array.isArray(data.ignored_cleared) ? data.ignored_cleared : []);
  if (cleared.size) {
    for (const [p, set] of [...IGN_ISSUES]) {
      for (const c of cleared) set.delete(c);
      if (!set.size) IGN_ISSUES.delete(p);
    }
    albumOpenCache = null;
    if (state.tagIssueFilter === ISSUE_FILTER_IGNORED && !DATA.some(r => !r.removed && issueFilterHit(r, ISSUE_FILTER_IGNORED)))
      state.tagIssueFilter = null;
  }
  if (state.tagIssueFilter && isRuleCode(state.tagIssueFilter)) state.tagIssueFilter = null;
  if (typeof updateCards === "function") updateCards();
  render();
  if (typeof updateDropHeadButtons === "function") updateDropHeadButtons();
  return REPLACE_RULES;
}

// ── Chips (Felder, Optionen) -- Dialog und Einstellungen ─────────────────
function rpChipHtml(attrs, label, pressed, tip, short) {
  return `<button type="button" class="rpchip${pressed ? " on" : ""}" ${attrs} aria-pressed="${pressed}"` +
    `${tip ? ` title="${esc(tip)}"` : ""}>${short ? `<span class="rpchipk">${esc(short)}</span>` : ""}${esc(label)}</button>`;
}
// kind: Attributpraefix (rpf/rpo im Dialog, rrf/rro in den Einstellungen).
function fieldChipsHtml(kind, selected) {
  const keys = replaceFieldKeys();
  const all = keys.every(k => selected.includes(k));
  return rpChipHtml(`data-${kind}-all="1"`, t("replace.field_all"), all, t("replace.field_all_tip")) +
    `<span class="rpchipsep"></span>` +
    keys.map(k => rpChipHtml(`data-${kind}="${k}"`, replaceFieldLabel(k), selected.includes(k))).join("");
}
function optionChipsHtml(kind, values) {
  return replaceOptionDefs().map(o => rpChipHtml(`data-${kind}="${o.key}"`, o.label, !!values[o.key], o.tip, o.short)).join("");
}
// Auswahl nach einem Klick auf einen Feld-Chip: -> neue Liste (Reihenfolge der Felder).
function toggleFieldSelection(selected, el, kind) {
  const keys = replaceFieldKeys();
  if (el.hasAttribute(`data-${kind}-all`)) return keys.every(k => selected.includes(k)) ? [] : keys.slice();
  const key = el.getAttribute(`data-${kind}`);
  const set = new Set(selected);
  if (set.has(key)) set.delete(key); else set.add(key);
  return keys.filter(k => set.has(k));
}

// ── Abgleich nach dem Schreiben (Music.app + Rekordbox) ──────────────────
// Quick Fix einer Regel schreibt ueber /api/tags; Music.app laeuft dort ueber
// noteMusicTagQueued(), Rekordbox holt dieser gebuendelte Aufruf nach.
function noteTagSync(path) {
  if (!apiMode) return;
  if (!TAG_SYNC_QUEUE) TAG_SYNC_QUEUE = new Set();
  TAG_SYNC_QUEUE.add(path);
  clearTimeout(tagSyncTimer);
  tagSyncTimer = setTimeout(() => {
    const paths = [...TAG_SYNC_QUEUE];
    TAG_SYNC_QUEUE.clear();
    runTagSync(paths, true);
  }, 1500);
}
async function runTagSync(paths, quiet) {
  if (!paths.length) return null;
  try {
    const res = await fetch("/api/tag-replace-finish", {method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({paths, session: `tag-replace-${Date.now()}`})});
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || t("error.unknown"));
    const m = data.music;
    if (m) {
      if (applyMovedPaths(m.relinked)) { clearUndoStacks(); updateCards(); render(); }
      watchMusicLateMoves(m.late);
      if (m.error) note(t("toast.music_tags_failed", {error: m.error}), "soft");
      else if (m.missing && m.missing.length) note(t("toast.music_tags_missing", {count: m.missing.length}), "soft");
    }
    const rb = data.rekordbox;
    if (rb) {
      await reloadTagsAfterPull();
      if (rb.error) note(t("replace.rb_failed", {error: rb.error}), "soft");
      else if (rb.queued) noteRekordboxQueued({running: true, queued: rb.queued, pending: rb.pending}, quiet);
    }
    return data;
  } catch (err) {
    note(t("replace.sync_failed", {error: err.message}), "soft");
    return null;
  }
}

// ── Dialog ───────────────────────────────────────────────────────────────
function openReplaceDialog() {
  if (!apiMode) return;
  const rows = exportRows().filter(r => !r.ext && !r.removed && r.p);
  RP = {mode: "search", rows, isDrop: false, groups: [], unchecked: new Set(), blocked: {}, skippedIgnored: 0,
        fields: RP_LAST ? RP_LAST.fields.slice() : replaceFieldKeys(),
        options: RP_LAST ? {...RP_LAST.options} : {case: false, accents: false}};
  showReplaceDialog();
  fetchWriteBlockers(rows.filter(r => !r.gone).map(r => r.p)).then(b => {
    if (!RP || RP.rows !== rows) return;
    RP.blocked = b || {};
    computeReplace();
  });
}
// Einzelpruefungen: aktive Regeln UND die beim Import geltenden Auffaelligkeiten (siehe
// DROP_ISSUE_CODES/DROP_SUGGEST_CODES in app.js) auf die Auswahl -- dieselbe Vorschau wie der
// Quick Fix (quickFixPlan() rechnet Datei-Fix, Vorschlaege, Tonart und Regeln), danach optional
// umbenennen.
function openReplaceRulesForDrops(rows) {
  openQuickFixPreview(rows, {isDrop: true});
}

function renderReplaceChips() {
  document.getElementById("replaceFieldChips").innerHTML = fieldChipsHtml("rpf", RP.fields);
  document.getElementById("replaceOptionChips").innerHTML = optionChipsHtml("rpo", RP.options);
}
function renderReplaceScope() {
  const n = RP.rows.length.toLocaleString("de-DE");
  let text = RP.mode === "fix"
    ? (RP.codes && RP.codes.size === 1 ? t("fixprev.scope_code", {count: n, issue: issueLabel([...RP.codes][0])})
       : t(RP.isDrop ? "fixprev.scope_drops" : "fixprev.scope", {count: n}))
    : t(state.selected.size ? "replace.scope_selection" : "replace.scope_list", {count: n});
  if (RP.total > RP.rows.length) text += " · " + t("fixprev.scope_part", {total: RP.total.toLocaleString("de-DE")});
  if (RP.skippedRows) text += " · " + t("fixprev.scope_skipped", {count: RP.skippedRows.toLocaleString("de-DE")});
  if (RP.skippedIgnored) text += " · " + t("replace.scope_ignored", {count: RP.skippedIgnored.toLocaleString("de-DE")});
  document.getElementById("replaceScope").textContent = text;
}
function showReplaceDialog() {
  const ov = document.getElementById("replaceOverlay");
  const fix = RP.mode === "fix", drops = fix && RP.isDrop;
  document.getElementById("replaceTitleIcon").innerHTML = drops ? ICONS.replaceAll : fix ? ICONS.sparkles : ICONS.replaceAll;
  document.getElementById("replaceTitle").textContent = t(drops ? "fixprev.title_drops" : RP.library ? "fixprev.title_comment" : fix ? "fixprev.title" : "replace.title");
  document.getElementById("replaceInputs").hidden = RP.mode !== "search";
  document.getElementById("replaceRuleTools").hidden = RP.mode !== "search";
  // Einzelpruefungen: danach umbenennen (wie frueher beim Anwenden der Regeln).
  document.getElementById("replaceRenameRow").hidden = !drops;
  // Syntaxhilfe: "?" hinter dem Label "Suchen", der Text kommt als Tooltip (wie die ? in den Einstellungen).
  const help = document.getElementById("replaceSyntaxHelp");
  help.innerHTML = ICONS.helpQ;
  help.title = t("replace.syntax");
  help.setAttribute("aria-label", t("replace.syntax_toggle"));
  document.querySelector("#replaceSaveRule .btnicon").innerHTML = SVG(LUCIDE_ICONS["bookmark-plus"]);
  renderReplaceChips();
  renderRuleLoadSelect();
  renderReplaceScope();
  for (const id of ["replaceFind", "replaceWith"]) document.getElementById(id).oninput = scheduleReplaceCompute;
  document.getElementById("replaceFieldChips").onclick = e => {
    const el = e.target.closest(".rpchip");
    if (!el) return;
    RP.fields = toggleFieldSelection(RP.fields, el, "rpf");
    rememberReplaceChoice();
    renderReplaceChips(); computeReplace();
  };
  document.getElementById("replaceOptionChips").onclick = e => {
    const el = e.target.closest(".rpchip");
    if (!el) return;
    const key = el.dataset.rpo;
    RP.options[key] = !RP.options[key];
    rememberReplaceChoice();
    renderReplaceChips(); computeReplace();
  };
  document.getElementById("replaceAll").onclick = () => { RP.unchecked.clear(); renderReplaceList(); };
  document.getElementById("replaceNone").onclick = () => {
    for (const g of RP.groups) for (const it of g.items) if (it.status === "ok") RP.unchecked.add(it.key);
    renderReplaceList();
  };
  document.getElementById("replaceList").onclick = onReplaceListClick;
  document.getElementById("replaceSaveRule").onclick = saveRuleFromDialog;
  document.getElementById("replaceLoadRule").onchange = e => {
    const rule = replaceRules().find(r => r.id === e.target.value);
    e.target.value = "";
    if (!rule) return;
    document.getElementById("replaceFind").value = rule.terms;
    document.getElementById("replaceWith").value = rule.replace || "";
    RP.fields = rule.fields.slice();
    RP.options = ruleOptionValues(rule);
    rememberReplaceChoice();
    renderReplaceChips(); computeReplace();
  };
  document.getElementById("replaceCancel").onclick = closeReplaceDialog;
  document.getElementById("replaceGo").onclick = runReplace;
  ov.style.display = "flex";
  document.onkeydown = replaceKeys;
  computeReplace();
  if (RP.mode === "search") setTimeout(() => document.getElementById("replaceFind").focus(), 30);
}
function rememberReplaceChoice() {
  if (RP && RP.mode === "search") RP_LAST = {fields: RP.fields.slice(), options: {...RP.options}};
}
function replaceKeys(e) { if (e.key === "Escape") closeReplaceDialog(); }
function closeReplaceDialog() {
  document.getElementById("replaceOverlay").style.display = "none";
  document.getElementById("replaceList").innerHTML = "";
  document.onkeydown = null;
  RP = null;
}
function renderRuleLoadSelect() {
  const sel = document.getElementById("replaceLoadRule");
  const rules = replaceRules();
  sel.innerHTML = `<option value="">${esc(t("replace.load_rule"))}</option>` +
    rules.map(r => `<option value="${esc(r.id)}">${esc(ruleLabel(r))}</option>`).join("");
  sel.disabled = !rules.length;
}

function scheduleReplaceCompute() {
  clearTimeout(RP && RP.timer);
  if (RP) RP.timer = setTimeout(computeReplace, 150);
}
function dialogSearchSpec() {
  return {
    terms: parseReplaceTerms(document.getElementById("replaceFind").value),
    text: document.getElementById("replaceFind").value.trim(),
    repl: document.getElementById("replaceWith").value,
    fields: RP.fields,
    opts: ruleOpts(RP.options),
  };
}
// Entspricht die Suche im Dialog einer gespeicherten Regel (Suchen, Ersetzen, Felder, Optionen),
// gilt deren Ignorieren: Tracks, an denen die Regel unter Auffaelligkeiten ignoriert ist, bleiben aussen vor.
function matchingSavedRule(spec) {
  if (!spec.text) return null;
  return replaceRules().find(r => r.terms.trim() === spec.text && (r.replace || "") === spec.repl &&
    r.fields.join() === replaceFieldKeys().filter(k => spec.fields.includes(k)).join() &&
    sameRuleOptions(r, RP.options)) || null;
}
// Je Track eine Gruppe mit einem Eintrag je geaendertem Feld (bei eigenen Tags je geaendertem Tag):
// {key, row, status, items: [{key, field, old, new, hits, out, status}]}.
// status: ok | gone | locked (Gruppe) bzw. ok | empty (Eintrag: Feld waere leer).
function computeReplace() {
  if (!RP) return;
  if (RP.mode === "fix") { computeQuickFix(); return; }
  const groups = [];
  const fields = replaceFields();
  const spec = dialogSearchSpec();
  const saved = matchingSavedRule(spec);
  let skipped = 0;
  RP.rows.forEach((r, idx) => {
    if (saved && issueIgnored(r, "rule:" + saved.id)) { skipped++; return; }
    const items = [];
    for (const f of fields) {
      if (!spec.fields.includes(f.key) || !spec.terms.length) continue;
      const old = r[f.rk] || "";
      if (!old) continue;
      const res = replaceInValue(old, spec.terms, spec.repl, spec.opts);
      if (!res.hits.length) continue;
      const nv = res.value.trim();
      if (nv === old) continue;
      const hits = res.hits, out = res.value === nv ? res.out : null;
      items.push({key: `${idx}|${f.key}`, field: f.key, old, new: nv, hits, out,
                  status: nv ? "ok" : "empty"});
    }
    // Eigene Tags: je geaendertem Tag ein Eintrag.
    if (spec.terms.length && spec.fields.includes(REPLACE_TAGS_KEY)) {
      (USER_TAGS.get(r.p) || []).forEach((tag, n) => {
        const res = replaceInValue(tag, spec.terms, spec.repl, spec.opts);
        if (!res.hits.length) return;
        const nv = res.value.trim().replace(/\s+/g, " ");
        if (nv === tag) return;
        items.push({key: `${idx}|${REPLACE_TAGS_KEY}|${n}`, field: REPLACE_TAGS_KEY, old: tag, new: nv,
                    hits: res.hits, out: res.value === nv ? res.out : null, status: nv ? "ok" : "empty"});
      });
    }
    if (!items.length) return;
    const status = r.gone ? "gone" : RP.blocked[r.p] ? "locked" : "ok";
    groups.push({key: String(idx), row: r, status, items});
  });
  RP.groups = groups;
  RP.skippedIgnored = skipped;
  renderReplaceScope();
  renderReplaceList();
}
// Markiert [s, e)-Bereiche in 'text' (HTML-escaped). Ein leerer Bereich
// (Treffer wurde entfernt) zeigt eine Schnittmarke.
function markRanges(text, ranges, cls) {
  if (!ranges || !ranges.length) return esc(text);
  let html = "", pos = 0;
  for (const [s, e] of ranges) {
    html += esc(text.slice(pos, s));
    html += s === e ? `<mark class="${cls} rpcut" title="${esc(t("replace.removed_tip"))}">∅</mark>`
                    : `<mark class="${cls}">${esc(text.slice(s, e))}</mark>`;
    pos = e;
  }
  return html + esc(text.slice(pos));
}
// Ohne genaue Trefferstellen (Regel-Modus): gemeinsamen Anfang/Ende abziehen.
function diffRanges(a, b) {
  let p = 0;
  while (p < a.length && p < b.length && a[p] === b[p]) p++;
  let q = 0;
  while (q < a.length - p && q < b.length - p && a[a.length - 1 - q] === b[b.length - 1 - q]) q++;
  return [[[p, a.length - q]], [[p, b.length - q]]];
}
function rpTrackTitle(r) {
  const title = r.t || baseName(r.p);
  return `<b>${esc(title)}</b>${r.a && r.t ? `<span class="rpartist"> – ${esc(r.a)}</span>` : ""}`;
}
// Haken wie in der Duplikate-Liste: Kreis mit Haken (gewaehlt), leerer Kreis, Kreis mit Strich (gemischt).
function rpCheckHtml(attr, state) {
  return `<button type="button" class="rpcheck${state === "on" ? " on" : state === "mixed" ? " mixed" : ""}" ${attr}` +
    ` aria-pressed="${state === "mixed" ? "mixed" : state === "on"}">${
      state === "on" ? ICONS.dupKeep : state === "mixed" ? ICONS.checkMixed : ICONS.dupKeepOff}</button>`;
}
function rpSetCheck(btn, state) {
  btn.classList.toggle("on", state === "on");
  btn.classList.toggle("mixed", state === "mixed");
  btn.setAttribute("aria-pressed", state === "mixed" ? "mixed" : String(state === "on"));
  btn.innerHTML = state === "on" ? ICONS.dupKeep : state === "mixed" ? ICONS.checkMixed : ICONS.dupKeepOff;
}
// Gerendert werden alle Tracks (Pruefliste: nichts darf unsichtbar mit uebernommen werden); .rpgroup nutzt content-visibility.
function renderReplaceList() {
  const list = document.getElementById("replaceList");
  const shown = RP.groups;
  list.innerHTML = shown.length ? shown.map(g => {
    const ok = g.status === "ok";
    const head = ok ? rpCheckHtml(`data-rpgroup="${g.key}"`, "on")
      : `<span class="rpicon">${g.status === "locked" ? ICONS.lock : ICONS.fileMissing}</span>`;
    const state = ok ? "" : `<span class="rpstate">${esc(t(g.status === "gone" ? "replace.state_gone" : "replace.state_locked"))}</span>`;
    const changes = g.items.map(it => {
      const [dOld, dNew] = it.plain ? [null, null] : it.hits ? [it.hits, it.out] : diffRanges(it.old, it.new);
      const after = it.status === "empty" ? `<span class="rpstate">${esc(t("replace.state_empty"))}</span>`
        : it.plain ? `<span class="rpnote">${esc(it.new)}</span>`
        : markRanges(it.new, dNew || diffRanges(it.old, it.new)[1], "rpnew");
      const live = ok && it.status === "ok";
      const tip = it.codes ? ` title="${esc(it.codes.map(issueLabel).join(" · "))}"` : "";
      return `<div class="rpchange${live ? "" : " off"}" ${live ? `data-rprow="${esc(it.key)}"` : ""}>
        ${live ? rpCheckHtml(`data-rpkey="${esc(it.key)}"`, RP.unchecked.has(it.key) ? "off" : "on") : `<span></span>`}
        <span class="rpfield"${tip}>${esc(it.label || replaceFieldLabel(it.field))}</span>
        <span class="rpold">${it.plain ? `<span class="rpnote">${esc(it.old)}</span>` : markRanges(it.old, dOld, "rpold")}</span>
        <span class="rparrow">→</span>
        <span class="rpnewcell">${after}</span>
      </div>`;
    }).join("");
    return `<div class="rpgroup${ok ? "" : " off"}">
      <div class="rphead" ${ok ? `data-rphead="${g.key}"` : ""}>${head}<span class="rptitle" title="${esc(g.row.p)}">${rpTrackTitle(g.row)}</span>${state}
        <span class="rpbadge">${esc(t("replace.n_changes", {count: g.items.length}))}</span></div>
      <div class="rpchanges">${changes}</div>
    </div>`;
  }).join("")
    : `<div class="rpempty">${esc(t(RP.mode === "fix" ? (RP.plans ? "fixprev.empty" : "fixprev.loading")
        : !RP.fields.length ? "replace.empty_fields"
        : dialogSearchSpec().terms.length ? "replace.empty" : "replace.empty_start"))}</div>`;
  syncReplaceGroupBoxes();
  renderReplaceSummary();
}
// Kopf-Haken je Track: an, aus oder gemischt, nach den Haken der Aenderungen.
function syncReplaceGroupBoxes() {
  for (const g of RP.groups) {
    const box = document.querySelector(`#replaceList [data-rpgroup="${g.key}"]`);
    if (!box) continue;
    const live = g.items.filter(it => it.status === "ok");
    const on = live.filter(it => !RP.unchecked.has(it.key)).length;
    rpSetCheck(box, on === 0 ? "off" : on < live.length ? "mixed" : "on");
  }
}
// Klick auf Kopf bzw. Zeile (nicht nur auf den Kreis) schaltet um.
function onReplaceListClick(e) {
  const head = e.target.closest("[data-rphead]");
  if (head) {
    const g = RP.groups.find(x => x.key === head.dataset.rphead);
    const live = g.items.filter(it => it.status === "ok");
    const allOn = live.every(it => !RP.unchecked.has(it.key));
    for (const it of live) { if (allOn) RP.unchecked.add(it.key); else RP.unchecked.delete(it.key); }
    document.querySelectorAll(`#replaceList [data-rpkey^="${g.key}|"]`).forEach(b => rpSetCheck(b, allOn ? "off" : "on"));
  } else {
    const row = e.target.closest("[data-rprow]");
    if (!row) return;
    const key = row.dataset.rprow;
    const nowOn = RP.unchecked.has(key);
    if (nowOn) RP.unchecked.delete(key); else RP.unchecked.add(key);
    rpSetCheck(row.querySelector("[data-rpkey]"), nowOn ? "on" : "off");
  }
  syncReplaceGroupBoxes();
  renderReplaceSummary();
}
function replaceItems() {
  const out = [];
  for (const g of RP.groups) if (g.status === "ok") for (const it of g.items) if (it.status === "ok") out.push({...it, row: g.row});
  return out;
}
function selectedReplaceItems() {
  return RP ? replaceItems().filter(it => !RP.unchecked.has(it.key)) : [];
}
function renderReplaceSummary() {
  const sel = selectedReplaceItems();
  const tracks = new Set(sel.map(it => it.row)).size;
  const all = replaceItems();
  document.getElementById("replaceCount").textContent = t("replace.count", {
    changes: all.length.toLocaleString("de-DE"),
    tracks: new Set(all.map(it => it.row)).size.toLocaleString("de-DE"),
  });
  const go = document.getElementById("replaceGo");
  go.disabled = !sel.length;
  go.textContent = t(RP.library ? "fixprev.go_write" : RP.mode === "fix" ? "fixprev.go" : "replace.go",
    {count: tracks.toLocaleString("de-DE")});
}

async function saveRuleFromDialog() {
  const spec = dialogSearchSpec();
  const terms = document.getElementById("replaceFind").value.trim();
  if (!terms) { note(t("replace.rule_needs_terms"), "soft"); return; }
  if (!RP.fields.length) { note(t("replace.empty_fields"), "soft"); return; }
  const rule = {id: "", on: true, terms, fields: replaceFieldKeys().filter(k => RP.fields.includes(k)), replace: spec.repl,
                ...ruleOptionValues(RP.options)};
  const same = matchingSavedRule(spec);
  if (same) { note(t("replace.rule_exists"), "soft"); return; }
  try {
    await postReplaceRules([...replaceRules(), rule]);
    renderRuleLoadSelect();
    note(t("replace.rule_saved"));
  } catch (err) {
    note(t("error.generic", {error: err.message}), true);
  }
}

// Gruppiert die gewaehlten Eintraege je Zeile: [{row, fields: {feld: {old, new}}, tags: [{old, new}]}].
function replaceGroups(items) {
  const byRow = new Map();
  for (const it of items) {
    if (!byRow.has(it.row)) byRow.set(it.row, {row: it.row, fields: {}, tags: []});
    const g = byRow.get(it.row);
    if (it.field === REPLACE_TAGS_KEY) g.tags.push({old: it.old, new: it.new});
    else g.fields[it.field] = {old: it.old, new: it.new};
  }
  return [...byRow.values()];
}

async function runReplace() {
  if (RP && RP.mode === "fix" && !RP.library) { await runQuickFixPreview(); return; }
  const items = selectedReplaceItems();
  if (!items.length) return;
  const groups = replaceGroups(items);
  const fileGroups = groups.filter(g => Object.keys(g.fields).length);
  // Rueckfrage (Nutzervorgabe: kein Rueckgaengig, lieber vorher fragen).
  let rbLine = "";
  if (REKORDBOX_NAME && fileGroups.some(g => g.row.rb)) {
    let running = false;
    try {
      const st = await (await fetch("/api/rekordbox-status")).json();
      running = !!(st.running || st.agent);
    } catch { /* Status unbekannt: Server entscheidet beim Schreiben */ }
    rbLine = t(running ? "replace.confirm_rb_queue" : "replace.confirm_rb_write");
  }
  const musicLine = MUSIC_NAME && fileGroups.some(g => g.row.im) ? t("replace.confirm_music") : "";
  const tagsLine = groups.some(g => g.tags.length) ? t("replace.confirm_tags") : "";
  const fields = [...new Set(items.map(it => replaceFieldLabel(it.field)))].join(", ");
  const noteText = [t("replace.confirm_note",
    {count: groups.length.toLocaleString("de-DE"), fields}), tagsLine, musicLine, rbLine,
    t("replace.confirm_final")].filter(Boolean).join(" ");
  const yes = await askConfirmSimple(t("replace.confirm_title"), noteText,
    t(RP.library ? "fixprev.go_write" : "replace.go", {count: groups.length.toLocaleString("de-DE")}));
  if (!RP) return;
  document.onkeydown = replaceKeys;
  if (!yes) return;
  const goBtn = document.getElementById("replaceGo");
  goBtn.disabled = true;
  closeReplaceDialog();
  await runReplaceLibrary(groups);
}

async function runReplaceLibrary(groups) {
  const prog = progressToast(t("replace.progress", {done: 0, total: groups.length}));
  const written = [];
  let failed = 0, skipped = 0, firstError = "", tagCount = 0;
  const CHUNK = 25;
  for (let i = 0; i < groups.length; i += CHUNK) {
    const part = groups.slice(i, i + CHUNK).filter(g => Object.keys(g.fields).length);
    part.forEach(g => stopPlayerFor(g.row.p));
    if (part.length) try {
      const res = await fetch("/api/tag-replace", {method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({items: part.map(g => ({path: g.row.p, fields: g.fields}))})});
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || t("error.unknown"));
      const byPath = new Map(part.map(g => [g.row.p, g.row]));
      for (const u of data.updated) {
        const r = byPath.get(u.path);
        if (r && u.row) { applyRowUpdate(r.i, u.row); dropScopeCache(DATA[r.i]); }
        written.push(u.path);
      }
      failed += Object.keys(data.failed || {}).length;
      skipped += Object.values(data.skipped || {}).filter(s => s === "changed").length;
      if (!firstError) firstError = Object.values(data.failed || {})[0] || "";
    } catch (err) {
      failed += part.length;
      if (!firstError) firstError = err.message;
    }
    prog.update(Math.round(100 * Math.min(groups.length, i + CHUNK) / groups.length),
      t("replace.progress", {done: Math.min(groups.length, i + CHUNK), total: groups.length}));
  }
  // Eigene Tags: nur Datenbank, je gleichem Paar alt -> neu ein Aufruf fuer alle Tracks.
  const pairs = new Map();
  for (const g of groups) for (const c of g.tags) {
    const k = c.old + "\u0000" + c.new;
    if (!pairs.has(k)) pairs.set(k, {...c, paths: []});
    pairs.get(k).paths.push(g.row.p);
  }
  for (const p of pairs.values()) {
    try { await saveUserTags({paths: p.paths, add: [p.new], remove: [p.old]}); tagCount += p.paths.length; }
    catch (err) { failed += p.paths.length; if (!firstError) firstError = err.message; }
  }
  invalidateFieldValueCache();
  updateCards(); render();
  const parts = [];
  if (written.length || !tagCount) parts.push(t("replace.done", {count: written.length}));
  if (tagCount) parts.push(t("replace.done_tags", {count: tagCount}));
  if (skipped) parts.push(t("replace.done_changed", {count: skipped}));
  if (failed) parts.push(t("replace.done_failed", {count: failed, error: firstError}));
  prog.done(parts.join(" "), failed ? "soft" : false);
  if (written.length) await runTagSync(written, false);
}

// ── Quick-Fix-Vorschau ────────────────────────────────────────────────────
// Derselbe Dialog wie Suchen & Ersetzen (Modus "fix"): je Track jede Aenderung
// vorher/nachher, einzeln abwaehlbar. Gerechnet wird mit quickFixPlan()
// (app.js), der Datei-Teil kommt als Trockenlauf aus /api/fix-tag-issues-preview
// (taganomaly.plan_safe()) -- dieselbe Rechnung wie beim Schreiben. Die
// Vorschau ersetzt die fruehere Rueckfrage, geschrieben wird erst mit dem Knopf.
// opts: library (nur Textfelder: gesammelt ueber runReplaceLibrary() mit Rueckfrage schreiben),
// total (Zahl aller Treffer, wenn rows nur ein Teil ist), uncheckRow (Zeile -> nicht vorauswaehlen),
// codes (Set, nur diese Auffaelligkeiten), unchecked (nichts vorauswaehlen), isDrop, skipped (Zeilen ohne
// Quick Fix, nur Anzeige), onDone (nach dem Schreiben).
function openQuickFixPreview(rows, opts = {}) {
  if (!apiMode) return;
  RP = {mode: "fix", rows, isDrop: !!opts.isDrop, codes: opts.codes || null, onDone: opts.onDone || null,
        groups: [], unchecked: new Set(), blocked: {}, skippedIgnored: 0, skippedRows: opts.skipped || 0,
        plans: null, fields: [], options: {}, startUnchecked: !!opts.unchecked,
        library: !!opts.library, total: opts.total || 0, uncheckRow: opts.uncheckRow || null};
  const token = RP;
  showReplaceDialog();
  Promise.all([fetchWriteBlockers(rows.filter(r => !r.gone).map(r => r.p)), fetchQuickFixPlans(rows, token)])
    .then(([blocked, plans]) => {
      if (RP !== token) return;
      RP.blocked = blocked || {};
      RP.plans = plans;
      computeReplace();
    });
}
// Trockenlauf des Datei-Teils, je Track mit dessen erlaubten Codes, in Abschnitten
// (der Server liest je Datei die Tags, bei Covern auch das Bild).
async function fetchQuickFixPlans(rows, token) {
  const items = [];
  for (const r of rows) {
    if (r.gone) continue;
    const codes = quickFixServerCodes(r, quickFixAllowed(r, token.codes), new Set());
    if (codes.length) items.push({path: r.p, codes});
  }
  const plans = {};
  const CHUNK = 100;
  for (let i = 0; i < items.length; i += CHUNK) {
    if (RP !== token) break;
    try {
      const res = await fetch("/api/fix-tag-issues-preview", {method: "POST",
        headers: {"Content-Type": "application/json"}, body: JSON.stringify({items: items.slice(i, i + CHUNK)})});
      const data = await res.json();
      if (data.ok) Object.assign(plans, data.plans);
    } catch { /* ohne Vorschau des Datei-Teils: der Track zeigt nur, was der Client selbst rechnet */ }
    if (RP === token && items.length > CHUNK) {
      document.getElementById("replaceCount").textContent = t("fixprev.loading_n",
        {done: Math.min(items.length, i + CHUNK).toLocaleString("de-DE"), total: items.length.toLocaleString("de-DE")});
    }
  }
  return plans;
}
// Text fuer Eintraege ohne Vorher/Nachher-Wert (ID3-Version, Cover, doppelte Frames).
function quickFixNote(field, codes) {
  const labels = [...codes].map(issueLabel).join(" · ");
  if (field === "id3") return {old: labels, new: t("fixprev.do_id3"), label: t("fixprev.field_id3")};
  if (field === "cover") return {old: labels, new: t([...codes].some(c => ALBUM_COVER_CODES.has(c))
    ? "fixprev.do_cover_album" : "fixprev.do_cover_resize")};
  return {old: labels, new: t("fixprev.do_frames")};
}
function computeQuickFix() {
  const groups = [];
  if (RP.plans) RP.rows.forEach((r, idx) => {
    const plan = quickFixPlan(r, RP.isDrop, {codes: RP.codes}, RP.plans[r.p] || null);
    const items = [];
    for (const [field, c] of plan.changes) {
      const n = c.old === null || c.old === c.new ? quickFixNote(field, c.codes)
        // Feld wird geleert (z. B. ein Titel nur aus Leerzeichen): ausdruecklich anzeigen.
        : !c.new ? {old: c.old, new: t("fixprev.empty_value")} : null;
      items.push({key: `${idx}|${field}`, field, plain: !!n, codes: [...c.codes], status: "ok",
                  old: n ? n.old : c.old, new: n ? n.new : c.new, label: n && n.label});
    }
    (plan.tags || []).forEach((tg, n) => items.push({key: `${idx}|${REPLACE_TAGS_KEY}|${n}`, field: REPLACE_TAGS_KEY,
      old: tg.old, new: tg.new, codes: tg.codes, status: "ok"}));
    if (!items.length) return;
    const status = r.gone ? "gone" : RP.blocked[r.p] ? "locked" : "ok";
    groups.push({key: String(idx), row: r, status, items});
  });
  RP.groups = groups;
  // Codes "von Hand" (opts.unchecked): nichts vorausgewaehlt, einmal nach dem ersten Rechnen.
  if (RP.startUnchecked && RP.plans) {
    for (const g of groups) for (const it of g.items) RP.unchecked.add(it.key);
    RP.startUnchecked = false;
  }
  if (RP.uncheckRow && RP.plans) {
    for (const g of groups) if (RP.uncheckRow(g.row)) for (const it of g.items) RP.unchecked.add(it.key);
    RP.uncheckRow = null;
  }
  renderReplaceScope();
  renderReplaceList();
}
async function runQuickFixPreview() {
  const sel = new Set(selectedReplaceItems().map(it => it.key));
  const jobs = [];
  for (const g of RP.groups) {
    if (g.status !== "ok") continue;
    const skip = new Set();
    let any = false;
    for (const it of g.items) {
      if (it.status === "ok" && sel.has(it.key)) { any = true; continue; }
      skip.add(it.field === REPLACE_TAGS_KEY ? REPLACE_TAGS_KEY + ":" + it.old : it.field);
    }
    if (any) jobs.push({row: g.row, skip});
  }
  if (!jobs.length) return;
  const {isDrop, codes, onDone} = RP;
  // Einzelpruefungen: danach umbenennen (Haken im Dialog, siehe showReplaceDialog()).
  const rename = isDrop && document.getElementById("replaceRename").checked;
  const rows = RP.rows;
  closeReplaceDialog();
  const prog = progressToast(t("fixprev.progress", {done: 0, total: jobs.length}));
  let done = 0, failed = 0, finished = 0, firstError = "";
  const queue = jobs.slice();
  const worker = async () => {
    while (queue.length) {
      const j = queue.shift();
      try { await fixTagIssuesOne(j.row, isDrop, {codes, skip: j.skip}); done++; }
      catch (err) { failed++; if (!firstError) firstError = `${baseName(j.row.p)}: ${err.message}`; }
      finished++;
      prog.update(Math.round(100 * finished / jobs.length), t("fixprev.progress", {done: finished, total: jobs.length}));
    }
  };
  await Promise.all([worker(), worker(), worker()]);
  if (onDone) onDone();
  if (isDrop) renderDrops(); else { updateCards(); render(); }
  let msg = t("fixprev.done", {count: done});
  if (failed) msg += " " + t("replace.done_failed", {count: failed, error: firstError});
  prog.done(msg, failed ? "soft" : false);
  if (rename) await renameDrops(rows.filter(r => !r.gone), document.getElementById("dropRules"));
}

// ── Einstellungen: Block "Ersetzungsregeln" ──────────────────────────────
// Kompakte Liste (eine Zeile je Regel: aktiv, Begriffe -> Ersatz, Felder als
// Kuerzel, Optionen, Treffer), darueber Suche, Filter und Sortierung. Nur die
// geoeffnete Regel (rrOpen) zeigt den Editor (Eingaben + Feld-/Options-Chips +
// Beispiele). Alle Zeilen arbeiten auf rrDraft (Index = data-rr), gespeichert
// wird wie bisher ueber den Knopf bzw. den Speichern-Knopf des Dialogs.
// Treffer: je Regel EINZELN gerechnet (ohne die Kette der anderen Regeln, auch
// fuer abgeschaltete und ungespeicherte), im Leerlauf, Ergebnis je Signatur in
// RR_HITS -- dieselbe Treffer-Regel wie ruleEval() (Ergebnis nicht leer, anders).
var rrOpen;               // Index der geoeffneten Regel in rrDraft oder null
var rrView;               // {q, filter, sort}
var RR_HITS;              // Map Signatur -> {count, examples}
var rrHitTimer;
var RR_TERMS_MAX = 5;

function rrSig(r) {
  return JSON.stringify([String(r.terms || "").trim(), r.replace || "", r.fields, ruleOptionValues(r)]);
}
// Kurzname eines Felds fuer die Zeile (voller Name im Tooltip).
function rrFieldShort(key) { return t("settings.rr_short_" + key); }
// Doppelte: gleiche Begriffe (Reihenfolge, Gross/Klein egal), gleicher Ersatz, gleiche Optionen.
function rrDupKey(r) {
  const terms = parseReplaceTerms(r.terms).map(x => x.mode + ":" + (r.case ? x.needle : x.needle.toLowerCase())).sort();
  return terms.length ? JSON.stringify([terms, r.replace || "", ruleOptionValues(r)]) : null;
}
function rrDupGroups() {
  const m = new Map();
  rrDraft.forEach((r, i) => {
    const k = rrDupKey(r);
    if (k) (m.get(k) || m.set(k, []).get(k)).push(i);
  });
  return [...m.values()].filter(g => g.length > 1);
}
// Treffer einer Regel ueber die Bibliothek: {count, examples: [{field, old, new}]} (max. 3 Beispiele).
function rrCountHits(rule) {
  const terms = parseReplaceTerms(rule.terms);
  const out = {count: 0, examples: []};
  if (!terms.length || !rule.fields.length || typeof DATA === "undefined") return out;
  const opts = ruleOpts(rule), repl = rule.replace || "";
  const fields = replaceFields().filter(f => rule.fields.includes(f.key));
  const withTags = rule.fields.includes(REPLACE_TAGS_KEY);
  for (const r of DATA) {
    if (!r || r.removed || r.gone || r.ext || !r.p) continue;
    let hit = null;
    for (const f of fields) {
      const cur = (r[f.rk] || "").trim();
      if (!cur) continue;
      const res = replaceInValue(cur, terms, repl, opts);
      const nv = res.value.trim();
      if (res.hits.length && nv && nv !== cur) { hit = {field: f.key, old: cur, new: nv}; break; }
    }
    if (!hit && withTags) {
      for (const tag of USER_TAGS.get(r.p) || []) {
        const res = replaceInValue(tag, terms, repl, opts);
        const nv = res.value.trim().replace(/\s+/g, " ");
        if (res.hits.length && nv && nv !== tag) { hit = {field: REPLACE_TAGS_KEY, old: tag, new: nv}; break; }
      }
    }
    if (!hit) continue;
    out.count++;
    if (out.examples.length < 3) out.examples.push(hit);
  }
  return out;
}
function rrHitsOf(r) { return RR_HITS ? RR_HITS.get(rrSig(r)) : null; }
// Fehlende Trefferzahlen im Leerlauf nachrechnen, je Regel ein Schritt.
function rrScheduleHits() {
  if (!RR_HITS) RR_HITS = new Map();
  clearTimeout(rrHitTimer);
  const step = () => {
    if (!document.getElementById("rrRows") || !rrDraft) return;
    const i = rrDraft.findIndex(r => !RR_HITS.has(rrSig(r)));
    if (i < 0) {
      // Fertig: Zaehler der Filter und (bei Sortierung nach Treffern) die Liste nachziehen.
      rrRenderTabs();
      if (rrView.sort === "hits" && !document.getElementById("rrRows").contains(document.activeElement)) redrawReplaceRules();
      return;
    }
    RR_HITS.set(rrSig(rrDraft[i]), rrCountHits(rrDraft[i]));
    rrUpdateRow(i);
    rrHitTimer = setTimeout(() => {
      if (typeof requestIdleCallback === "function") requestIdleCallback(step, {timeout: 500}); else step();
    }, 0);
  };
  rrHitTimer = setTimeout(step, 30);
}

function renderReplaceRulesBlock() {
  rrDraft = (schema.replace_rules || replaceRules()).map(normalizeRule);
  rrOpen = null;
  if (!rrView) rrView = {q: "", filter: "all", sort: "order"};
  RR_HITS = new Map();   // Bibliothek kann sich seit dem letzten Oeffnen geaendert haben
  return `<div class="setgroup" data-sg="replacerules">
    <div class="sethead"><div class="sethead-top"><b>${esc(t("settings.replace_rules_title"))}</b>${
      settingHelpBtn(t("settings.replace_rules_note"), t("settings.replace_rules_title"))}</div></div>
    <div class="setbody">
      <div class="setpad">
        <div class="rrtools">
          <input type="search" id="rrSearch" placeholder="${esc(t("settings.rr_search"))}" value="${esc(rrView.q)}">
          <select id="rrSort" title="${esc(t("settings.rr_sort"))}">
            ${["order", "hits", "az"].map(k => `<option value="${k}"${rrView.sort === k ? " selected" : ""}>${esc(t("settings.rr_sort_" + k))}</option>`).join("")}
          </select>
          <button class="act" id="btnAddRule"><span class="btnicon">${SVG(LUCIDE_ICONS["plus"])}</span> ${esc(t("settings.rr_add"))}</button>
        </div>
        <div class="rrtabs" id="rrTabs"></div>
        <div id="rrDups"></div>
        <div class="rrlist">
          <div class="rrhead"><span></span><span>${esc(t("settings.rr_col_rule"))}</span><span>${esc(t("replace.fields_label"))}</span>
            <span></span><span class="rrhits">${esc(t("settings.rr_col_hits"))}</span><span></span></div>
          <div id="rrRows"></div>
        </div>
        <div class="setactions">
          <button class="act" id="btnSaveRules"><span class="btnicon">${ICONS.save}</span> ${esc(t("settings.rr_save"))}</button>
          <button class="act" id="btnStdRules" title="${esc(t("settings.rr_std_tip"))}">${esc(t("settings.rr_std"))}</button>
          <span id="rrStatus"></span>
        </div>
      </div>
    </div>
  </div>`;
}
function rrMatchesView(r, i, dupIdx) {
  const q = rrView.q.trim().toLowerCase();
  if (q && !`${ruleTitle(r)} ${standardRuleName(r)} ${r.terms} ${r.replace}`.toLowerCase().includes(q)) return false;
  const f = rrView.filter, h = rrHitsOf(r);
  if (f === "on") return r.on;
  if (f === "off") return !r.on;
  if (f === "hits") return !!(h && h.count);
  if (f === "dead") return !!(h && !h.count);
  if (f === "dup") return dupIdx.has(i);
  if (f.startsWith("f:")) return r.fields.includes(f.slice(2));
  return true;
}
function rrRenderTabs() {
  const host = document.getElementById("rrTabs");
  if (!host) return;
  const dupIdx = new Set(rrDupGroups().flat());
  const known = rrDraft.map(rrHitsOf);
  const cnt = {
    all: rrDraft.length, on: rrDraft.filter(r => r.on).length, off: rrDraft.filter(r => !r.on).length,
    hits: known.filter(h => h && h.count).length, dead: known.filter(h => h && !h.count).length, dup: dupIdx.size,
  };
  const tab = (k, label, n) => `<button type="button" class="rpchip${rrView.filter === k ? " on" : ""}" data-rrt="${k}">` +
    `${esc(label)}${n == null ? "" : ` <span class="rrtabn">${n}</span>`}</button>`;
  host.innerHTML = ["all", "on", "off", "hits", "dead", "dup"]
      .filter(k => k === "all" || k === rrView.filter || cnt[k])
      .map(k => tab(k, t("settings.rr_filter_" + k), cnt[k])).join("") +
    `<span class="rpchipsep"></span>` +
    replaceFieldKeys().filter(k => rrDraft.some(r => r.fields.includes(k)) || rrView.filter === "f:" + k)
      .map(k => tab("f:" + k, replaceFieldLabel(k), null)).join("");
  const dups = rrDupGroups();
  const bar = document.getElementById("rrDups");
  bar.innerHTML = dups.length ? `<div class="rrdupbar"><span class="btnicon">${SVG(LUCIDE_ICONS["copy"])}</span>
      <span>${esc(t("settings.rr_dups", {count: dups.length}))}</span>
      <button class="act" id="rrMerge">${esc(t("settings.rr_merge"))}</button></div>` : "";
  if (dups.length) document.getElementById("rrMerge").onclick = rrMergeDups;
}
function rrTermsHtml(r) {
  const terms = parseReplaceTerms(r.terms);
  if (!terms.length) return `<span class="rrempty">${esc(t("settings.rr_empty_terms"))}</span>`;
  // Bei langen Listen reichen die ersten Begriffe, alle stehen im Editor.
  const max = terms.length > RR_TERMS_MAX + 1 ? RR_TERMS_MAX : terms.length;
  const rest = terms.length - max;
  return terms.slice(0, max).map(x => `<span class="rrterm">${esc(x.mode === "part" ? `*${x.needle}*` : x.mode === "prefix" ? `${x.needle}*`
    : x.mode === "suffix" ? `*${x.needle}` : x.needle)}</span>`).join("") + (rest ? `<span class="rrmore">+${rest}</span>` : "");
}
function rrHitCellHtml(r) {
  const h = rrHitsOf(r);
  if (!h) return `<span class="rrhitn wait">…</span>`;
  if (!h.count) return `<span class="rrhitn none" title="${esc(t("settings.rr_hits_none"))}">–</span>`;
  const saved = r.id && r.on && replaceRules().some(s => s.id === r.id && s.on && rrSig(s) === rrSig(r));
  return saved
    ? `<button type="button" class="rrhitn link" data-rrshow="${esc(r.id)}" title="${esc(t("settings.rr_hits_show"))}">${h.count}</button>`
    : `<span class="rrhitn" title="${esc(t("settings.rr_hits_unsaved"))}">${h.count}</span>`;
}
function rrSummaryHtml(r, i, dup) {
  const all = replaceFieldKeys().every(k => r.fields.includes(k));
  const fields = all ? `<span class="rrf">${esc(t("settings.rr_short_all"))}</span>`
    : r.fields.map(k => `<span class="rrf">${esc(rrFieldShort(k))}</span>`).join("");
  const opts = replaceOptionDefs().filter(o => r[o.key]).map(o => `<span class="rrf" title="${esc(o.label)}">${esc(o.short)}</span>`).join("");
  const open = rrOpen === i;
  return `<div class="rrrow${r.on ? "" : " off"}${open ? " open" : ""}" data-rrrow="${i}">
    <input type="checkbox" data-rron${r.on ? " checked" : ""} title="${esc(t("settings.rr_on"))}">
    <div class="rrsum">${ruleTitle(r) ? `<b class="rrname">${esc(ruleTitle(r))}</b>` : ""}${rrTermsHtml(r)}<span class="rrarrow">→</span>${r.replace
      ? `<b class="rrrepl">${esc(r.replace.trim() ? r.replace : t("settings.rr_space"))}</b>` : `<span class="rrremove">${esc(t("replace.remove_label"))}</span>`}${dup
      ? ` <span class="rrdupmark" title="${esc(t("settings.rr_dup_tip"))}">${SVG(LUCIDE_ICONS["copy"])}</span>` : ""}</div>
    <div class="rrfields" title="${esc(replaceFieldsLabel(r.fields))}">${r.fields.length ? fields : `<span class="rrempty">${esc(t("settings.rr_no_fields"))}</span>`}</div>
    <div class="rropts">${opts}</div>
    <div class="rrhits" data-rrhits>${rrHitCellHtml(r)}</div>
    <span class="rrchev">${SVG(LUCIDE_ICONS[open ? "chevron-up" : "chevron-down"])}</span>
  </div>`;
}
function rrExamplesHtml(r) {
  const h = rrHitsOf(r);
  if (!h) return `<div class="rrex dim">${esc(t("settings.rr_counting"))}</div>`;
  if (!h.count) return `<div class="rrex dim">${esc(t("settings.rr_hits_none"))}</div>`;
  return `<div class="rrex"><span class="dim">${esc(t("settings.rr_examples", {count: h.count}))}</span>` +
    h.examples.map(e => `<div class="rrexline"><span class="dim">${esc(replaceFieldLabel(e.field))}</span>
      <mark class="rpold">${esc(e.old)}</mark><span class="dim">→</span><mark class="rpnew">${esc(e.new)}</mark></div>`).join("") + `</div>`;
}
function rrEditorHtml(r, i) {
  return `<div class="rreditor" data-rred="${i}">
    <input type="text" class="rrtitle" data-rf="name" maxlength="80" value="${esc(r.name || "")}" placeholder="${
      esc(standardRuleName(r) || t("settings.rr_name_placeholder"))}" aria-label="${esc(t("settings.rr_name"))}">
    <div class="rrline">
      <input type="text" data-rf="terms" value="${esc(r.terms || "")}" placeholder="${esc(t("replace.find_placeholder"))}">
      <span class="rrarrow">→</span>
      <input type="text" data-rf="replace" value="${esc(r.replace || "")}" placeholder="${esc(t("replace.with_placeholder"))}">
      <button class="iconbtn del" data-rf="remove" title="${esc(t("settings.rr_remove"))}">${ICONS.trash}</button>
    </div>
    <div class="rrgroup"><span class="rrlabel">${esc(t("replace.fields_label"))}</span>
      <div class="rpchips" data-rr-fields>${fieldChipsHtml("rrf", r.fields)}</div></div>
    <div class="rrgroup"><span class="rrlabel">${esc(t("replace.options_label"))}</span>
      <div class="rpchips" data-rr-options>${optionChipsHtml("rro", r)}</div></div>
    <div data-rrex>${rrExamplesHtml(r)}</div>
  </div>`;
}
function redrawReplaceRules() {
  const host = document.getElementById("rrRows");
  if (!host) return;
  rrRenderTabs();
  if (!rrDraft.length) { host.innerHTML = `<div class="rpempty">${esc(t("settings.rr_none"))}</div>`; return; }
  const dupIdx = new Set(rrDupGroups().flat());
  let idx = rrDraft.map((r, i) => i).filter(i => i === rrOpen || rrMatchesView(rrDraft[i], i, dupIdx));
  if (rrView.sort === "hits") {
    const n = i => { const h = rrHitsOf(rrDraft[i]); return h ? h.count : -1; };
    idx.sort((a, b) => n(b) - n(a) || a - b);
  } else if (rrView.sort === "az") {
    idx.sort((a, b) => cmpText(ruleTitle(rrDraft[a]) || rrDraft[a].terms.trim(), ruleTitle(rrDraft[b]) || rrDraft[b].terms.trim()) || a - b);
  }
  host.innerHTML = idx.length
    ? idx.map(i => rrSummaryHtml(rrDraft[i], i, dupIdx.has(i)) + (rrOpen === i ? rrEditorHtml(rrDraft[i], i) : "")).join("")
    : `<div class="rpempty">${esc(t("settings.rr_no_match"))}</div>`;
  const ed = host.querySelector(".rreditor");
  if (ed) rrWireEditor(ed, +ed.dataset.rred);
  rrScheduleHits();
}
// Nur die Zeile i (und ihr Editor-Beispiel) neu -- beim Tippen bleibt der Fokus im Editor.
function rrUpdateRow(i) {
  const row = document.querySelector(`#rrRows [data-rrrow="${i}"]`);
  if (!row) return;
  const dupIdx = new Set(rrDupGroups().flat());
  const tmp = document.createElement("div");
  tmp.innerHTML = rrSummaryHtml(rrDraft[i], i, dupIdx.has(i));
  row.replaceWith(tmp.firstElementChild);
  const ex = document.querySelector(`#rrRows [data-rred="${i}"] [data-rrex]`);
  if (ex) ex.innerHTML = rrExamplesHtml(rrDraft[i]);
}
function rrChanged(i) {
  rrUpdateRow(i);
  rrRenderTabs();
  rrScheduleHits();
}
function rrWireEditor(ed, i) {
  ed.querySelectorAll("[data-rf]").forEach(el => {
    const f = el.dataset.rf;
    if (f === "remove") el.onclick = () => { rrDraft.splice(i, 1); rrOpen = null; redrawReplaceRules(); };
    else el.oninput = () => { rrDraft[i][f] = el.value; rrChanged(i); };
  });
  ed.querySelector("[data-rr-fields]").onclick = e => {
    const el = e.target.closest(".rpchip");
    if (!el) return;
    rrDraft[i].fields = toggleFieldSelection(rrDraft[i].fields, el, "rrf");
    ed.querySelector("[data-rr-fields]").innerHTML = fieldChipsHtml("rrf", rrDraft[i].fields);
    rrChanged(i);
  };
  ed.querySelector("[data-rr-options]").onclick = e => {
    const el = e.target.closest(".rpchip");
    if (!el) return;
    rrDraft[i][el.dataset.rro] = !rrDraft[i][el.dataset.rro];
    ed.querySelector("[data-rr-options]").innerHTML = optionChipsHtml("rro", rrDraft[i]);
    rrChanged(i);
  };
}
// Doppelte zusammenfuehren: erste Regel je Gruppe bleibt, Felder vereinigt, aktiv wenn eine aktiv war.
function rrMergeDups() {
  const drop = new Set();
  for (const g of rrDupGroups()) {
    const keep = rrDraft[g[0]];
    const fields = new Set(keep.fields);
    for (const i of g.slice(1)) {
      rrDraft[i].fields.forEach(k => fields.add(k));
      keep.on = keep.on || rrDraft[i].on;
      keep.name = keep.name || rrDraft[i].name;
      drop.add(i);
    }
    keep.fields = replaceFieldKeys().filter(k => fields.has(k));
  }
  rrDraft = rrDraft.filter((r, i) => !drop.has(i));
  rrOpen = null;
  if (rrView.filter === "dup") rrView.filter = "all";
  redrawReplaceRules();
  const st = document.getElementById("rrStatus");
  st.textContent = t("settings.rr_merged", {count: drop.size}); st.className = "";
}
// Mitgelieferte Regeln auf ihren Auslieferungszustand: vorhandene an ihrem Platz,
// geloeschte vorn (die Reihenfolge der Kette zaehlt). Erst Speichern uebernimmt es.
function rrRestoreStandard() {
  const std = (schema.standard_rules || []).map(normalizeRule);
  const missing = std.filter(s => !rrDraft.some(r => r.id === s.id));
  rrDraft = [...missing, ...rrDraft.map(r => std.find(s => s.id === r.id) || r)];
  rrOpen = null;
  redrawReplaceRules();
  const st = document.getElementById("rrStatus");
  st.textContent = t("settings.rr_std_done"); st.className = "";
}
function rrShowIssues(id) {
  document.getElementById("btnCloseSettings").click();
  if (state.layout !== "edit") applyLayout("edit");
  selectView("tag_issues");
  state.tagIssueFilter = "rule:" + id;
  saveFilters(); render();
}
function wireReplaceRulesBlock() {
  const add = document.getElementById("btnAddRule");
  if (!add) return;
  add.onclick = () => {
    rrDraft.push({id: "", name: "", on: true, terms: "", fields: replaceFieldKeys(), replace: "", ...ruleOptionValues({})});
    rrOpen = rrDraft.length - 1;
    rrView.q = ""; rrView.filter = "all";
    document.getElementById("rrSearch").value = "";
    redrawReplaceRules();
    const inp = document.querySelector('#rrRows .rreditor [data-rf="terms"]');
    if (inp) { inp.scrollIntoView({block: "nearest"}); inp.focus(); }
  };
  document.getElementById("rrSearch").oninput = e => { rrView.q = e.target.value; redrawReplaceRules(); };
  document.getElementById("rrSort").onchange = e => { rrView.sort = e.target.value; redrawReplaceRules(); };
  document.getElementById("rrTabs").onclick = e => {
    const b = e.target.closest("[data-rrt]");
    if (!b) return;
    rrView.filter = rrView.filter === b.dataset.rrt && b.dataset.rrt !== "all" ? "all" : b.dataset.rrt;
    redrawReplaceRules();
  };
  const rows = document.getElementById("rrRows");
  rows.onchange = e => {
    if (!e.target.matches("[data-rron]")) return;
    const i = +e.target.closest("[data-rrrow]").dataset.rrrow;
    rrDraft[i].on = e.target.checked;
    rrChanged(i);
  };
  rows.onclick = e => {
    const show = e.target.closest("[data-rrshow]");
    if (show) { rrShowIssues(show.dataset.rrshow); return; }
    if (e.target.matches("[data-rron]")) return;
    const row = e.target.closest("[data-rrrow]");
    if (!row) return;
    const i = +row.dataset.rrrow;
    rrOpen = rrOpen === i ? null : i;
    redrawReplaceRules();
  };
  document.getElementById("btnSaveRules").onclick = saveReplaceRulesFromSettings;
  document.getElementById("btnStdRules").onclick = rrRestoreStandard;
  redrawReplaceRules();
}
function replaceRulesDirty() {
  if (!rrDraft || !document.getElementById("rrRows")) return false;
  const norm = list => JSON.stringify(list.filter(r => String(r.terms || "").trim())
    .map(r => [String(r.name || "").trim(), r.on !== false, String(r.terms).trim(), r.fields.join(), r.replace || "", ruleOptionValues(r)]));
  return norm(rrDraft) !== norm(replaceRules());
}
async function saveReplaceRulesFromSettings() {
  const st = document.getElementById("rrStatus");
  st.textContent = t("settings.rr_saving"); st.className = "";
  try {
    const rules = await postReplaceRules(rrDraft);
    schema.replace_rules = rules;
    rrDraft = rules.map(r => ({...r, fields: r.fields.slice()}));
    rrOpen = null;
    redrawReplaceRules();
    st.textContent = t("settings.rr_saved");
    return true;
  } catch (err) {
    st.textContent = t("error.generic", {error: err.message}); st.className = "warn";
    return false;
  }
}
