// ── Bewertung (0 bis 5 Sterne), Plays und Herkunft ───────────────────
// Laeuft wie replace.js im selben <script> NACH app.js. Der erste render() ruft
// ratingStarsHtml() auf, bevor diese Datei ausgewertet ist: auf oberster Ebene deshalb nur
// Funktionsdeklarationen und var OHNE Startwert.
//
// Alles steht nur in der Datenbank, nie in der Datei (Nutzervorgabe). Zeilenfelder:
// rt = Sterne, pr/lh = Plays und letzter Tag in Rekordbox (nur gelesen), pt/pl = dasselbe
// in TrackTab, pu = Herkunft (freier Text). Abgleich der Sterne mit Rekordbox: app/ratings.py.

var RATING_GROUPS;        // offene Rueckfragen (/api/rating-changes)
var RATING_REV;           // zaehlt jedes Speichern, siehe ratingMark()
var RATING_SAVED;         // {Pfad: RATING_REV beim letzten Speichern}
var SOURCE_SAVED;         // dasselbe fuer Herkunft
var TAGS_SOURCE;          // {initial, mixed} im offenen Tags-Dialog, null = nicht moeglich
var TAGS_RATING;          // {value, initial} im offenen Tags-Dialog, null = keine Bewertung moeglich

function ratingGroups() { return RATING_GROUPS || []; }

// Vor einer Abfrage merken und applyTrackStats() mitgeben: Sterne, die danach gespeichert
// wurden, kennt die Antwort noch nicht und darf sie nicht zuruecksetzen.
function ratingMark() { return RATING_REV || 0; }

// Werte aus /api/track-stats bzw. /api/dj-bpms (server: ratings.stats()) in die Zeilen.
// mark: ratingMark() von vor der Abfrage.
function applyTrackStats(stats, mark) {
  if (!stats) return;
  const saved = RATING_SAVED || {}, savedSource = SOURCE_SAVED || {}, sources = stats.sources || {};
  const stars = stats.ratings || {}, rb = stats.rb_plays || {}, own = stats.plays || {}, ownLast = stats.plays_last || {};
  for (const r of DATA) {
    const p = rb[r.p];
    if (!(saved[r.p] > mark)) r.rt = stars[r.p] || 0;
    if (!(savedSource[r.p] > mark)) r.pu = sources[r.p] || "";
    r.pr = p ? p[0] : 0;
    r.lh = p ? p[1] || 0 : 0;
    r.pt = own[r.p] || 0;
    r.pl = ownLast[r.p] || 0;
  }
  invalidateFieldValueCache();            // Vorschlaege fuer Herkunft
}

const ratingText = n => "★".repeat(n);
function ratingLabel(n) {
  return n ? t(n === 1 ? "rating.star_one" : "rating.stars", {count: n}) : t("rating.none");
}
// Bewertbar sind nur Tracks der Bibliothek (Einzelpruefungen und fremde Titel haben keine Zeile).
function ratingRow(r) {
  const row = r && r.p && !r.ext ? ROW_BY_PATH.get(r.p) : null;
  return row && !row.ext ? row : null;
}
// Fuenf anklickbare Sterne. target: Attribut des Rahmens (data-rate="<Pfad>" speichert
// sofort, data-ratedraft merkt im Tags-Dialog nur vor). Ein Klick auf den aktuellen Wert leert.
function ratingStarsHtml(value, target, opts = {}) {
  const n = value || 0;
  let html = "";
  for (let i = 1; i <= 5; i++) {
    html += `<button type="button" class="star${i <= n ? " on" : ""}" data-star="${i}"` +
      `${opts.tab ? "" : ' tabindex="-1"'} title="${esc(i === n ? t("rating.clear") : ratingLabel(i))}">${ICONS.star}</button>`;
  }
  return `<span class="stars" ${target} role="group" aria-label="${esc(ratingLabel(n))}">${html}</span>`;
}
function ratingCellHtml(r) {
  return apiMode && ratingRow(r) ? ratingStarsHtml(r.rt, `data-rate="${esc(r.p)}"`)
    : `<span class="stars ro">${ratingText(r.rt || 0)}</span>`;
}

// Sterne speichern (ein Aufruf fuer alle Pfade) und die Zeilen nachziehen, ohne zu zeichnen.
async function saveRating(paths, value) {
  const res = await fetch("/api/rating", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({paths, rating: value})});
  const data = await res.json();
  if (!data.ok) throw new Error(data.error || t("error.unknown"));
  RATING_REV = ratingMark() + 1;
  RATING_SAVED = RATING_SAVED || Object.create(null);
  for (const p of paths) {
    RATING_SAVED[p] = RATING_REV;
    const row = ROW_BY_PATH.get(p);
    if (row) row.rt = data.rating;
  }
  invalidateFieldValueCache();
  recomputeAllSmart();
  // Abweichung zu Rekordbox und offene Rueckfragen haengen am neuen Wert.
  refreshRbDiffSoon();
  if (ratingGroups().length) refreshRatingChanges();
}

// Klick auf einen Stern in Liste, Player-Leiste oder Dialog. In der Einfangphase, damit
// weder die Zeile noch die Player-Leiste den Klick bekommt.
document.addEventListener("click", async ev => {
  const star = ev.target.closest && ev.target.closest("[data-star]");
  const box = star && star.closest("[data-rate], [data-ratedraft]");
  if (!box) return;
  ev.preventDefault(); ev.stopPropagation();
  const n = +star.dataset.star;
  if (box.hasAttribute("data-ratedraft")) {
    TAGS_RATING.value = TAGS_RATING.value === n ? 0 : n;
    renderTagsRating();
    refreshTagsChanged();
    return;
  }
  const row = ROW_BY_PATH.get(box.dataset.rate);
  if (!row) return;
  try {
    await saveRating([row.p], row.rt === n ? 0 : n);
    renderTree(); render(); renderPlayerBar();
  } catch (err) {
    note(t("rating.failed", {error: err.message}), true);
  }
}, true);

// ── Bewertung und Plays im Tags-Dialog ───────────────────────────────────
// rows: der Track bzw. die Auswahl. Unterschiedliche Sterne = null (noch nichts gewaehlt).
function setupTagsRating(rows, draft) {
  const own = rows.map(ratingRow).filter(Boolean);
  const values = new Set(own.map(r => r.rt || 0));
  const initial = values.size === 1 ? [...values][0] : null;
  TAGS_RATING = own.length ? {initial, value: draft === undefined ? initial : draft} : null;
  document.getElementById("tagsRatingField").hidden = !own.length;
  const plays = document.getElementById("tagsPlays"), one = rows.length === 1 && own[0];
  plays.hidden = !one;
  if (one) {
    // Je Quelle eine Box (Nutzervorgabe), Rekordbox oben.
    plays.innerHTML = [[t("tags.plays_rekordbox"), one.pr, one.lh], [t("tags.plays_tracktab"), one.pt, one.pl]]
      .map(([title, count, last]) => `<section><h4>${esc(title)}</h4>` +
        [[t("tags.plays"), count || 0], [t("col.last_played"), last ? fmtDate(last) : "–"]]
          .map(([label, v]) => `<div><span>${esc(label)}</span><b>${esc(String(v))}</b></div>`).join("") + "</section>").join("");
  }
  renderTagsRating();
}
function renderTagsRating() {
  if (!TAGS_RATING) return;
  document.getElementById("tagsRating").innerHTML = ratingStarsHtml(TAGS_RATING.value, "data-ratedraft", {tab: true})
    + (TAGS_RATING.value === null ? `<small>${esc(t("tags.multiple_values_placeholder"))}</small>` : "");
}
function ratingChangePending() { return !!TAGS_RATING && TAGS_RATING.value !== TAGS_RATING.initial; }
// Markierung und Zuruecksetzen-Knopf, von refreshTagsChanged() aufgerufen.
function syncTagsRatingChanged() {
  const field = document.getElementById("tagsRatingField"), changed = ratingChangePending();
  field.classList.toggle("chg", changed);
  setTagsFieldReset(field, changed ? TAGS_RATING.initial === null
    ? t("tags.multiple_values_placeholder") : ratingLabel(TAGS_RATING.initial) : "", changed ? () => {
    TAGS_RATING.value = TAGS_RATING.initial;
    renderTagsRating();
    refreshTagsChanged();
  } : null);
}

// ── Herkunft im Tags-Dialog ─────────────────────────────────────────
// Freitext mit Vorschlaegen: was in der Bibliothek schon vorkommt, danach gaengige Shops
// (gleiche Schreibweise von Anfang an). Kein Feld aus TAGS_BULK_FIELD_MAP: die gehen in
// die Datei und werden bei Schreibschutz gesperrt.
function sourceSuggestions(q) {
  return ["Amazon", "Beatport", "iTunes", "SoundCloud", "Volumo"].filter(v => v.toLowerCase().includes(q));
}
// Zeile mit Herkunft: Track der Bibliothek oder Einzelpruefung an ihrem Ort. Deren Angabe
// steht bis zum Aufnehmen nur im Server (_drop_origins).
function sourceRow(r) { return ratingRow(r) || (r && r.nativePath ? r : null); }
// Speichern wie saveRating(): ein Aufruf fuer alle Pfade, ohne zu zeichnen.
async function saveSource(paths, value) {
  const res = await fetch("/api/track-source", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({paths, source: value})});
  const data = await res.json();
  if (!data.ok) throw new Error(data.error || t("error.unknown"));
  RATING_REV = ratingMark() + 1;
  SOURCE_SAVED = SOURCE_SAVED || Object.create(null);
  for (const p of paths) {
    SOURCE_SAVED[p] = RATING_REV;
    const row = ROW_BY_PATH.get(p);
    if (row) row.pu = data.source;
    for (const d of drops) if (d.p === p) d.pu = data.source;
  }
  invalidateFieldValueCache();
  recomputeAllSmart();
}
// rows wie bei setupTagsRating(). Unterschiedliche Werte: leeres Feld mit Hinweis, der
// Papierkorb am Label leert dann alle.
function setupTagsSource(rows, draft) {
  const own = rows.map(sourceRow).filter(Boolean), input = document.getElementById("tagsSource");
  const values = new Set(own.map(r => r.pu || "")), mixed = values.size > 1;
  const initial = values.size === 1 ? [...values][0] : "";
  TAGS_SOURCE = own.length ? {initial, mixed, clear: false} : null;
  document.getElementById("tagsSourceField").hidden = !own.length;
  attachAutocomplete(input, "pu", {extra: {more: sourceSuggestions}});
  input.disabled = false;
  input.value = draft === undefined ? initial : draft;
  input.placeholder = mixed ? t("tags.multiple_values_placeholder") : "";
  renderTagsSourceClear();
}
function renderTagsSourceClear() {
  const label = document.querySelector("#tagsSourceField > label"), old = label.querySelector(".tagsclear");
  if (old) old.remove();
  if (!TAGS_SOURCE || !TAGS_SOURCE.mixed) return;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "tagsreset tagsclear";
  btn.innerHTML = ICONS.trash;
  btn.title = t("tags.clear_all");
  btn.onclick = ev => {
    ev.preventDefault(); ev.stopPropagation();
    const input = document.getElementById("tagsSource");
    TAGS_SOURCE.clear = true;
    input.value = "";
    input.disabled = true;
    input.placeholder = t("tags.clear_placeholder");
    refreshTagsChanged();
  };
  label.append(btn);
}
function tagsSourceValue() { return document.getElementById("tagsSource").value.trim(); }
function sourceChangePending() {
  return !!TAGS_SOURCE && (tagsSourceValue() !== TAGS_SOURCE.initial || TAGS_SOURCE.clear);
}
// Markierung und Zuruecksetzen-Knopf, von refreshTagsChanged() aufgerufen.
function syncTagsSourceChanged() {
  const field = document.getElementById("tagsSourceField"), changed = sourceChangePending();
  field.classList.toggle("chg", changed);
  setTagsFieldReset(field, changed ? TAGS_SOURCE.mixed ? t("tags.multiple_values_placeholder")
    : tagsOriginalLabel([TAGS_SOURCE.initial]) : "", changed ? () => {
    const input = document.getElementById("tagsSource");
    TAGS_SOURCE.clear = false;
    input.disabled = false;
    input.value = TAGS_SOURCE.initial;
    input.placeholder = TAGS_SOURCE.mixed ? t("tags.multiple_values_placeholder") : "";
    refreshTagsChanged();
  } : null);
}

// ── Rueckfragen: Bewertung in Rekordbox geaendert ────────────────────────
async function refreshRatingChanges() {
  try {
    const d = await fetch("/api/rating-changes", {cache: "no-store"}).then(r => r.json());
    RATING_GROUPS = d.ok && d.available ? (d.groups || []) : [];
  } catch { /* bleibt auf dem letzten Stand */ }
  renderSourcesDot();
  return ratingGroups();
}
function ratingGroupText(g) {
  const rb = ratingText(g.rb), mine = ratingText(g.mine);
  if (g.kind === "import") return t("rating.g_import", {rb});
  if (g.kind === "removed") return t("rating.g_removed", {mine});
  return t("rating.g_conflict", {rb, mine: mine || t("rating.none")});
}
function openRatingDialog() {
  const ov = document.getElementById("ratingOverlay"), list = document.getElementById("ratingList");
  const choice = new Map();                     // id -> take | keep | later
  const draw = () => {
    list.innerHTML = ratingGroups().map(g => {
      const c = choice.get(g.id) || "later";
      const btn = (val, label, hint) => `<button type="button" class="lsbtn${c === val ? " on" : ""}"
        data-rategroup="${esc(String(g.id))}" data-val="${val}" title="${esc(label)}" data-tip-hint="${esc(hint)}">${esc(label)}</button>`;
      return `<div class="mytagrow">
        <span class="mytagtext"><b>${esc(ratingGroupText(g))}</b>
          <small title="${esc(mytagTrackList(g))}" data-tip-plain="1">${esc(t("mytag.tracks", {count: g.paths.length}))}</small></span>
        <span class="layoutswitch">
          ${btn("take", t("rating.take"), t("rating.take_hint"))}
          ${btn("keep", t("rating.keep"), t(g.kind === "import" ? "rating.keep_import_hint" : "rating.keep_hint"))}
          ${btn("later", t("mytag.later"), t("rating.later_hint"))}
        </span></div>`;
    }).join("") || `<div class="mytagrow"><small>${esc(t("mytag.none"))}</small></div>`;
    document.getElementById("ratingApply").disabled = ![...choice.values()].some(v => v !== "later");
  };
  list.onclick = ev => {
    const b = ev.target.closest("[data-rategroup]");
    if (!b) return;
    const g = ratingGroups().find(x => String(x.id) === b.dataset.rategroup);
    if (g) choice.set(g.id, b.dataset.val);
    draw();
  };
  const setAll = val => { ratingGroups().forEach(g => choice.set(g.id, val)); draw(); };
  document.getElementById("ratingAllTake").onclick = () => setAll("take");
  document.getElementById("ratingAllKeep").onclick = () => setAll("keep");
  document.getElementById("ratingAllLater").onclick = () => setAll("later");
  const close = () => { ov.style.display = "none"; document.onkeydown = null; list.innerHTML = ""; };
  document.getElementById("ratingClose").onclick = close;
  document.onkeydown = ev => { if (ev.key === "Escape") close(); };
  document.getElementById("ratingApply").onclick = async () => {
    const decisions = ratingGroups().filter(g => (choice.get(g.id) || "later") !== "later")
      .map(g => ({action: choice.get(g.id), mine: g.mine, rb: g.rb, paths: g.paths}));
    if (!decisions.length) return;
    const apply = document.getElementById("ratingApply");
    apply.disabled = true;
    const mark = ratingMark();
    try {
      const res = await fetch("/api/rating-resolve", {method: "POST",
        headers: {"Content-Type": "application/json"}, body: JSON.stringify({decisions})});
      const data = await res.json();
      if (!data.ok) throw new Error(data.error || t("error.unknown"));
      applyTrackStats(data.stats, mark);
      RATING_GROUPS = data.groups || [];
      renderSourcesDot();
      refreshRbDiffSoon();
      recomputeAllSmart(); renderTree(); render(); renderPlayerBar();
      note(t("rating.done", {count: data.changed}));
      choice.clear();
      if (ratingGroups().length) draw(); else close();
    } catch (err) {
      note(t("mytag.failed", {error: err.message}), true);
      apply.disabled = false;
    }
  };
  draw();
  ov.style.display = "flex";
}
// Nach dem Rekordbox-Abgleich: erst die My Tags, danach die Bewertungen fragen.
async function askRekordboxChanges() {
  const [tags, stars] = [await refreshMytagChanges(), await refreshRatingChanges()];
  if (tags.length) openMytagDialog(() => { if (ratingGroups().length) openRatingDialog(); });
  else if (stars.length) openRatingDialog();
}
