// Pruefungen fuer die Oberflaeche, laufen in node (tests/test_frontend.py).
// Die Funktionen kommen aus den echten Dateien: load() schneidet benannte
// Deklarationen der obersten Ebene heraus und holt nach, was sie brauchen.
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const UI = path.join(__dirname, "..", "app", "webui");
const read = f => fs.readFileSync(path.join(UI, f), "utf8");
const SOURCE = ["i18n/de.js", "i18n/en.js", "lucide-icons.js", "app.js", "replace.js", "dj.js", "generator.js", "backup.js", "rbsmart.js", "rating.js"].map(read).join("\n");

// Gemerkt: jede Suche geht durch den ganzen Quelltext (~2 MB).
const DECLARATIONS = new Map();
function declaration(name) {
  if (!DECLARATIONS.has(name)) DECLARATIONS.set(name, findDeclaration(name));
  return DECLARATIONS.get(name);
}
function findDeclaration(name) {
  const m = new RegExp(`^(?:async )?function ${name}\\(|^(?:const|let|var) ${name}\\b`, "m").exec(SOURCE);
  if (!m) return null;
  if (!m[0].includes("function")) {
    // Bis zum ersten Zeilenende, ab dem der Ausdruck vollstaendig ist.
    let end = m.index;
    for (;;) {
      end = SOURCE.indexOf(";", end) + 1;
      if (!end) return null;
      const code = SOURCE.slice(m.index, end).replace(/^(const|let)/, "var");
      try { new vm.Script(code); return code; } catch (e) { /* weiter */ }
    }
  }
  return SOURCE.slice(m.index, SOURCE.indexOf("\n}\n", m.index) + 2);
}

function load(fakes, run) {
  const ctx = vm.createContext({console, ...fakes});
  // Fehlt ein Name, erst dessen Deklaration laden (die selbst wieder etwas
  // brauchen kann), dann denselben Code noch einmal.
  const exec = (code, depth) => {
    for (;;) {
      try { return vm.runInContext(code, ctx); } catch (e) {
        const missing = /^(\w+) is not defined$/.exec(e.message || "");
        const dep = missing && depth < 30 && declaration(missing[1]);
        if (!dep) throw e;
        exec(dep, depth + 1);
      }
    }
  };
  return exec(`(${run})()`, 0);
}
const same = (a, b, msg) => assert.deepStrictEqual(JSON.parse(JSON.stringify(a)), b, msg);

// Rekordbox-Warteschlange aus app.js mit nachgebautem Server: routes = {url: body => Antwort}.
function rbQueue(routes, opts = {}) {
  const seen = [], calls = [], failures = [], level = w => (w === "soft" ? "warn" : w ? "error" : "ok");
  let reloads = 0;
  const trees = {music: {nodes: []}, rekordbox: {loaded: true, loading: false, base: opts.base || [
    {id: "1", parent: null, kind: "playlist", name: "Eins", seq: 1, count: 5}, {id: "2", parent: null, kind: "smart", name: "Zwei", seq: 2, count: 3}]}};
  // Vorgemerktes im nachgebauten Server (rbjobs.py): merkt sich Auftraege, uebertraegt sie einzeln.
  const jobs = opts.jobs || [];
  const plan = {
    "/api/rekordbox-jobs": b => {
      const paths = (b.paths || []).filter(p => !(opts.inList || []).includes(p)), skipped = (b.paths || []).filter(p => !paths.includes(p));
      const id = b.op === "add" && !paths.length ? null : 1 + Math.max(0, ...jobs.map(j => j.id));
      if (id) jobs.push({id, op: b.op, node_id: b.id || null, parent_id: b.parent_id || null, before_id: b.before_id || null,
        name: b.name || null, node_name: b.node_name || null, folder: !!b.folder, tmp_id: b.tmp_id || null, paths, error: null});
      return {id, queued: paths, skipped, jobs: [...jobs]};
    },
    "/api/rekordbox-jobs-discard": b => { for (const id of b.ids) jobs.splice(jobs.findIndex(j => j.id === id), 1); return {jobs: [...jobs]}; },
    "/api/rekordbox-jobs-step": () => {
      if (opts.steps) return opts.steps.shift()();
      if (opts.startsAfter === 0) throw Object.assign(new Error("laeuft"), {sticky: true});
      if (opts.startsAfter) opts.startsAfter--;
      const job = jobs.shift(), real = job.tmp_id ? "77" : null;
      if (real) for (const j of jobs) for (const k of ["node_id", "parent_id"]) if (j[k] === job.tmp_id) j[k] = real;
      return {job, done: true, left: jobs.length, result: {id: real || job.node_id, added: job.paths, ids: opts.ids}, jobs: [...jobs]};
    },
  };
  const state = {extStyles: {}, treeClosed: [], view: "all", ...opts.state};
  const api = load({
    REKORDBOX_QUALITY_CHECK: false, EXT_TREES: trees, EXT_CONTENTS: new Map(), DATA: ["a", "b"].map(p => ({p, rb: 1})),
    ROW_BY_PATH: new Map(), RB_WRITE_DLG: null, RB_SYNC_COUNTS: null, renderSourcesDot() {}, updateCards() {}, selectView(id) { calls.push({view: id}); },
    openRekordboxWriteDialog() {}, askConfirmSimple: async () => true,
    progressToast: () => ({update() {}, done: x => seen.push(["ok", x]), fail: (x, o) => { seen.push(["error", x]); failures.push(...((o || {}).failures || []).map(f => [f.path, f.error])); }}),
    rbFetchStatus: async () => ({ok: true, running: !!opts.running, jobs: jobs.length}), rbRunning: !!opts.running,
    fetch: async () => ({json: async () => ({ok: true, jobs: [...jobs]})}),
    state, VIEWS: [], window: {scrollY: 0, scrollTo() {}}, setTimeout: setImmediate, syncAllLinks() {},
    t: (k, v) => (k === "tree.copy_name" ? `${v.name} (Kopie)` : k + (v && v.count != null ? ":" + v.count : "")),
    reloadTagsAfterPull: async () => {}, syncMarks: async () => {}, render() {}, renderTree() {}, saveFilters() {},
    EXT_SOURCES: {rekordbox: {prefix: "rb:", root: "root:rekordbox"}, music: {prefix: "mu:", root: "root:music"}},
    loadExtTree: async () => { reloads++; if (opts.refresh) throw new Error("Ansicht"); },
    note: (text, warn) => seen.push([level(warn), text]), undoToast: text => seen.push(["ok", text]),
    rbPost: async (url, body) => { calls.push({url, body}); return (plan[url] || routes[url])(body); },
  }, `() => { [RB_JOBS, RB_QUEUE_BUSY, RB_TMP_IDS, RB_TMP_SEQ, RB_TOUCHED, RB_AFTER, rbEnqueue, rbWorkQueue, rbSettleQueue, rbQueueChanged,
      rbJobFailed, rbAdoptTmp, rbForgetTmp, rbTmpRoot, extCopyLocal, moveExtNode, rbNewTmpId, rbIsTmp, rbShownId, rbRealId, rbOpenJobs, rbSessionToken, rbRefreshAfterWrite, rekordboxAddDone, extWrite, extNodeEdit,
      extNodeStyle, setExtNodeStyle, extAddLocal, extMoveLocal, extCountLocal, extSubtreeIds, extSourceOfView,
      RB_PLAN, RB_PLAN_LOADED, RB_PLAN_BUSY, RB_PLAN_DONE, RB_PLAN_NODES, rbLoadPlan, rbSetPlan, rbPlanApply, rbPlanLabel, rbPlanAppend, rbPlanList, loadExtPlaylist,
      rbCopyWaits, rbPlanJob, rbDiscardPlan, rbLeaveGoneView, rbRunningError, rbReloadOpenList, deleteExtNode, runRekordboxJobs, renameExtJob]; rbOverlay();
    const smart = {create: rbCreateSmart, save: rbSaveSmart};
    return {smart, undo: undoRekordboxRemove, reload: rbLoadPlan, contents: rbPlanList, moveNode: moveExtNode, seed: (id, entry) => EXT_CONTENTS.set("rekordbox:" + id, entry), drop: dropTracksOnRekordbox, duplicate: duplicateExtNode, nodes: () => EXT_TREES.rekordbox.nodes, open: () => rbOpenJobs().length,
      transfer: runRekordboxJobs, discard: rbDiscardPlan, remove: node => deleteExtNode("rekordbox", node), plan: () => RB_PLAN, reopen: rbOverlay,
      busy: () => RB_QUEUE_BUSY, move: (id, before) => extWrite("rekordbox", {node: id, apply: n => extMoveLocal(n, id, null, before),
        plan: () => ({op: "move", id: rbShownId(id), before_id: before, node_name: "x"}),
        run: session => extNodeEdit("rekordbox", {op: "move", id: rbRealId(id), session}), failed() {}})}; }`);
  return {api, seen, calls, failures, opts, state, reloads: () => reloads, idle: async () => { while (api.busy()) await new Promise(r => setImmediate(r)); }};
}

const PHRASE_CARRY_NAMES = `djTouched, djRebuildBeats, djCarryPhrases, djCarryTempo, djPhrasesStay, djPhraseKey, djSnapPhrases, djPhrasesFollow, djPhrasesStale, djTempoNow, djTempoMoved, djTempoSig, djSameTempo,
      djNearestBeat, djLowerBeat, djIsRamp, djRampTimes, djRampBpms, djRampAnchors, djRampPeriods, djRampOctaves, djRampFrom, djGridStartTolerance, djMainBpm,
      djRenumberPhrases, djPhraseIsHigh, djPhraseCategory, djRenumberFrom, djSegBeats`;

const CAMELOT = Object.fromEntries(Array.from({length: 12}, (_, k) => [[k + 1 + "A", 1], [k + 1 + "B", 1]]).flat());

const tests = {
  "Harmonic Mixing: erlaubte Schritte haben eine Richtung"() {
    const gen = load({KEY_TABLE: CAMELOT}, "() => { [genCamelot, genKeyMove]; return {genKeyMove, genKeyOk}; }");
    const move = (a, b) => gen.genKeyMove({ky: a}, {ky: b});
    const from8 = {};
    for (const k of Object.keys(CAMELOT)) if (move("8A", k)) from8[k] = move("8A", k);
    same(from8, {"3A": "drama", "5A": "surprise", "7A": "safe", "8A": "safe", "8B": "safe", "9A": "safe", "10A": "boost"});
    same([move("12A", "2A"), move("12B", "7B"), move("3A", "10A"), move("1A", "10A"), move("10A", "8A"), move("5A", "10A")],
      ["boost", "drama", "drama", "surprise", null, null]);
    assert.equal(move("8A", ""), null);
    // Streng und Locker bleiben, wie sie waren: ohne Richtung, ohne Spruenge.
    const ok = (a, b, mode) => gen.genKeyOk({ky: a}, {ky: b}, mode);
    same(["6A", "10A", "9B", "3A", "5A"].map(k => [ok("8A", k, "strict"), ok("8A", k, "loose"), ok("8A", k, "harmonic")]),
      [[false, true, false], [false, true, true], [false, true, false], [false, false, true], [false, false, true]]);
  },
  async "Aus Playlist entfernen: Abbrechen laesst auch die Vormerkungen"() {
    const real = {key: "a", entryId: "e1", contentId: "c1"}, queued = {key: "b", entryId: null, queued: 3};
    let answer = false;
    const calls = [], jobs = [];
    const api = load({rbRunning: false, RB_PLAN_BUSY: false, rbCopyWaits: () => false, state: {selected: new Set()}, note() {}, t: k => k,
      EXT_CONTENTS: new Map([["rekordbox:1", {entries: [real, queued]}]]),
      currentRekordboxPlaylist: () => ({id: "1", key: "rekordbox:1", name: "x"}), rbEntriesForRows: () => [real, queued],
      askConfirmSimple: async () => answer, rbSetPlan() {}, rbPreviewEntries: (key, next) => { jobs.push(next); },
      rbEnqueue: async job => { jobs.push(job); }, rbPost: async url => { calls.push(url); return {jobs: []}; },
    }, "() => removeFromRekordboxPlaylist");
    await api([{}, {}]);
    same([calls, jobs.length], [[], 0]);
    answer = true;
    await api([{}, {}]);
    same(calls, ["/api/rekordbox-jobs-discard"]);
    same(jobs[0], [queued]);
    assert.equal(jobs.length, 2);
  },
  // Nutzervorgabe: Wunschzeit plus rund 10 %, gemessen ohne Intro/Outro.
  async "Playlist-Builder: Wunschzeit bestimmt die Slotzahl"() {
    const pool = [];
    for (let k = 0; k < 400; k++) pool.push({p: "t" + k, a: "a" + k, ky: "8A", eg: 1 + k % 10, gs: [], du: 200 + (k * 37) % 240});
    const notes = [], none = {querySelectorAll: () => [], querySelector: () => null};
    let rows = pool;
    const gen = load({KEY_TABLE: CAMELOT, GEN: null, apiMode: true, document: none, genPool: () => rows, genScheduleSave() {}, genRender() {},
      note: text => notes.push(text), t: k => k, GENERATOR_CURVES: [],
      // Intro und Outro je 30 s: gezaehlt werden du - 60.
      fetch: async (url, req) => ({ok: true, json: async () => ({phrases: Object.fromEntries(JSON.parse(req.body).paths.map(p => {
        const du = pool[Number(p.slice(1))].du;
        return [p, [{kind: "intro", start: 0, end: 30}, {kind: "chorus", start: 30, end: du - 30}, {kind: "outro", start: du - 30, end: du}]];
      }))})}),
    }, `() => { [genRanks, genRng, genCandidates, genKeyOk, genCamelot, genKeyMove, genMoveCost, genBpmOk, genStyleSim, genFill, genFillSlots, genFillToTime, genEstimateCount,
        genMeanSeconds, genTrackSeconds, genGoalSeconds, genCleanDuration, genPhrasesReady, genLoadPlaytimePhrases, genUpdatePlaytime, genPlaytime,
        genSetCount, genResample, genPresetValue, genClampE, genCurveOf, GEN_PHRASES, GEN_PHRASES_LOADING];
      return {genCleanDuration, fill: (g, which) => { GEN = g; return genFill(which); }}; }`);
    const make = (duration, n = 4) => ({seed: 5, tracks: Array(n).fill(null), cfg: {preset: "balanced", duration, slots: Array.from({length: n}, () => ({e: 5, lock: false})),
      gates: {bpm: "any", key: "any"}, knobs: {}, mode: "lean", cohesion: 0}});
    const minutes = g => g.tracks.reduce((a, r) => a + (r ? r.du - 60 : 0), 0) / 60;
    for (const want of [30, 60, 180]) {
      const g = make(want);
      await gen.fill(g, "empty");
      assert.ok(minutes(g) >= want * 1.1 - 3 && minutes(g) <= want * 1.1 + 3, `${want}: ${minutes(g)}`);
      assert.ok(g.tracks.every(Boolean) && g.tracks.length === g.cfg.slots.length && new Set(g.tracks).size === g.tracks.length);
    }
    // Gesperrtes und schon Belegtes bleibt, auch wenn das Ziel damit schon ueberschritten ist.
    const g = make(10, 6);
    g.tracks = pool.slice(0, 6); g.cfg.slots[5].lock = true;
    await gen.fill(g, "empty");
    same(g.tracks.map(r => r.p), ["t0", "t1", "t2", "t3", "t4", "t5"]);
    await gen.fill(g, "all");
    assert.ok(g.tracks.some(r => r.p === "t5"), "gesperrter Track noch da");
    same(notes, []);
    // Neu wuerfeln meidet, was schon im Set stand (derselbe Pool, dieselbe Kurve).
    const again = make(60);
    await gen.fill(again, "empty");
    const was = new Set(again.tracks.map(r => r.p));
    await gen.fill(again, "all");
    const kept = again.tracks.filter(r => was.has(r.p)).length;
    assert.equal(kept, 0, `wieder dieselben: ${kept} von ${again.tracks.length}`);
    // Zu wenig Tracks: alles, was passt, ohne leere Slots, und ein Hinweis.
    rows = pool.slice(0, 3);
    const few = make(60);
    await gen.fill(few, "empty");
    assert.equal(few.tracks.filter(Boolean).length, few.tracks.length);
    same(notes, ["gen.duration_short"]);
    same(["", "0", "-5", "60", 99999, null].map(gen.genCleanDuration), [null, null, null, 60, 1440, null]);
  },
  // Sonst ergaenzt oder kuerzt genFillToTime() die Slots beim naechsten Fuellen wieder.
  "Playlist-Builder: Slot von Hand dazu oder weg hebt die Wunschzeit auf"() {
    const make = () => ({seed: 1, tracks: [{p: "a"}, {p: "b"}], cfg: {preset: "custom", duration: 60, slots: [{e: 5}, {e: 5}], gates: {}, knobs: {}}});
    const click = load({GEN: null, genScheduleSave() {}, genRender() {}},
      "() => { [genOnClick, genSetCountByHand, genSetCount]; return (g, dataset) => { GEN = g; genOnClick({target: {closest: () => ({dataset, classList: {contains: () => false}})}}); return g; }; }");
    for (const [dataset, count] of [[{act: "addslot"}, 3], [{act: "slot-del", slot: "0"}, 1]]) {
      const g = click(make(), dataset);
      same([g.cfg.duration, g.cfg.slots.length, g.tracks.length], [null, count, count]);
    }
  },
  "Harmonic Mixing: Fuellen haelt Abstand zwischen Spruengen"() {
    const pool = [];
    for (const ky of Object.keys(CAMELOT)) for (let e = 1; e <= 10; e++) for (let k = 0; k < 3; k++) pool.push({p: `${ky}-${e}-${k}`, a: `${ky}${e}${k}`, ky, eg: e, gs: []});
    // Einmal laden, je Lauf nur GEN tauschen: jedes load() durchsucht den ganzen Quelltext.
    const gen = load({KEY_TABLE: CAMELOT, GEN: null, genPool: () => pool, genScheduleSave() {}, genRender() {}, note() {}, t: k => k},
      `() => { [genRanks, genRng, genCandidates, genJumpWish, genRises, genJumpSlots, genJumpRest, genMoveCost, genIsJump, genKeyMove, genSafeSteps,
        genCamelot, genKeyOk, genBpmOk, genStyleSim, genFill, genFillSlots]; return {genKeyMove, fill: (g, which = "empty") => { GEN = g; genFill(which); }}; }`);
    const fill = (energy, seed, tracks = [], lock = []) => {
      const slots = energy.map((e, i) => ({e, lock: lock.includes(i)}));
      const GEN = {seed, tracks: energy.map((_, i) => tracks[i] || null),
        cfg: {slots, gates: {bpm: "any", key: "harmonic"}, knobs: {}, mode: "lean", cohesion: 0}};
      gen.fill(GEN);
      const moves = GEN.tracks.slice(1).map((r, i) => gen.genKeyMove(GEN.tracks[i], r));
      if (lock.length) return moves;
      assert.ok(moves.every(Boolean), "kein Clash");
      const at = moves.map((m, i) => (m === "safe" ? -1 : i)).filter(i => i >= 0);
      at.slice(1).forEach((k, i) => assert.ok(k - at[i] > 4, `Spruenge zu dicht: ${moves}`));
      return moves;
    };
    const count = (runs, kind) => runs.flat().filter(m => m === kind).length;
    const seeds = Array.from({length: 40}, (_, k) => k * 7919 + 1);
    const rising = seeds.map(s => fill(Array.from({length: 16}, (_, i) => 2 + i * 0.5), s));
    const falling = seeds.map(s => fill(Array.from({length: 16}, (_, i) => 9.5 - i * 0.5), s));
    assert.ok(count(rising, "boost") > 40 && count(rising, "drama") > 5);
    assert.ok(count(rising, "boost") > count(rising, "drama"));
    same([count(falling, "boost"), count(falling, "drama")], [0, 0]);
    const rare = count(rising, "surprise") + count(falling, "surprise");
    assert.ok(rare > 0 && rare < 80, `selten: ${rare}`);
    // Einen Slot neu wuerfeln: der ungesperrte Folgetrack zaehlt mit, kein Clash, Abstand bleibt.
    for (const seed of seeds) {
      const g = {seed, tracks: Array(16).fill(null), cfg: {slots: Array.from({length: 16}, (_, i) => ({e: 2 + i * 0.5})),
        gates: {bpm: "any", key: "harmonic"}, knobs: {}, mode: "lean", cohesion: 0}};
      gen.fill(g);
      for (const slot of [3, 7, 11]) gen.fill(g, slot);
      const moves = g.tracks.slice(1).map((r, i) => gen.genKeyMove(g.tracks[i], r));
      assert.ok(moves.every(Boolean), `Clash: ${moves}`);
      const at = moves.map((m, i) => (m === "safe" ? -1 : i)).filter(i => i >= 0);
      at.slice(1).forEach((k, i) => assert.ok(k - at[i] > 4, `Spruenge zu dicht: ${moves}`));
    }
    // Gesperrter Track bei fallender Kurve: wird angesteuert statt angesprungen.
    const into = seeds.map(s => fill(Array.from({length: 12}, (_, i) => 9 - i * 0.5), s,
      {8: pool.find(r => r.ky === "8A" && r.eg === 5)}, [8])[7]);
    assert.ok(into.every(Boolean) && into.filter(m => m !== "safe").length <= 4, `Spruenge in den gesperrten Track: ${into}`);
    // Gesperrter Sprung 8A -> 10A (Index 8 -> 9): in seiner Naehe springt nichts. Ausgenommen
    // die beiden Uebergaenge zum gesperrten Track hin, dort fehlt manchmal ein sicherer Weg.
    const by = ky => pool.find(r => r.ky === ky && r.eg === 5);
    for (const s of seeds) {
      const moves = fill(Array.from({length: 14}, (_, i) => 3 + i * 0.5), s, {8: by("8A"), 9: by("10A")}, [8, 9]);
      same([5, 6, 10, 11, 12, 13].map(slot => moves[slot - 1]), Array(6).fill("safe"));
    }
  },
  "Harmonic Mixing: ohne passende Tonart lieber ein zweiter Sprung als ein Clash"() {
    const row = (ky, p = ky) => ({p, a: p, ky, eg: 5, gs: []});
    const g = {tracks: [row("8A"), row("10A"), null], cfg: {slots: [{e: 5}, {e: 5}, {e: 5}], knobs: {}, mode: "lean", cohesion: 0,
      gates: {bpm: "any", key: "harmonic"}}};
    const pick = pool => load({KEY_TABLE: CAMELOT, g, pool}, "() => genCandidates(g, 2, pool, {}, new Set())").map(c => c.r.ky);
    same(pick([row("12A"), row("11A"), row("1A")]), ["11A"]);
    same(pick([row("12A"), row("1A")]), ["12A"]);
    same(pick([row("1A")]), ["1A"]);
    // Gelockerte Stufe (hier: kein Tempo passt): ein Sprung steht vor dem Clash.
    const bpm = (ky, bp) => ({...row(ky), bp});
    const late = {tracks: [bpm("8A", 128), null], cfg: {...g.cfg, slots: [{e: 5}, {e: 5}], gates: {bpm: "3", half: false, key: "harmonic"}}};
    same(load({KEY_TABLE: CAMELOT, late, pool: [bpm("1B", 141), bpm("10A", 140)], tempoEnds: r => ({start: r.bp, end: r.bp})},
      "() => genCandidates(late, 1, pool, {}, new Set())").map(c => c.r.ky), ["10A", "1B"]);
  },
  async "Dateien oeffnen: Zeilen erscheinen waehrend des Laufs, Abbrechen beendet ihn"() {
    // Jede Messung dauert eine Sekunde; `at(n)` laeuft, waehrend Datei n gemessen wird.
    const run = async (count, at = () => {}) => {
      let now = 0;
      const ctl = {drops: [], detail: null, drawn: [], asked: [], done: null, cancel: null, auto: []};
      const fakes = {console, ctl, drops: ctl.drops, BPMKEY_AUTO: ["key"], BPMKEY_AVAILABLE: true, GENREMOOD_AUTO: [],
        GENREMOOD_AVAILABLE: false, t: (k, v) => k + (v ? JSON.stringify(v) : ""), setDropsVisible() {},
        performance: {now: () => now}, document: {querySelector: s => (s.includes("detail") ? ctl.detail : null)},
        renderDrops: () => { ctl.detail = null; ctl.drawn.push(ctl.drops.map(r => r.p)); },
        fromServerRow: row => ({p: row.path}), analyseBpmKey: async (rows, isDrop, opts) => { ctl.auto.push([...rows.map(r => r.p), ...opts.parts]); },
        progressToast: (text, opts) => { ctl.cancel = opts && opts.onCancel;
          return {update() {}, done: (text, warn, o) => { ctl.done = {text, warn, fails: o.failures.length}; }}; },
        fetch: async (url, req) => {
          const [path] = JSON.parse(req.body).paths;
          ctl.asked.push(path);
          now += 1000;
          at(ctl.asked.length, ctl);
          return {json: async () => (path === "bad" ? {ok: false, error: "x"} : {ok: true, rows: [{path}]})};
        }, count};
      const paths = Array.from({length: count}, (_, k) => (k === 2 ? "bad" : "f" + (k + 1)));
      await load({...fakes, paths}, "() => { [analysePathsSequential, DROP_DRAW_MS]; return checkPickedPaths(paths); }");
      return ctl;
    };
    let c = await run(6);
    same(c.drawn[0], ["f1"]);                                   // gleich nach der ersten Datei
    assert.ok(c.drawn.length > 2 && c.drawn.length < 6);        // danach gedrosselt
    same(c.drops.map(r => r.p), ["f6", "f5", "f4", "f2", "f1"]);
    same([c.done.warn, c.done.fails], ["soft", 1]);
    same(c.auto, [["f1", "f2", "f4", "f5", "f6", "key"]]);
    // Aufgeklappter Track: erst am Ende wieder zeichnen.
    c = await run(6, (n, x) => { if (n === 2) x.detail = {}; });
    same(c.drawn.map(d => d.length), [1, 5]);
    // Abbrechen waehrend Datei 4: sie wird noch fertig, danach kommt keine mehr, auch kein Auto-Lauf.
    c = await run(6, (n, x) => { if (n === 4) x.cancel(); });
    same(c.asked.length, 4);
    same(c.drops.map(r => r.p), ["f4", "f2", "f1"]);
    assert.ok(c.done.text.startsWith("drop.pick.cancelled") && c.done.warn === "soft");
    same(c.auto, []);
    // Erst bei der letzten Datei geklickt: der Lauf ist vollstaendig.
    c = await run(2, (n, x) => { if (n === 2) x.cancel(); });
    assert.ok(c.done.text.startsWith("drop.pick.done"));
    // Eine einzelne Datei hat keinen Abbrechen-Knopf.
    assert.equal((await run(1)).cancel, null);
  },
  "Rampe ueber die Oktave: Tempi passen zur Schlagzahl"() {
    // Dieselben Werte wie test_ramp_periods_follow_beat_count (tests/test_tempolines.py).
    for (const [a, b, span, beats, want] of [[70, 128, 28.632, 64, [140, 128]], [70, 128, 28.632, 44, [70, 128]],
        [70, 128, 28.632, 32, [70, 64]], [128, 70, 28.709, 64, [128, 140]], [100, 128, 16.94, 32, [100, 128]]]) {
      const p = load({a, b, span, beats}, "() => djRampPeriods(a, b, span, beats)");
      same(p.map(x => Math.round(60 / x)), want);
    }
    const ed = {segs: [{t: 0, bpm: 70, n: 1}, {t: 57.0243, bpm: 70, n: 1, ramp: {beats: 44, anchors: []}}, {t: 85.6565, bpm: 128, n: 1}]};
    assert.equal(load({ed}, "() => djRampDefaultBeats(ed, 1)"), 44);
    assert.equal(load({ed}, "() => djRampDefaultBeats(ed, 1, djRampOctaves(70, 128)[1])"), 64);
  },
  "Rampe ueber die Oktave: gerades Stueck darin zerlegt sie nicht"() {
    const beats = [];
    let t = 0, n = 0;
    const add = (count, bpm) => { for (let k = 0; k < count; k++, n++) { beats.push([Math.round(t), n % 4 + 1]); t += 60000 / bpm(k); } };
    add(32, () => 70);
    const from = t / 1000;
    add(24, k => 140 - k * 0.3 + (k % 2 ? 2 : -2));
    add(14, () => 132);
    add(26, k => 131.5 - k * 0.13 + (k % 2 ? 2 : -2));
    add(64, () => 128);
    const segs = load({beats}, "() => djSegmentsFromBeats(beats)");
    same(segs.map(s => (s.ramp ? s.ramp.beats : 0)), [0, 64, 0]);
    assert.ok(Math.abs(segs[1].t - from) < 0.002);
    // Ein eigenes Tempo ausserhalb der beiden Nachbarn bleibt ein Abschnitt.
    beats.length = t = n = 0;
    add(32, () => 100); add(8, k => 101 + 3 * k); add(16, () => 140); add(8, k => 138 - k * 1.4); add(64, () => 126);
    assert.ok(load({beats}, "() => djSegmentsFromBeats(beats)").some(s => !s.ramp && Math.round(s.bpm) === 140));
  },
  "Rampe ueber die Oktave: vorher gespeicherte bleibt, wie sie ist"() {
    const seg = {t: 100, bpm: 124, n: 1, ramp: {beats: 16, anchors: [[8, 104.1]]}};
    const times = ramp => load({ramp, seg}, `() => {
      const ed = {segs: [{t: 0, bpm: 124, n: 1}, {...seg, ramp: djRampFromServer(ramp)}, {t: 108, bpm: 70, n: 1}]};
      return Array.from(djRampTimes(ed, 1));
    }`);
    const old = times(seg.ramp), now = times({...seg.ramp, octave: true});
    // Ohne die Angabe beginnt sie mit dem Abstand von 124 BPM, mit ihr im halben Tempo.
    assert.ok(Math.abs(old[1] - 100 - 60 / 124) < 0.02, "Anfang im alten Tempo: " + (old[1] - 100));
    assert.ok(Math.max(...old.map((t, k) => Math.abs(t - now[k]))) > 0.02);
    same(load({}, "() => [djRampFromServer({beats: 4, tempos: [1], octave: true}), djRampFromServer({beats: 4})]"),
      [{beats: 4, anchors: [], octave: true}, {beats: 4, anchors: []}]);
  },
  async "Rampe: zweites Einpassen waehrend eines laufenden geht nicht verloren"() {
    const run = async change => {
      const ed = {path: "/a", segs: [{t: 0, bpm: 70, n: 1}, {t: 57, bpm: 70, n: 1, ramp: {beats: 44, anchors: []}}, {t: 85, bpm: 128, n: 1}]};
      const sent = [], answers = [];
      const fakes = {ed, t: k => k, note: () => {}, djRenderTools: () => {}, djTouched: () => {}, djPush: () => {}, djRenumberFrom: () => {},
        fetch: (url, req) => {
          const b = JSON.parse(req.body);
          sent.push([b.segs[2].t, b.only, b.measure]);
          return new Promise(done => answers.push(() => done({ok: true, json: async () => (
            {ok: true, tempos: [], ramps: [{i: 1, count: 64, beats: [[1, 57.4, 1]], supports: []}]})})));
        }};
      const step = async () => { answers.shift()(); await new Promise(setImmediate); await new Promise(setImmediate); };
      const fit = "[djRampFit, djRampSig, djRampAnchors, djAnchorManual, djManualAnchors, djIsRamp, djRampFrom, djSegBeats];";
      load(fakes, `() => { ${fit} djRampFit(ed, 1, true, true); }`);
      change(ed, () => load(fakes, `() => { ${fit} djRampFit(ed, 1, true, true); }`));
      while (answers.length) await step();
      return {sent, ramp: ed.segs[1].ramp, busy: ed.rampFitBusy};
    };
    let got = await run((ed, again) => { ed.segs[2].t = 85.6565; again(); });
    same(got.sent, [[85, 1, true], [85.6565, 1, true]]);
    same([got.ramp.beats, got.ramp.octave, got.busy], [64, true, false], "die Wahl der Schlagzahl kommt an");
    // Danach rueckgaengig gemacht: der vorgemerkte Aufruf gilt nicht mehr.
    got = await run((ed, again) => { ed.segs[2].t = 85.6565; again(); ed.segs[2].t = 84; });
    same([got.sent.length, got.ramp.beats], [1, 44]);
  },
  async "Rampen analysieren: alle auf einmal, ein Rueckgaengig-Schritt"() {
    const seg = (t, bpm, ramp) => ({t, bpm, n: 1, ...(ramp ? {ramp: {beats: 4, anchors: [[1, t + 0.5, 1], [2, t + 1]]}} : {})});
    const ed = {path: "/a", segs: [seg(0, 128), seg(10, 128, 1), seg(20, 128), seg(30, 128, 1), seg(40, 128)]};
    let sent, pushed = 0;
    const notes = [];
    load({ed, t: (k, v) => [k, v && (v.bpm || v.n)].join(":"), note: x => notes.push(x), djRenderTools: () => {}, djTouched: () => {}, djPush: () => pushed++,
      fetch: async (url, req) => { sent = JSON.parse(req.body); return {ok: true, json: async () => ({ok: true, tempos: [{i: 2, t: 20, bpm: 110}],
        ramps: [{i: 1, count: 5, beats: [[1, 10.5, 0], [2, 11.1, 0.9], [3, 12, 0]], supports: [[3, 12]]}, {i: 3, count: 4, beats: [[1, 30.5, 0], [2, 31, 0]], supports: []}]})}; }},
      "() => { [djRampSig, djRampAnchors, djAnchorManual, djManualAnchors, djIsRamp, djRenumberFrom, djSegBeats, djFmtBpm, djRampFrom]; djRampFit(ed, -1, false, true); }");
    await new Promise(setImmediate); await new Promise(setImmediate);
    same([sent.only, sent.segs[1].ramp.anchors, pushed], [null, [[1, 10.5, 1]], 1]);
    same(ed.segs[1].ramp, {beats: 5, anchors: [[1, 10.5, 1], [2, 11.1], [3, 12]], octave: true});
    same([ed.segs[2].bpm, ed.segs[3].bpm, ed.segs[3].ramp.anchors.length, ed.segs[2].n], [110, 110, 2, 2]);
    same(notes, ["dj.ramps_done:1 dj.ramps_tempos:110.00"]);
  },
  async "Rampen messen: gezaehlt wird nur neu, was sich geaendert hat"() {
    const fit = async (segs, answer, measure) => {
      const ed = {path: "/a", segs};
      load({ed, t: k => k, note: () => {}, djRenderTools: () => {}, djTouched: () => {}, djPush: () => {},
        fetch: async () => ({ok: true, json: async () => ({ok: true, tempos: [], joints: [], ...answer})})},
        `() => { [djRampSig, djRampAnchors, djAnchorManual, djManualAnchors, djIsRamp, djRenumberFrom, djRenumberBack, djSegBeats, djFmtBpm, djRampFrom];
          djRampFit(ed, 1, true, ${measure}); }`);
      await new Promise(setImmediate); await new Promise(setImmediate);
      return ed.segs;
    };
    const ramp = (count, i = 1) => ({i, count, beats: [[1, 48.5, 1]], supports: []});
    // Gleiche Schlagzahl: eine 1, die nicht zur durchgehenden Zaehlung passt, bleibt.
    const grid = () => [{t: 0, bpm: 120, n: 1}, {t: 48, bpm: 120, n: 1, ramp: {beats: 16, anchors: []}},
                        {t: 56, bpm: 120, n: 1}, {t: 71, bpm: 120, n: 1}];
    same((await fit(grid(), {ramps: [ramp(16)]}, false)).map(s => s.n), [1, 1, 1, 1]);
    same((await fit(grid(), {ramps: [ramp(17)]}, true)).map(s => s.n), [1, 1, 2, 4]);
    // Tempo vor der Rampe berichtigt (98 statt 96 Schlaege): die 1 an der Marke bleibt.
    const segs = await fit(grid(), {tempos: [{i: 0, t: 0, bpm: 122.5}], ramps: [ramp(16)]}, true);
    same([segs[0].bpm, ...segs.map(s => s.n)], [122.5, 3, 1, 1, 1]);
  },
  async "Rampen direkt hintereinander: Tempo an der gemeinsamen Marke"() {
    const ed = {path: "/a", segs: [{t: 0, bpm: 100, n: 1}, {t: 48, bpm: 100, n: 1, ramp: {beats: 16, anchors: [], octave: true}},
      {t: 56.7, bpm: 100, n: 1, ramp: {beats: 16, anchors: [], octave: true}}, {t: 64, bpm: 140, n: 1}]};
    const bpms = i => load({ed, i}, "() => djRampBpms(ed, i)");
    same([bpms(1), bpms(2)], [[100, 100], [100, 140]], "vorher gespeicherte bleiben, wie sie sind");
    load({ed, t: k => k, note: () => {}, djRenderTools: () => {}, djTouched: () => {}, djPush: () => {},
      fetch: async () => ({ok: true, json: async () => ({ok: true, tempos: [], joints: [{i: 2, bpm: 120}],
        ramps: [{i: 1, count: 16, beats: [[1, 48.6, 1]], supports: []}, {i: 2, count: 16, beats: [[1, 57.2, 1]], supports: []}]})})},
      "() => { [djRampSig, djRampAnchors, djAnchorManual, djManualAnchors, djIsRamp, djSegBeats, djRampFrom]; djRampFit(ed, -1, true, true); }");
    await new Promise(setImmediate); await new Promise(setImmediate);
    same([bpms(1), bpms(2)], [[100, 120], [120, 140]]);
    same(load({ed}, "() => djRampFromServer(ed.segs[2].ramp).from"), 120);
    delete ed.segs[1].ramp;
    same(bpms(2), [100, 140], "ohne Rampe davor gilt wieder der Nachbar");
  },
  "Marke vor einem spaet verankerten ersten Abschnitt: Reihenfolge bleibt"() {
    const need = "[djSegIndexAt, djNearestBeat, djLowerBeat, djIsRamp, djSegToStart, djGridStartTolerance];";
    const grid = bpm => ({segs: [{t: 89.5258, bpm, n: 3}], dur: 200, phrases: [], bt: [], bn: [], pos: 62.3});
    const fakes = ed => ({ed, t: k => k, note: x => ed.notes.push(x), djPos: e => e.pos, djPush: () => {}, djCarryPhrases: () => {},
                          djTouched: e => e.rebuild(), djPrefs: () => ({gridHere: true})});
    const run = (ed, code) => {
      ed.notes = [];
      return load({...fakes(ed)}, `() => { ${need} ed.rebuild = () => djRebuildBeats(ed); djRebuildBeats(ed); const before = [Array.from(ed.bt), Array.from(ed.bn)];
        const got = ${code}; djRebuildBeats(ed); return {got, before, after: [Array.from(ed.bt), Array.from(ed.bn)]}; }`);
    };
    const close = (a, b, msg) => {
      assert.equal(a[0].length, b[0].length, msg);
      assert.ok(a[0].every((x, k) => Math.abs(x - b[0][k]) < 1e-6), msg);
      same(a[1], JSON.parse(JSON.stringify(b[1])), msg);
    };
    const ordered = segs => segs.every((s, k) => !k || s.t > segs[k - 1].t);
    for (const code of ["djRampStart(ed)", "djGridFrom(ed)"]) {
      const ed = grid(128), r = run(ed, code);
      assert.equal(ed.segs.length, 2, code);
      assert.ok(ordered(ed.segs), code + " " + JSON.stringify(ed.segs));
      close(r.after, r.before, code + ": Schlaege bleiben");
    }
    // Am ersten Schlag gibt es kein Tempo davor.
    let ed = grid(128);
    ed.pos = 0;
    run(ed, "djRampStart(ed)");
    same([ed.segs.length, ed.notes], [1, ["dj.ramp_start_first"]]);
    ed = grid(128);
    ed.pos = 0;
    assert.equal(run(ed, "djGridFrom(ed)").got, 0);
    assert.equal(ed.segs.length, 1);
    // So gespeicherte Grids oeffnen in richtiger Reihenfolge, mit denselben Schlaegen.
    for (const [a, b] of [[128, 70], [70, 128]]) {
      const stored = [{t: 89.5258, bpm: a, n: 3}, {t: 62.3383, bpm: a, n: 1, ramp: {beats: 48, anchors: [], octave: true}}, {t: 91.0521, bpm: b, n: 1}];
      ed = {...grid(a), segs: JSON.parse(JSON.stringify(stored))};
      const r = run(ed, "(ed.segs = djSegsFromServer({segments: ed.segs}))");
      assert.ok(ordered(ed.segs));
      same(ed.segs.slice(1).map(s => s.t), [62.3383, 91.0521]);
      close(r.after, r.before, "Schlaege bleiben");
    }
    same(load({segs: [{t: 27.8799, bpm: 140, n: 4}, {t: 0.0239, bpm: 140, n: 1}, {t: 27.4525, bpm: 150, n: 1}, {t: 27.0423, bpm: 150, n: 1}]},
      "() => djOrderSegs(segs).map(s => Math.round(s.t * 100) / 100)"), [0.02, 0.02, 27.04]);
    same(load({}, "() => [djOrderSegs([]), djOrderSegs([{t: 50, bpm: 120, n: 1}])]"), [[], [{t: 50, bpm: 120, n: 1}]]);
  },
  "Auto Cue: Vorschlag und offener Editor folgen dem Umbenennen"() {
    const entry = {};
    const got = load({entry, DJ: {path: "/alt", zoomEntry: entry}, players: new Map([["/alt", entry]]), activeKey: "/alt",
      PLAYLIST_ITEMS: {}, PLAYLIST_SETS: {}, USER_TAGS: new Map(), ROW_BY_PATH: new Map(), queueState: {tracks: [], history: []},
      AUTOCUE_PROPOSALS: new Map([["/alt", {path: "/alt", hot: 3, memory: 5}]])}, `() => {
      moveClientPath("/alt", "/neu");
      return [[...AUTOCUE_PROPOSALS], DJ.path, activeKey, [...players.keys()]];
    }`);
    same(got, [[["/neu", {path: "/neu", hot: 3, memory: 5}]], "/neu", "/neu", ["/neu"]]);
  },
  "Warteschlange: Ziehen ueber einen Trackwechsel verschiebt den gezogenen Track"() {
    const drag = (names, from, to, before, types) => {
      const handlers = {}, rows = {};
      const list = {addEventListener: (n, f) => { handlers[n] = f; }};
      const item = i => { const el = {dataset: {qsec: "m", qidx: String(i)}, classList: {add() {}, remove() {}},
        closest: s => (s === "[data-qidx]" ? el : null)}; return el; };
      const tracks = names.map(n => (rows[n] = rows[n] || {p: n}));
      const data = {};
      const dataTransfer = {setData: (k, v) => { data[k] = v; }, get types() { return types || Object.keys(data); }};
      load({list, queueState: {tracks, ctx: null}, renderPlayerBar() {}, renderQueuePopup() {}},
        "() => { [reorderQueue, queueSection, queueDragIndex, DND_QUEUE]; wireQueueListOnce(list, null); }");
      handlers.dragstart({target: item(from), dataTransfer});
      before(tracks);
      handlers.drop({target: item(to), preventDefault() {}, dataTransfer});
      return tracks.map(r => r.p).join("");
    };
    const next = q => q.shift();
    assert.equal(drag([..."ABCDE"], 1, 3, () => {}), "ACDBE");
    assert.equal(drag([..."ABCDE"], 1, 3, next), "CDEB", "B, nicht C");
    assert.equal(drag([..."ABCDE"], 0, 2, next), "BCDE", "laeuft inzwischen: nichts verschieben");
    assert.equal(drag([..."ABCBD"], 3, 0, next), "BBCD", "mehrfach eingereiht: der gezogene Eintrag");
    assert.equal(drag([..."ABCDE"], 1, 3, () => {}, ["application/x-tracktab-tracks"]), "ABCDE", "fremder Zug");
  },
  "Phrasen: bei einer Rampe bleiben sie an ihrer Zeit, auch ueber viele Schritte"() {
    const bar = 4 * 60 / 100;
    // load() fuehrt den Code nach jedem fehlenden Namen erneut aus: alle vorher nennen.
    const need = PHRASE_CARRY_NAMES;
    const editor = () => ({segs: [{t: 0, bpm: 100, n: 1}], dur: 120, bt: [], bn: [], selPhrase: -1, undo: [], redo: [], dirty: new Set(),
      edited: {}, origin: {}, locks: {grid: false, phrases: false},
      phrases: [[0, 8], [8, 16], [16, 32], [32, 50]].map(([a, b], i) => ({start: a * bar, end: b === 50 ? 120 : b * bar, kind: i ? "up" : "intro", num: 1}))});
    const none = () => {};
    const run = (ed, code, more = {}) => load({ed, bar, apiMode: true, PHRASES_AVAILABLE: false, requestWavePaint: none, djRenderAll: none, djQueueSave: none,
      djDropAutoCue: none, djHint: none, t: k => k, ...more}, `() => { [${need}]; djRebuildBeats(ed); ed.tempoSig = djTempoSig(ed); ${code} }`);
    const starts = ed => ed.phrases.map(p => p.start);
    const near = (got, want, tol) => got.length === want.length && got.every((x, i) => Math.abs(x - want[i]) <= tol);
    const want = [0, 8, 16, 32].map(b => b * bar);

    // Rampe von Takt 16 bis 45 s auf 128, danach das Tempo daneben und die Schlagzahl mehrmals geaendert.
    const ed = editor();
    run(ed, `
      ed.segs = [ed.segs[0], {t: 16 * bar, bpm: 100, n: 1, ramp: {beats: 12, anchors: [], octave: true}}, {t: 45, bpm: 128, n: 1}];
      djTouched(ed, "grid");
      for (let k = 0; k < 12; k++) {
        ed.segs[2] = {...ed.segs[2], bpm: 127 + k % 3, t: 45 + (k % 2) * 0.2};
        ed.segs[1] = {...ed.segs[1], ramp: {...ed.segs[1].ramp, beats: 11 + k % 3}};
        djRenumberFrom(ed, 0);
        djTouched(ed, "grid");
      }`);
    assert.ok(near(starts(ed), want, 4 * 60 / 127 / 2 + 0.01), "hoechstens ein halber Takt daneben: " + starts(ed));
    ed.phrases.slice(1).forEach(p => {
      const i = ed.bt.findIndex(x => Math.abs(x - p.start) < 1e-6);
      assert.equal(ed.bn[i], 1, "wieder auf einem Taktanfang");
    });
    same([ed.locks, ed.phrases.at(-1).end, "bar" in ed.phrases[1]], [{grid: true, phrases: false}, 120, false]);

    // Anderes Tempo ist keine Dehnung: 100 -> 200 halbierte frueher alle Zeiten. Kleine Korrektur wandert mit.
    const twice = editor();
    run(twice, `ed.segs[0].bpm = 200; djTouched(ed, "grid");`);
    assert.ok(near(starts(twice), want, 0.01), String(starts(twice)));
    const slight = editor();
    run(slight, `ed.segs[0].bpm = 101; djTouched(ed, "grid");`);
    assert.ok(near(starts(slight), want.map(x => x * 100 / 101), 0.01), String(starts(slight)));

    // Von Hand bearbeitet sperrt weiterhin, Mitwandern hebt die Sperre nicht auf.
    const hand = editor();
    run(hand, `djTouched(ed, "phrases"); ed.segs[0].bpm = 101; djTouched(ed, "grid");`);
    same(hand.locks, {grid: true, phrases: true});
  },
  async "Phrasen: nach einer Rampe neu gemessen, aber nie ueber eine Bearbeitung"() {
    const settle = async () => { for (let i = 0; i < 12; i++) await new Promise(setImmediate); };
    const editor = (opts = {}) => {
      const none = () => {}, log = [], hints = [], timers = new Map();
      let id = 0;
      const ed = {path: "/a", segs: [{t: 0, bpm: 100, n: 1}], dur: 120, bt: [], bn: [], cues: [], selPhrase: -1, undo: [], redo: [],
        dirty: new Set(), edited: {}, origin: {}, src: {}, locks: {grid: false, phrases: !!opts.locked}, rb: null, r: {},
        phrases: [{start: 0, end: 19.2, kind: "intro", num: 1}, {start: 19.2, end: 120, kind: "up", num: 1}]};
      const measured = [{start: 0, end: 38.4, kind: "intro", num: 1}, {start: 38.4, end: 120, kind: "chorus", num: 1}];
      const fakes = {ed, opts, DJ: ed, apiMode: true, PHRASES_AVAILABLE: true, requestWavePaint: none, djRenderAll: none, djDropAutoCue: none,
        djRenderPhraseBanner: none, djRenderChrome: none, djRenderSide: none, djStoreTempo: none, note: none, t: k => k, djHint: k => { hints.push(k); },
        setTimeout: f => { timers.set(++id, f); return id; }, clearTimeout: k => { timers.delete(k); },
        fetch: async (url, req) => {
          if (url === "/api/dj-track") { const b = JSON.parse(req.body); log.push(["save", Object.keys(b).filter(k => k !== "path").join()]); return {ok: true, json: async () => ({ok: true})}; }
          if (url === "/api/phrases") { log.push(["measure", JSON.parse(req.body).what]); if (opts.during) { const f = opts.during; opts.during = null; f(); }
            return {ok: true, json: async () => ({ok: true, status: opts.status || "done"})}; }
          return {ok: true, json: async () => ({phrases: {items: measured, edited: true, origin: "tracktab", source: "tracktab"}})};
        }};
      const need = `[${PHRASE_CARRY_NAMES}, djSave, djPayload, djUndo, djRestore, djState, djPush, djPhrasesMeasure, djPhrasesQueue, djAdoptPhrases, djTakePhrases,
        djPhraseAt, djRampTempos, djMovePath, djQueueSave, djPhrasesRedo, djPhrasesKeep, djPhrasesGiveUp, djSetAnalysisLock];`;
      const exec = code => load(fakes, `() => { ${need} ${code} }`);
      exec("djRebuildBeats(ed); Object.assign(ed, djTempoNow(ed));");
      const fire = async () => { const list = [...timers.values()]; timers.clear(); list.forEach(f => f()); await settle(); };
      const ramp = () => exec(`djPush(ed); ed.segs = [ed.segs[0], {t: 38.4, bpm: 100, n: 1, ramp: {beats: 16, anchors: [], octave: true}}, {t: 46.8, bpm: 128, n: 1}]; djTouched(ed, "grid");`);
      return {ed, log, hints, timers, exec, fire, ramp, starts: () => JSON.parse(JSON.stringify(ed.phrases.map(p => p.start)))};
    };

    let e = editor();
    e.ramp();
    await e.fire();
    same(e.log, [["save", "grid,phrases,phrases_carried"], ["measure", "phrases"]]);
    same([e.starts(), e.hints, e.ed.locks.phrases], [[0, 38.4], ["dj.phrases_followed"], false]);
    // Rueckgaengig bringt Grid UND alte Phrasen zurueck und misst nicht noch einmal.
    e.exec("djUndo(ed);");
    await e.fire();
    same([e.ed.segs.length, e.starts(), e.log.filter(x => x[0] === "measure").length, e.ed.locks.phrases], [1, [0, 19.2], 1, false]);

    // Nur ein Tempo: keine Messung.
    e = editor();
    e.exec(`ed.segs[0].bpm = 100.5; djTouched(ed, "grid");`);
    await e.fire();
    same(e.log.map(x => x[0]), ["save"]);

    // Ein ganz anderes durchgehendes Tempo schon, halb oder doppelt gezaehlt nicht.
    for (const [bpm, runs] of [[107, 1], [200, 0], [50, 0]]) {
      e = editor();
      e.exec(`ed.segs[0].bpm = ${bpm}; djTouched(ed, "grid");`);
      await e.fire();
      assert.equal(e.log.filter(x => x[0] === "measure").length, runs, "Tempo " + bpm);
    }

    // Gesperrt: nie von selbst, nur anbieten. Zurueck zum alten Tempo nimmt das Angebot weg.
    e = editor({locked: true});
    e.ramp();
    e.exec(`djPush(ed); ed.segs[2].bpm = 129; djTouched(ed, "grid");`);
    await e.fire();
    same([e.log, e.hints, !!e.ed.phraseStale], [[["save", "grid,phrases"]], [], true]);
    e.exec("djUndo(ed);");
    assert.ok(e.ed.phraseStale, "die Rampe steht noch");
    e.exec("djUndo(ed);");
    same([e.ed.phraseStale, e.ed.locks.phrases], [null, true]);
    // "So lassen" gilt auch fuer die naechsten Schritte, eine Bearbeitung von Hand nimmt das Angebot weg.
    e.ramp();
    e.exec(`djPhrasesKeep(ed); ed.segs[2].bpm = 127; djTouched(ed, "grid");`);
    assert.equal(e.ed.phraseStale, null);
    e = editor({locked: true});
    e.ramp();
    e.exec(`djTouched(ed, "phrases");`);
    assert.equal(e.ed.phraseStale, null);

    // Auf Klick neu gemessen: ersetzt, danach frei. Rueckgaengig holt sie samt Sperre zurueck.
    e = editor({locked: true});
    e.ramp();
    await e.fire();
    const kept = e.starts();
    e.exec("djPhrasesRedo(ed); djPhrasesRedo(ed);");
    await settle();
    same([e.log.slice(1), e.starts(), e.ed.locks.phrases, e.ed.phraseStale],
      [[["save", "locks"], ["measure", "phrases"]], [0, 38.4], false, null]);
    e.exec("djUndo(ed);");
    await e.fire();
    same([e.starts(), e.ed.locks.phrases, e.ed.segs.length, e.log.at(-1)], [kept, true, 3, ["save", "phrases"]]);

    // Rueckgaengig, solange die Messung laeuft: ihr Ergebnis verfaellt.
    const during = {locked: true, during: () => e.exec("djUndo(ed);")};
    e = editor(during);
    e.ramp();
    await e.fire();
    e.exec("djPhrasesRedo(ed);");
    await settle();
    await e.fire();
    same([e.starts(), e.ed.locks.phrases, e.log.at(-1)], [kept, true, ["save", "phrases"]]);

    // Nichts zu messen: alles bleibt, die Sperre gilt wieder, kein leerer Rueckgaengig-Schritt.
    e = editor({locked: true, status: "none"});
    e.ramp();
    await e.fire();
    e.exec("djPhrasesRedo(ed);");
    await settle();
    same([e.starts(), e.ed.locks.phrases, e.ed.undo.length, e.hints.at(-1)], [kept, true, 1, "dj.phrases_redo_none"]);

    // Waehrend der Messung von Hand bearbeitet: die Bearbeitung bleibt und wird gespeichert.
    e = editor({during: () => e.exec(`ed.phrases[1].kind = "down"; djTouched(ed, "phrases");`)});
    e.ramp();
    await e.fire();
    await e.fire();
    same([e.ed.phrases[1].kind, e.ed.locks.phrases, e.log.at(-1)], ["down", true, ["save", "phrases"]]);

    // Waehrend der Messung weiter am Grid gearbeitet: noch einmal messen.
    e = editor({during: () => e.exec(`ed.segs[2].bpm = 126; djTouched(ed, "grid");`)});
    e.ramp();
    await e.fire();
    await e.fire();
    await e.fire();
    same([e.log.filter(x => x[0] === "measure").length, e.starts()], [2, [0, 38.4]]);
  },
  "Beatgrid: gemessene Rampe endet, wo das neue Tempo beginnt"() {
    const beats = [];
    let t = 200;
    const add = (n, bpm) => { for (let k = 0; k < n; k++) { beats.push([Math.round(t), beats.length % 4 + 1]); t += 60000 / bpm(k); } };
    add(96, () => 128);
    add(16, k => 128 - 18 * (k + 0.5) / 16);
    const end = t / 1000;
    add(96, () => 110);
    const segs = load({beats}, "() => djSegmentsFromBeats(beats)");
    assert.equal(segs.length, 3);
    assert.ok(segs[1].ramp, "dazwischen eine Rampe");
    assert.equal(segs[2].bpm, 110, "nicht vom Rampenende verzogen");
    assert.ok(Math.abs(segs[2].t - end) < 60 / 110 * 1.5, "Rampenende " + segs[2].t + " statt " + end);
    const steady = Array.from({length: 200}, (_, k) => [Math.round(k * 60000 / 126), k % 4 + 1]);
    assert.equal(load({beats: steady}, "() => djSegmentsFromBeats(beats)").length, 1);
  },

  "Suchen und Ersetzen"() {
    const go = (value, terms, repl) => load({value, terms, repl},
      "() => replaceInValue(value, parseReplaceTerms(terms), repl).value");
    assert.equal(go("Artist feat. Other", "feat.", "ft."), "Artist ft. Other");
    assert.equal(go("Defeat", "feat", "ft"), "Defeat", "nur ganze Woerter");
    assert.equal(go("Defeat", "*feat*", "X"), "DeX");
    assert.equal(go("Song (Free Download)", "\"(Free Download)\"", "").trim(), "Song");
    assert.equal(go("a, b", "\"a, b\"", "c"), "c", "Komma in Anfuehrungszeichen");
    assert.equal(go("", "x", "y"), "");
    assert.equal(go("Daft _ Punk", "_", " "), "Daft Punk", "Leerzeichen nicht verdoppeln");
    assert.equal(go("Song ft X", "ft", "feat. "), "Song feat. X");
  },

  "Standardregeln"() {
    const python = require("path").join(__dirname, "..", ".venv", "bin", "python");
    const rules = JSON.parse(require("child_process").execFileSync(python, ["-c",
      "import json; from app import config; print(json.dumps(config.standard_replace_rules()))"],
      {cwd: require("path").join(__dirname, "..")}));
    const go = (value, field = "title") => load({value, field, rules},
      "() => { REPLACE_RULES = rules; RULE_COMPILED = null; return applyRulesToValue(value, field).value; }");
    // Klammern nur, wenn sie ganz aus Suchbegriffen bestehen.
    assert.equal(go("Song (Official Video)"), "Song");
    assert.equal(go("Song (Official Music Video) [HD]"), "Song");
    assert.equal(go("[Promo Only] Song"), "Song");
    assert.equal(go("Song (Free Download) (Club Mix)"), "Song (Club Mix)");
    assert.equal(go("Song - (Out Now)"), "Song");
    for (const keep of ["Song (Video Mix)", "Song (Free)", "Song (Music)", "Video", "(Promo)", "Official Girl",
                        "Buggles - Video Killed the Radio Star", "India.Arie - Video", "Song (Live)", "Song - Dub"])
      assert.equal(go(keep), keep);
    assert.equal(go("Song - Official Video"), "Song");
    assert.equal(go("Song | Lyric Video [HD]"), "Song");
    // Unterstriche.
    assert.equal(go("Daft_Punk__Get_Lucky"), "Daft Punk - Get Lucky");
    assert.equal(go("__Song_"), "Song");
    assert.equal(go("A _____ B"), "A - B");
    assert.equal(go("a_b (HD)", "comment"), "a_b (HD)", "Kommentar bleibt");
    assert.equal(go("Kauf [Beatport]", "comment"), "Kauf");
  },

  "Titel einer Ersetzungsregel"() {
    const go = rule => load({STRINGS: {"rule.std_promo": 1}, t: (k, v) => k === "rule.std_promo" ? "Promo-Wörter" : v && v.rule || k,
      rule: {fields: ["artist"], replace: "feat.", ...rule}},
      "() => { REPLACE_RULES = [normalizeRule(rule)]; return [ruleTitle(rule), ruleLabel(REPLACE_RULES[0]), issueLabel('rule:' + rule.id)]; }");
    const own = go({id: "r1", terms: "ft", name: "Featuring"});
    assert.equal(own[1], "Featuring");
    assert.ok(own[2].includes("Featuring") && !own[2].includes("ft →"), own[2]);
    const none = go({id: "r1", terms: "ft"});
    assert.equal(none[0], "");
    assert.ok(none[1].startsWith("ft → feat."), "ohne Titel die Suchbegriffe");
    assert.ok(none[2].includes("ft → feat."));
    assert.equal(go({id: "std_promo", terms: "promo"})[0], "Promo-Wörter", "mitgelieferter Name");
    assert.equal(go({id: "std_promo", terms: "promo", name: "Werbung"})[0], "Werbung");
  },

  "BPM gegen Beatgrid: wer allein steht, wird nie von selbst geaendert"() {
    const go = (gridBpm, bp, cm, extra) => load({META: {}, t: (k, v) => v ? JSON.stringify(v) : k, r: {p: "/a.mp3", t: "Titel", gridBpm, bp, cm, ...extra}},
      `() => {
        const i = bpmIssueOf(r), c = bpmCheck(r);
        return i ? [i.code, c.fileOff ? c.want : null, c.commentOff ? commentWithTempo(r.cm, c.want) : null] : null;
      }`);
    // Alles gleich, auch gerundet oder ohne Tempo im Kommentar.
    for (const [g, b, c] of [[128, 128, "8A - 128 - E7"], [127.98, 128, "8A - 128"], [127.5, 127, "8A - 128"], [128, 128, "eigener Text"], [128, 128, ""]])
      assert.equal(go(g, b, c), null, `${g}/${b}/${c}`);
    // Zwei gegen eins: Feld falsch bzw. Kommentar falsch.
    same(go(128.01, 98, "4A - 128 - E8"), ["bpm_grid", 128, null]);
    same(go(128, 64, "4A - 128"), ["bpm_grid", 128, null], "halb, vom Kommentar bestaetigt");
    same(go(128, 0, "4A - 128"), ["bpm_grid", 128, null], "leeres Feld");
    same(go(128, 128, "4A - 98 - E8 - Purchased at Beatport"), ["bpm_grid", null, "4A - 128 - E8 - Purchased at Beatport"]);
    same(go(128, 128, "Mein Text - 4A - 98"), ["bpm_grid", null, "Mein Text - 4A - 128"]);
    // Grid allein: nur zur Pruefung.
    same(go(140, 70, "4A - 70"), ["bpm_grid_check", 140, "4A - 140"]);
    same(go(140, 70, ""), ["bpm_grid_check", 140, null]);
    same(go(128, 98, "4A - 100"), ["bpm_grid_check", 128, "4A - 128"]);
    same(go(128, 0, ""), ["bpm_grid_check", 128, null]);
    // Zahlen im eigenen Text und mehrere Tempi sind kein Tempo im Kommentar.
    for (const cm of ["Live - 99 - Berlin", "Top - 100", "99 - Problems", "8A - Top - 100"])
      assert.equal(go(128, 128, cm), null, cm);
    same(go(100, 128, "Top - 100"), ["bpm_grid_check", 100, null], "eigener Text ist kein zweiter Zeuge");
    // Nur eine Zahl: vermutlich ein Tempo, aber nur von Hand.
    same(go(128, 128, "100"), ["bpm_grid_check", null, "128"]);
    assert.equal(go(110, 110, "12A - 128 - 110"), null);
    // Kein festes Grid, Tempowechsel, Fremdzeile.
    assert.equal(go(null, 98, "4A - 128"), null);
    assert.equal(go(128, 98, "4A - 128", {t: "Song (128 - 98 BPM)"}), null);
    assert.equal(go(128, 98, "4A - 128", {ext: true}), null);
    // Mixtapes haben kein einzelnes Tempo.
    for (const cm of ["---MIXTAPE", "--- Mixtape", "--Mixtape"]) assert.equal(go(123, 0, cm), null, cm);
    assert.equal(go(123, 0, "", {ge: "Mixtape"}), null);
  },

  "BPM gegen Beatgrid: Quick Fix und Vorschau"() {
    const go = (r, codes, skip) => load({META: {}, DATA: [], albumCoverIssueOf: () => null, USER_TAGS: new Map(), t: k => k,
      r: {p: "/a.mp3", t: "Titel", ti: [], ...r}, codes: codes && new Set(codes), skip: new Set(skip || [])},
      `() => {
        rowIssuesAll = x => [bpmIssueOf(x)].filter(Boolean); REPLACE_RULES = [];
        const p = quickFixPlan(r, false, {codes, skip});
        return {body: p.body, codes: p.clientCodes, sync: p.sync};
      }`);
    const wrong = {gridBpm: 128, bp: 98, cm: "4A - 128 - E8"}, alone = {gridBpm: 140, bp: 70, cm: "4A - 70"};
    same(go(wrong), {body: {bpm: 128}, codes: ["bpm_grid"], sync: true});
    same(go({...wrong, bp: 128, cm: "4A - 98 - E8"}), {body: {comment: "4A - 128 - E8"}, codes: ["bpm_grid"], sync: true});
    same(go(wrong, null, ["bpm"]), {body: {}, codes: [], sync: false}, "abgewaehlt");
    same(go(alone), {body: {}, codes: [], sync: false}, "der normale Quick Fix laesst es stehen");
    same(go(alone, ["bpm_grid_check"]), {body: {bpm: 140, comment: "4A - 140"}, codes: ["bpm_grid_check"], sync: true});
    same(go(alone, ["bpm_grid_check"], ["comment"]).body, {bpm: 140});
  },

  async "Kommentar-Muster: der Plan laesst die Konfidenz der Zeile stehen"() {
    const DATA = [{p: "/a.mp3", cf: 0.9}, {p: "/b.mp3", cf: 1}], plan = {old: "", new: "8A"};
    await load({DATA, state: {}, fetch: async () => ({json: async () => ({ok: true, on: true, plans: {"/a.mp3": plan}})})},
      "() => { [COMMENT_ON, COMMENT_FILTERS]; return loadCommentPlans; }")();
    same(DATA, [{p: "/a.mp3", cf: 0.9, cmPlan: plan}, {p: "/b.mp3", cf: 1, cmPlan: null}]);
  },

  "Kommentar-Muster: eigene Gruppe, zaehlt nicht mit, Ignorieren und veralteter Plan"() {
    const go = (r, ignored, filter) => load({META: {}, DATA: [], albumCoverIssueOf: () => null, USER_TAGS: new Map(), t: k => k,
      r: {p: "/a.mp3", t: "Titel", ti: [], bp: 128, cm: "8A - 128", cmPlan: {old: "8A - 128", new: "8A - 128 - E7"}, ...r}, ignored, filter},
      `() => {
        rowIssuesAll = x => [bpmIssueOf(x)].filter(Boolean); REPLACE_RULES = [];
        state.tagIssueFilter = filter || null;
        if (ignored) IGN_ISSUES.set(r.p, new Set(ignored));
        const plan = codes => quickFixPlan(r, false, {codes}).body;
        return {open: !!commentIssueOpen(r), counted: rowIssues(r).length, listed: hasAnyTagIssues(r),
                normal: plan(null), asked: plan(new Set([COMMENT_CODE]))};
      }`);
    const fixed = {comment: "8A - 128 - E7"};
    same(go({}), {open: true, counted: 0, listed: false, normal: {}, asked: fixed});
    same(go({}, null, "comment_pattern"), {open: true, counted: 0, listed: true, normal: {}, asked: fixed});
    same(go({}, ["comment_pattern"], "comment_pattern"), {open: false, counted: 0, listed: false, normal: {}, asked: {}});
    // Ausgenommene lassen sich wiederfinden, auch wenn ihr Kommentar gerade passt.
    assert.equal(go({cmPlan: null}, ["comment_pattern"], "__ignored_comment__").listed, true);
    // Kommentar inzwischen anders, ausgeblendeter Track.
    assert.equal(go({cm: "von Hand"}).open, false);
    assert.equal(go({ig: 1}).open, false);
    // Offener BPM-Widerspruch geht vor, ein ignorierter nicht.
    const bpm = {gridBpm: 128, bp: 98};
    same(go(bpm), {open: false, counted: 1, listed: true, normal: {bpm: 128}, asked: {}});
    assert.equal(go(bpm, ["bpm_grid"]).open, true);
  },

  "Kommentar-Muster: Vorschlag im Tags-Dialog"() {
    const go = (r, value, ignored) => load({META: {}, DATA: [], albumCoverIssueOf: () => null, USER_TAGS: new Map(), t: k => k,
      r: {p: "/a.mp3", t: "Titel", ti: [], cm: "", cmPlan: {old: "", new: "8A - 128"}, ...r}, value, ignored},
      `() => {
        if (ignored) IGN_ISSUES.set(r.p, new Set(ignored));
        return tagsCommentPlan(r, value);
      }`);
    assert.equal(go({}, ""), "8A - 128");
    assert.equal(go({}, "von Hand"), "", "Getipptes nie ueberschreiben");
    assert.equal(go({}, "", ["comment_pattern"]), "", "vom Muster ausgenommen");
    assert.equal(go({cmPlan: null}, ""), "");
    assert.equal(go({_id: 1}, ""), "", "Einzelpruefung");
    const two = "Zeile 1\r\nZeile 2";
    assert.equal(go({cm: two, cmPlan: {old: two, new: "8A - " + two}}, "Zeile 1\nZeile 2"), "8A - " + two);
  },

  "Konverter: angebotene Ziele rechnen nie hoch"() {
    const go = (fam, kb, p) => load({r: {fam, kb, p}},
      "() => CONVERT_TARGETS.filter(x => convertDecision(r, x.id) === 'allow').map(x => x.id)");
    same(go("lossless", 0, "/a.flac"), ["mp3_320", "aac_256", "aiff", "wav", "alac"]);
    same(go("lossless", 0, "/a.m4a"), ["mp3_320", "aac_256", "aiff", "wav", "flac"]);
    same(go("lossy_mp3", 320, "/a.mp3"), ["aac_256"]);
    same(go("lossy_mp3", 192, "/a.mp3"), []);
    same(go("lossy_aac", 256, "/a.m4a"), []);
  },

  "Suchsyntax"() {
    const row = (p, extra) => ({i: 0, p, a: "Daft Punk", t: "Around the World", al: "Homework", aa: "", cp: "",
      ge: "House", yr: 1997, bp: 121, ky: "8A", kr: "8A", cm: "", v: "OK", fam: "lossy_mp3", cd: "mp3", kb: 320,
      mk: 320, co: 20, ti: [], gs: [], mm: {}, eg: 7, du: 420, sr: 44100, ...extra});
    const hit = (q, extra) => load({META: {}, state: {}, navigator: {language: "de"}, r: row("/m/a.mp3", extra), q},
      // _cacheQ: ein Anlauf, der an einer noch fehlenden Funktion abbrach, hat ihn schon gesetzt.
      "() => { _cacheQ = null; return !!matchesParsedQuery(r, parseSearchQuery(q.toLowerCase())); }");
    assert.ok(hit("daft"));
    assert.ok(hit("around world"));
    assert.ok(!hit("beatles"));
    assert.ok(hit("/genre house"));
    assert.ok(!hit("/genre techno"));
    assert.ok(hit("/bpm 120-125"));
    assert.ok(!hit("/bpm >125"));
    assert.ok(hit("/no /genre techno"));
    assert.ok(!hit("/no /genre house"));
    // Label, Remixer, Bewertung und Plays; 0 ist bei Sternen und Plays ein Wert.
    const own = {lb: "Toolroom", rx: "Kink", pu: "Beatport", rt: 4, pr: 0, pt: 3, lh: new Date(2025, 5, 30, 12).getTime() / 1000};
    for (const q of ["/label toolroom", "/remixer kink", "/bewertung >=4", "/sterne 4", "/rating 3-5", "/plays 0",
      "/playstracktab >2", "/herkunft beatport", "/origin =beatport", "/no /herkunft itunes", "/gespielt 2025", "/gespielt >2024", "/played 30.06.2025"]) assert.ok(hit(q, own), q);
    for (const q of ["/label =tool", "/herkunft =beat", "/herkunft =\"\"", "/bewertung 5", "/bewertung 0", "/plays >0", "/playstracktab 0", "/gespielt <2025"])
      assert.ok(!hit(q, own), q);
    assert.ok(hit("/herkunft =\"\"", {pu: ""}) && hit("/bewertung 0", {rt: 0}) && hit("/no /label toolroom", {lb: ""}) && !hit("/gespielt 2025", {lh: 0}));
  },

  "Smart-Regeln: Bewertung, Plays, Label"() {
    const hit = (field, op, value, r) => load({META: {}, state: {}, navigator: {language: "de"}, r, rule: {field, op, value}},
      "() => evalSmartRule(r, rule)");
    const stars = n => ({rt: n});
    assert.ok(hit("rt", "at_least", "4", stars(4)) && !hit("rt", "at_least", "4", stars(3)));
    assert.ok(hit("rt", "is", "0", stars(0)) && !hit("rt", "is", "0", stars(2)) && !hit("rt", "is_not", "0", stars(0)));
    assert.ok(hit("rt", "is_not", "3", stars(0)) && !hit("rt", "at_most", "2", stars(0)), "hoechstens 2 meint bewertete Tracks");
    assert.ok(hit("pr", "is", "0", {pr: 0}) && hit("pr", "more", "4", {pr: 5}) && hit("pt", "exactly", "1", {pt: 1}));
    assert.ok(hit("lb", "is", "toolroom", {lb: "Toolroom"}) && hit("rx", "contains", "kink", {rx: "KiNK"}) && hit("pu", "is", "itunes", {pu: "iTunes"}));
    const now = Date.now() / 1000;
    assert.ok(hit("lh", "in_last_days", "30", {lh: now - 86400}) && !hit("lh", "before_days", "30", {lh: 0}), "nie gespielt ist kein Datum");
    // Energie bleibt: 0 heisst nicht analysiert.
    assert.ok(!hit("eg", "is", "0", {eg: 0}) && hit("eg", "is_not", "5", {eg: 0}));
  },

  async "Nachgetragene Herkunft und Label sind ohne Neuladen zu finden"() {
    const rows = [{p: "/a", a: "", t: "", pu: ""}, {p: "/b", a: "", t: "", lb: "Von Hand"}];
    const urls = [];
    const run = load({rows, META: {}, state: {}, navigator: {language: "de"}, recomputeAllSmart() {}, renderTree() {}, updateCards() {}, render() {},
      fetch: async url => { urls.push(url); return {json: async () => ({ok: true, sources: {"/a": "Amazon"}, labels: {"/a": ["Toolroom", "KiNK"], "/b": ["Alt", ""]}})}; }},
      // Einmal sofort suchen: nachgeladen wird nur, was vor dem ersten await fehlt.
      `() => { DATA = rows; [adoptFilledTags, applyTrackStats, ratingMark, invalidateFieldValueCache, RATING_REV, RATING_SAVED, SOURCE_SAVED, TAGS_FILLED];
        const find = () => { _cacheQ = null; return rows.filter(r => matchesParsedQuery(r, parseSearchQuery("/herkunft amazon"))).map(r => r.p); };
        const before = find(); return async () => { await adoptFilledTags(1); return [before, find(), TAGS_FILLED]; }; }`);
    same(await run(), [[], ["/a"], 1]);
    same([urls, rows[0].lb, rows[0].rx, rows[1].lb], [["/api/track-stats?labels=1"], "Toolroom", "KiNK", "Von Hand"]);
  },

  async "Bewertung: Werte uebernehmen, Sterne und Rueckfragen"() {
    const rows = [{p: "/a", rt: 5, pr: 9, pt: 9, lh: 9}, {p: "/b"}];
    load({rows, META: {}}, "() => { DATA = rows; applyTrackStats({ratings: {'/b': 3}, rb_plays: {'/b': [7, 1000]}, plays: {'/b': 2}, plays_last: {'/b': 3000}, sources: {'/b': 'Beatport'}}); }");
    same(rows, [{p: "/a", rt: 0, pr: 0, pt: 0, lh: 0, pl: 0, pu: ""}, {p: "/b", rt: 3, pr: 7, pt: 2, lh: 1000, pl: 3000, pu: "Beatport"}]);
    // Antwort von vor dem Speichern: die eben gesetzten Sterne bleiben, alles andere gilt.
    const live = [{p: "/a", rt: 0}, {p: "/b", rt: 0}];
    const save = load({live, META: {}, ROW_BY_PATH: new Map(live.map(r => [r.p, r])), invalidateFieldValueCache() {},
      recomputeAllSmart() {}, refreshRbDiffSoon() {}, fetch: async () => ({json: async () => ({ok: true, rating: 4})})},
      `() => { DATA = live; [saveRating, applyTrackStats, ratingMark, ratingGroups, RATING_REV, RATING_SAVED, SOURCE_SAVED, RATING_GROUPS];
        return async stats => { const before = ratingMark(); await saveRating(["/a"], 4); applyTrackStats(stats, before); return () => applyTrackStats(stats, ratingMark()); }; }`);
    const later = await save({ratings: {"/a": 1, "/b": 2}, plays: {"/a": 1}});
    same(live.map(r => [r.rt, r.pt]), [[4, 1], [2, 0]]);
    later();
    same(live.map(r => r.rt), [1, 2], "eine Abfrage nach dem Speichern gilt");
    const bought = [{p: "/a", pu: ""}], drops = [{p: "/drop", nativePath: true, pu: ""}, {p: "/kopie", pu: ""}];
    const saveBuy = load({bought, drops, META: {}, ROW_BY_PATH: new Map(bought.map(r => [r.p, r])), invalidateFieldValueCache() {},
      recomputeAllSmart() {}, fetch: async () => ({json: async () => ({ok: true, source: "iTunes"})})},
      `() => { DATA = bought; [saveSource, applyTrackStats, ratingMark, RATING_REV, RATING_SAVED, SOURCE_SAVED];
        return async () => { const before = ratingMark(); await saveSource(["/a", "/drop"], "iTunes"); applyTrackStats({}, before); }; }`);
    await saveBuy();
    same([bought[0].pu, ...drops.map(d => d.pu)], ["iTunes", "iTunes", ""]);
    // Herkunft haben auch Einzelpruefungen an ihrem Ort, abgelegte Kopien nicht; Sterne nur die Bibliothek.
    const sourceRow = load({bought, META: {}, ROW_BY_PATH: new Map([["/a", bought[0]]])}, "() => { [ratingRow]; return sourceRow; }");
    same([{p: "/a"}, ...drops].map(r => sourceRow(r)), [bought[0], drops[0], null]);
    const html = load({t: k => k, META: {}, ICONS: {}, esc: x => String(x)}, "() => ratingStarsHtml(3, 'data-ratedraft')");
    same([html.match(/class="star on"/g).length, html.match(/class="star"/g).length, html.match(/rating\.clear/g).length], [3, 2, 1]);
    const text = g => load({g, META: {}, t: (k, v) => `${k} ${(v && v.mine) || ""}|${(v && v.rb) || ""}`}, "() => ratingGroupText(g)");
    same([text({kind: "import", mine: 0, rb: 4}), text({kind: "removed", mine: 2, rb: 0}), text({kind: "conflict", mine: 0, rb: 1})],
      ["rating.g_import |★★★★", "rating.g_removed ★★|", "rating.g_conflict rating.none ||★"]);
  },

  "Gepackte Seitendaten"() {
    const packed = {k: ["p", "gs", "eg", "mm"], g: ["Rock---Punk", "Electronic---House"], m: ["party", "dark"],
      r: [["/a", [1, 69, 0, 7], 6.5, [0, 29, 1, 100]], ["/b", [], 0, []]]};
    same(load({packed}, "() => expandBaked(packed)"), [
      {i: 0, p: "/a", gs: [["Electronic---House", 69], ["Rock---Punk", 7]], eg: 6.5, mm: {party: 0.29, dark: 1}},
      {i: 1, p: "/b", gs: [], eg: 0, mm: {}}]);
  },

  "Shuffle: von Hand Gesetztes behaelt seinen Platz"() {
    const noop = () => {};
    // Zeilen 1-3 vom Interpreten des laufenden Tracks, 4-6 von anderen.
    const run = body => load({localStorage: {setItem: noop, getItem: () => null, removeItem: noop},
      renderPlayerBar: noop, renderQueuePopup: noop}, `() => {
        const row = (i, a) => ({i, a, t: "Titel " + "abcdefg"[i].repeat(9), p: "/" + i});
        const all = [row(0, "A"), row(1, "A"), row(2, "A"), row(3, "A"), row(4, "B"), row(5, "C"), row(6, "D")];
        queueState = {current: all[0], currentSrc: "ctx", tracks: [], history: [], shuffle: true};
        const ctx = queueState.ctx = {all, idx: new Map(all.map(r => [r.i, r.i])), done: new Set([0]),
          rest: all.slice(1), pin: new Set(), posRow: all[0]};
        const take = () => takeFromContext().i;
        ${body}
      }`);
    assert.equal(run("return take()"), 4, "gestreut: anderer Interpret zuerst");
    assert.equal(run("reorderQueue('c', 2, 0); return take()"), 3, "auf Platz 1 gezogen");
    same(run("reorderQueue('c', 2, 1); return [take(), take()]"), [1, 3], "Platz 2 bleibt Platz 2");
    assert.equal(run("queueState.current = all[4]; ctx.rest = [all[2], all[5]]; ctx.done = new Set([4]); "
      + "requeueCurrent(); queueState.current = {...all[4], i: 9}; return take()"), 4, "Zurueck, dann Naechster");
    assert.equal(run("reorderQueue('c', 2, 0); rebuildContextRest(); return ctx.pin.size"), 0, "neu gemischt");
  },

  async "Statusabfrage uebersteht Aussetzer"() {
    const run = answers => load({answers, setTimeout: f => f(), t: k => k,
      fetch: async () => {
        const a = answers.length > 1 ? answers.shift() : answers[0];
        if (!a) throw new TypeError("Load failed");
        return {json: async () => a};
      }}, `() => {
        // load() holt fehlende Namen nur synchron nach, deshalb hier vorab nennen.
        void [fetchStatus, STATUS_RETRY_MS];
        return fetchStatus("/x").then(d => d.done, e => e.message);
      }`);
    assert.equal(await run([null, null, {ok: true, done: 7}]), 7);
    assert.equal(await run([null]), "scan.lost_connection", "nie als fertig melden");
    assert.equal(await run([{ok: false, error: "gesperrt"}]), "gesperrt");
  },

  "Warteschlange: laufenden Track aus der Playlist entfernen"() {
    const rest = (playing, removed) => load({none: () => {}, playing, removed}, `() => {
      const rows = [0, 1, 2, 3, 4, 5].map(i => ({i, p: "/m/" + i}));
      var scheduleQueueContextSave = none, renderPlayerBar = none, renderQueuePopup = none;
      queueState = {shuffle: false, ctx: {key: "pl:7", all: rows, idx: new Map(rows.map(r => [r.i, r.i])),
        done: new Set([playing]), rest: rows.slice(playing + 1), pin: new Set(), posRow: rows[playing]}};
      ${declaration("queueContextPlaylistChanged")}
      queueContextPlaylistChanged({op: "remove", id: 7, paths: removed.map(i => "/m/" + i)});
      queueState.shuffle = true; rebuildContextRest();
      queueState.shuffle = false; rebuildContextRest();
      return queueState.ctx.rest.map(r => r.i);
    }`);
    same(rest(3, [3]), [4, 5]);
    same(rest(3, [2, 3]), [4, 5], "auch der Vorgaenger ist weg");
    same(rest(0, [0]), [1, 2, 3, 4, 5]);
    same(rest(3, [1]), [4, 5], "ein anderer Track aendert die Stelle nicht");
  },

  "Warteschlange: umbenannter Track bleibt nach dem Neuladen"() {
    const store = {};
    const got = load({store, setTimeout: fn => { store.pending = fn; return 1; }, clearTimeout: () => {},
      localStorage: {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }, removeItem: k => { delete store[k]; }},
      PLAYLIST_ITEMS: {}, PLAYLIST_SETS: {}, USER_TAGS: new Map(), ROW_BY_PATH: new Map()}, `() => {
      // Vorab nennen: das Speichern verschluckt Fehler, auch den fehlender Namen.
      [LS_QUEUE, LS_QUEUE_CTX, encodeQueuePaths, decodeQueuePaths, saveQueueState, saveQueueContext];
      const rows = ["a", "b", "c"].map((x, i) => ({i, p: "/m/" + x + ".mp3"}));
      queueState = {tracks: [], history: [], current: rows[0], currentSrc: "ctx", ctx: {key: "pl:1", label: "L", all: rows,
        idx: new Map(rows.map(r => [r.i, r.i])), done: new Set([0]), rest: [rows[1], rows[2]], pin: new Set(), posRow: rows[0]}};
      saveQueueContext(); saveQueueState();
      rows[1].p = "/m/b-neu.mp3";
      moveClientPath("/m/b.mp3", rows[1].p);
      flushQueueContextSave();
      const s = JSON.parse(localStorage.getItem(LS_QUEUE));
      return loadQueueContext(s.ctx, new Map(rows.map(r => [r.p, r]))).rest.map(r => r.p);
    }`);
    same(got, ["/m/b-neu.mp3", "/m/c.mp3"]);
  },

  "Auto Cue: Abstand in Schlaegen statt Takten"() {
    const label = o => load({o, t: (k, v) => v ? `${k}:${v.n}` : k}, "() => autocueOffsetLabel(o)");
    assert.equal(label(8), "autocue.offset_beats:32");
    assert.equal(label(0), "autocue.offset_beats:0");
    assert.equal(label("auto"), "autocue.offset_auto");
  },

  "Auto Cue: Loop je Slot"() {
    const go = (rows, i, field, on) => load({rows, i, field, on, t: k => k},
      "() => { autocueSetLoop(rows, i, field, on); return rows; }");
    same(go([{mode: "role"}], 0, "loop", true), [{mode: "role", loop: 16}]);
    same(go([{mode: "role", loop: 32, active: true}], 0, "loop", false), [{mode: "role"}]);
    same(go([{loop: 8, active: true}, {loop: 16}], 1, "active", true), [{loop: 8, active: true}, {loop: 16}],
      "eine andere Zeile behaelt ihren aktiven Loop");
    same(go([{loop: 8, active: true}, {loop: 16}], 0, "active", false), [{loop: 8}, {loop: 16}]);
    same(go([{mode: "role"}, {loop: 8}], 0, "active", true), [{mode: "role", loop: 16, active: true}, {loop: 8}],
      "schaltet den Loop mit ein");
    const html = (group, rows, i) => load({group, rows, i, t: (k, v) => k + (v ? v.n : ""), esc: s => s,
      schema: {autocue_choices: {loops: [8, 16]}}, autocueDraft: {[group]: rows}},
      "() => autocueLoopHTML(group, rows[i], i)");
    const rows = [{mode: "role"}, {mode: "role", loop: 8, active: true}, {mode: "rule", offset: "auto", loop: 8}];
    const locked = h => /data-aclf="active"[^>]* disabled/.test(h);
    assert.ok(locked(html("memory", rows, 0)) && html("memory", rows, 0).includes("loop_active_taken2"), "Tooltip nennt die Zeile");
    assert.ok(/data-aclf="active" checked>/.test(html("memory", rows, 1)), "die aktive Zeile bleibt bedienbar");
    assert.ok(locked(html("memory", rows, 2)) && html("memory", rows, 2).includes("loop_active_auto"));
    assert.ok(/data-aclf="active">/.test(html("memory", [{mode: "role"}], 0)), "auch ohne Loop sichtbar und frei");
    assert.ok(!html("hot", [{mode: "role", loop: 8}], 0).includes("data-aclf=\"active\""), "nie bei Hot Cues");
    const can = (group, slot) => load({group, slot}, "() => autocueLoopCanBeActive(group, slot)");
    assert.equal(can("memory", {mode: "role"}), true);
    assert.equal(can("hot", {mode: "role"}), false);
    assert.equal(can("memory", {mode: "rule", offset: "auto"}), false);
    assert.equal(can("memory", {mode: "role", offset: "auto"}), true, "Rest einer frueheren Regel zaehlt nicht");
  },

  "Auto Cue: Hinweise"() {
    const de = vm.runInNewContext(read("i18n/de.js") + ";I18N_DE");
    const tr = (k, v) => de[k].replace(/\{(\w+)\}/g, (_, n) => v[n]);
    const lines = notes => load({notes, t: tr}, "() => autocueNoteLines(notes)");
    const weak = {code: "weak", role: "drop2", confidence: 0.15, limit: 0.18};
    same(lines([{...weak, slot: 2, name: "B"}, {...weak, slot: 3, name: "C"}]),
      ["Hot B, Hot C weggelassen: Letzter Drop zu unsicher (15 %, nötig 18 %)."]);
    same(lines([{code: "loop_short", role: "memory_2", slot: null, name: "Drop", wanted: 64, beats: 32}]),
      ["Memory „Drop“: Loop auf 32 statt 64 Schläge gekürzt."]);
    for (const code of ["missing", "tail", "outside", "same_spot", "budget", "zone", "loop_none", "only_intro"]) {
      assert.ok(!/undefined|\{/.test(lines([{code, role: "drop1", slot: null, name: "X"}])[0]), code);
    }
  },

  "DJ-Historie: Eintraege als Saetze"() {
    const de = vm.runInNewContext(read("i18n/de.js") + ";I18N_DE");
    const tr = (k, v) => (de[k] || k).replace(/\{(\w+)\}/g, (_, n) => v[n]);
    const entry = e => load({e, t: tr}, "() => { const r = djHistoryEntry(e); return [r.title, r.lines, r.more]; }");
    const c = (slot, at, name = "", extra = {}) => ({slot, at, name, color: [1, 2, 3], ...extra});
    same(entry({event: "edit", saves: 3, changes: {cues: {hot: 1, memory: 1,
      removed: [c(1, 60, "Drop"), c(0, 5, "Weg"), c(0, 30, "Pad")],
      added: [c(1, 62, "Drop"), c(0, 30, "Pad", {loop: 38, active: true}), c(2, 90)]}}}),
      ["Bearbeitet (3 Änderungen)", ["Cues: 1 Hot Cues, 1 Memory Cues"],
        ["Hot A „Drop“: 01:00.000 → 01:02.000", "Hot B gesetzt: 01:30.000", "Memory „Weg“ entfernt: 00:05.000",
          "Memory „Pad“: Loop bis 00:38.000 (automatisch aktiv)"]]);
    same(entry({event: "edit", changes: {phrases: {reset: true}, grid: {before: {bpm: [128], ramps: 0, start: 0.1},
      after: {bpm: [100, 128], ramps: 1, start: 0.1}}}}),
      ["Bearbeitet", ["Beatgrid: 128.00 BPM → 100.00 → 128.00 BPM, Rampen: 1", "Phrasen: zurückgesetzt"], []]);
    same(entry({event: "measure", what: "both", status: "locked"}), ["Nicht gemessen, weil gesperrt: Beatgrid, Phrasen", [], []]);
    same(entry({event: "autocue", outcome: "saved", cues: 13, model: "m1",
      notes: [{code: "budget", role: "x", slot: null, name: "After Letzter Drop"}],
      checks: [{role: "drop2", confidence: 0.5, limit: 0.18, level: "ok"}, {role: "break1", level: "missing"}]}),
      ["Auto Cue: 13 Cues gesetzt", ["Memory „After Letzter Drop“ weggelassen: kein Memory-Platz mehr frei."],
        ["Letzter Drop: Sicherheit 50 %, nötig 18 %", "Break 1: nicht erkannt", "Modell: m1"]]);
    same(entry({event: "file", action: "rekordbox-dj-update", detail: "cues,grid"}),
      ["DJ-Ansicht: Rekordbox aktualisiert", ["Cues, Beatgrid"], []]);
    same(entry({event: "file", action: "neu-und-unbekannt", detail: ""}), ["neu-und-unbekannt", [], []]);
    for (const e of [{event: "autocue_apply", changes: {}}, {event: "autocue_discard"}, {event: "lock", locks: {grid: true}},
      ...load({}, "() => DJ_HISTORY_OUTCOMES").map(outcome => ({event: "autocue", outcome, cues: 1})),
      ...load({}, "() => DJ_HISTORY_MEASURED").map(status => ({event: "measure", what: "grid", status}))]) {
      assert.ok(!/undefined|\{|dj\./.test(entry(e).flat().join()), JSON.stringify(e));
    }
  },

  "DJ-Hinweise verschwinden von selbst"() {
    const args = load({note: (...a) => a}, `() => djHint("x")`);
    same(args, ["x", "soft", false, 6000]);
    // Gelbe Ergebnisse von Auto Cue ebenso; stehen bleiben nur Fehler und sticky.
    const dj = read("dj.js");
    for (const line of dj.split("\n").filter(l => /pt\.done\(.*"soft"/.test(l))) assert.ok(line.includes("DJ_RESULT_MS"), line);
  },

  async "DJ-Vorschau: nichts geht verloren, nichts uebernimmt sich selbst"() {
    const cue = sec => ({kind: "hot", slot: 1, name: "", position_s: sec, loop_s: null, color: [1, 2, 3]});
    // save: Antwort auf /api/dj-track, autocue: Antwort (oder Funktion) auf /api/autocue
    const editor = opts => {
      const sent = [], toasts = [], none = () => {};
      const ed = {path: "/a", segs: [], phrases: [], cues: [cue(1)], undo: [], redo: [], dirty: new Set(),
        edited: {}, origin: {}, locks: {}, preview: null, autocue: {cues: [cue(9)]}, audio: {close: none}, r: {}};
      const fakes = {ed, opts, sent, DJ_NEXT_ID: 0, setTimeout: () => 0, clearTimeout: none, clearInterval: none,
        AUTOCUE_PROPOSALS: new Map([["/a", {path: "/a", hot: 1, memory: 0}]]), DJ: ed, state: {layout: "dj"}, apiMode: true, PHRASES_AVAILABLE: false,
        players: new Map(), queueAudio: {}, t: k => k, note: none, render: none, requestWavePaint: none,
        djRenderAll: none, djRenderTools: none, djRenderSide: none, djRebuildBeats: none, djReleaseJump: none,
        djRestoreRowCells: none, djPreviewNoteClear: none, autocueSourceText: () => "", autocueStatusText: () => "",
        progressToast: () => ({done: s => { toasts.push(s); }, fail: m => { throw new Error(m); }}),
        fetch: async (url, req) => {
          const body = JSON.parse(req.body);
          if (url === "/api/autocue/discard") return {ok: true, json: async () => ({ok: true})};
          if (url === "/api/dj-track") sent.push(body.cues.map(c => c.position_s));
          let out = url === "/api/dj-track" ? opts.save.shift() : opts.autocue;
          if (typeof out === "function") out = await out();
          return {ok: out.ok, json: async () => out};
        }};
      // load() holt fehlende Namen nur synchron nach: alles nennen, was die async-Wege brauchen.
      const need = `[djPreview, djPreviewApply, djApplyAutoCue, djPreviewStand, djPreviewShow, djPreviewSet, djPreviewEnd,
        djPreviewLeave, djState, djSave, djPayload, djQueueSave, djClose, djAutoCue, autocueClearProposal, djCueFromServer,
        djTouched, djPush, djRenumberPhrases, djPhraseIsHigh, djPhraseCategory, djNewId, autocueNoteLines,
        djDropAutoCue, autocueDiscard, DJ_RESULT_MS, djHint, DJ_HINT_MS, djPhrasesFollow, djPhrasesStale, djTempoNow, djTempoMoved, djCarryTempo, djTempoSig]`;
      return {ed, sent, toasts, fakes, run: code => load(fakes, `() => { ${need}; return (async () => { ${code} })(); }`)};
    };
    const shown = ed => JSON.parse(JSON.stringify(ed.cues)).map(c => c.position_s);

    let e = editor({save: [{ok: false, error: "x"}]});
    e.ed.dirty.add("cues");
    await e.run(`await djPreview(ed, "autocue");`);
    assert.equal(e.ed.preview, null, "ungespeichert keine Vorschau");
    same([...e.ed.dirty], ["cues"]);

    // Ein Speichern lief beim Start der Vorschau noch und scheitert erst danach.
    e = editor({save: [{ok: true}]});
    await e.run(`await djPreview(ed, "autocue"); ed.dirty.add("cues");`);
    same(shown(e.ed), [9]);
    await e.run(`djClose(ed);`);
    same(e.sent, [[1]], "gespeichert wird der eigene Stand, nicht die Vorschau");

    // Waehrend der Berechnung geht die alte Vorschau wieder auf.
    e = editor({save: [{ok: true}]});
    e.fakes.opts.autocue = async () => {
      await e.run(`await djPreview(ed, "autocue");`);
      return {ok: true, status: "done", cues: [cue(5)]};
    };
    await e.run(`await djAutoCue(ed);`);
    same(e.sent, [], "ohne Klick wird nichts uebernommen");
    same([shown(e.ed), e.ed.preview.side], [[5], "autocue"], "die neue Vorschau ist offen");
    await e.run(`await djPreview(ed, "existing"); djPreviewEnd(ed);`);
    same(shown(e.ed), [1]);

    e = editor({save: [], autocue: {ok: true, status: "done", unchanged: true, cues: [cue(1)]}});
    await e.run(`await djAutoCue(ed);`);
    same([e.ed.autocue, e.fakes.AUTOCUE_PROPOSALS.size, shown(e.ed)], [null, 0, [1]], "ueberholter Vorschlag ist weg");

    // Speichern scheitert: keine Vorschau, also auch keine Meldung darueber.
    const no = {ok: false, error: "x"};
    e = editor({save: [no, no], autocue: {ok: true, status: "done", cues: [cue(5)]}});
    e.ed.dirty.add("cues");
    let drawn = 0;
    e.fakes.djRenderAll = () => { drawn++; };
    await e.run(`await djAutoCue(ed);`);
    same([e.ed.preview, e.ed.autocue.cues[0].position_s, e.toasts], [null, 5, ["autocue.banner"]], "ohne Vorschau der Balken");
    assert.ok(drawn, "der Balken wird gezeichnet");

    // Neues Beatgrid: der Vorschlag passt nicht mehr, auch einer in Berechnung.
    e = editor({save: []});
    await e.run(`djTouched(ed, "cues");`);
    assert.ok(e.ed.autocue, "Cues aendern laesst ihn stehen");
    await e.run(`djTouched(ed, "grid");`);
    await new Promise(setImmediate);       // Antwort auf /api/autocue/discard
    same([e.ed.autocue, e.fakes.AUTOCUE_PROPOSALS.size], [null, 0], "neues Grid verwirft den Vorschlag");
    e = editor({save: [{ok: true}]});
    e.fakes.opts.autocue = async () => {
      await e.run(`djTouched(ed, "grid");`);
      return {ok: true, status: "done", cues: [cue(5)]};
    };
    await e.run(`await djAutoCue(ed);`);
    same([e.ed.autocue, e.ed.preview, shown(e.ed), e.toasts], [null, null, [1], ["autocue.stale"]], "Grid waehrend der Berechnung geaendert");
  },

  "Reiter Info: Messung ist keine Bearbeitung, Zuruecksetzen nur mit Wirkung"() {
    const info = ed => load({ed: {r: {bp: 103}, segs: [], phrases: [], cues: [], tempoSeq: [], tempoSpan: null, tempoMain: null, vocals: null,
        locks: {grid: false, phrases: false}, edited: {}, origin: {}, src: {}, preview: null, ...ed},
      ICONS: {}, djIcon: name => name, PHRASES_AVAILABLE: true, AUTOCUE_AVAILABLE: true, djVocalsMeasurable: () => false,
      t: (k, v) => (k === "dj.decimal_sep" ? "," : k + (v ? ":" + Object.values(v).join("/") : ""))}, "() => djInfoHTML(ed)");
    // Der Knopf ist immer da, moeglich ist es nur ohne aria-disabled.
    const resets = html => [...html.matchAll(/data-dj="reset" data-field="(\w+)" title/g)].map(m => m[1]);
    const pale = html => [...html.matchAll(/off" data-dj="reset" data-field="(\w+)" aria-disabled="true" title="([\w.]+)/g)].map(m => m.slice(1));
    const segs = [{t: 0, bpm: 103, n: 1}, {t: 30, bpm: 103, n: 1, ramp: {beats: 32, anchors: []}}, {t: 45, bpm: 128, n: 1}];
    const grid = {segs, tempoSeq: [103, 128], tempoSpan: [103, 128], tempoMain: 128, edited: {grid: true}};

    const fresh = info({});
    assert.ok(/<b>103<\/b>/.test(fresh) && fresh.includes("dj.info_bpm_tag_only"));
    assert.ok(/class="dj-btn on" data-dj="analyseall"/.test(fresh), "ohne Analyse hervorgehoben");
    const measured = info({...grid, origin: {grid: "tracktab"}, src: {grid: "tracktab"}});
    assert.ok(measured.includes("103 → 128") && measured.includes("dj.source_tracktab_own · dj.info_ramps_one:1"), measured);
    assert.ok(/class="warn">triangle-alertdj\.info_bpm_tag:103/.test(measured), "BPM-Tag passt nicht zum laengsten Tempo");
    same(resets(measured), []);
    same(pale(measured), [["grid", "dj.info_reset_none"], ["phrases", "dj.info_delete_none"], ["cues", "dj.info_delete_none"]]);
    same(resets(info({edited: {cues: true}, origin: {cues: "edited"}})), [], "alle Cues entfernt: nichts zu loeschen");
    const cues = [{kind: "hot"}];
    same(resets(info({cues, edited: {cues: true}, origin: {cues: "edited"}})), ["cues"]);
    same(pale(info({cues, origin: {cues: "rekordbox"}, src: {cues: "rekordbox"}}))[2], ["cues", "dj.info_reset_none"]);
    same(resets(info({...grid, origin: {grid: "tracktab"}, src: {grid: "rekordbox"}})), ["grid"]);
    const edited = info({...grid, origin: {grid: "edited"}, src: {grid: "tracktab"}, locks: {grid: true, phrases: false}});
    same(resets(edited), ["grid"]);
    assert.ok(edited.includes("dj.source_edited") && /data-field="grid" aria-pressed="true"/.test(edited));

    // Zuruecksetzen ohne Quelle dahinter loescht: Papierkorb. Das Schloss folgt der Sperre.
    assert.ok(/dj\.info_reset:Beatgrid\/[^>]*>undo-2</.test(edited.replace(/dj\.field_grid/g, "Beatgrid")), edited);
    const alone = info({...grid, origin: {grid: "edited"}, src: {grid: null}});
    assert.ok(/data-dj="reset" data-field="grid" title="dj\.info_delete:[^>]*>trash</.test(alone), alone);
    assert.ok(/aria-pressed="true"[^>]*>lock</.test(edited) && /data-field="grid" aria-pressed="false"[^>]*>lock-open</.test(alone));
    assert.ok(/data-dj="autocue"[^>]*>square-sparkles</.test(edited), "Auto Cue steht als Symbol in der Zeile der Cues");
  },

  async "Analysieren: alle verfuegbaren Schritte nacheinander, Gesperrtes und Fehlendes nicht"() {
    const run = async ({locks = {}, phrases = true, vocals = true, autocue = true, other = false} = {}) => {
      const log = [], r = {p: "/a.mp3"}, ed = {path: r.p, r, locks, segs: [], phrases: [], loaded: true, side: "info"};
      const fakes = {ed, ICONS: {}, SVG: () => "", LUCIDE_ICONS: {}, t: k => k, PHRASES_AVAILABLE: phrases, AUTOCUE_AVAILABLE: autocue,
        djVocalsMeasurable: () => vocals, DJ: ed, DJ_ANALYSE: null, djRenderSide() {},
        analysePhrases: async (rows, drop, what) => { log.push(what); if (other) fakes.ctxOther(); },
        djAnalyseVocals: async (rows, o) => { log.push(`vocals ${o.force} ${o.quiet}`); },
        djAutoCue: async () => { log.push("autocue"); }, djBulkAutoCue: async (rows, o) => { log.push(`bulk ${o.ask}`); }};
      fakes.ctxOther = () => { ed.closed = true; };
      const html = load(fakes, "() => djAnalyseBtnHTML(ed)");
      await load(fakes, "() => { djAnalyseSteps(ed); return djAnalyseAll(ed); }");
      return [log, (html.match(/<span class="(off)?">/g) || []).length, / disabled/.test(html)];
    };
    same(await run(), [["both", "vocals false true", "autocue"], 4, false]);
    same(await run({vocals: false}), [["both", "autocue"], 3, false]);
    same(await run({autocue: false, locks: {grid: true}}), [["phrases", "vocals false true"], 3, false]);
    same(await run({phrases: false, autocue: false}), [["vocals false false"], 1, false]);
    same(await run({vocals: false, autocue: false, locks: {grid: true, phrases: true}}), [[], 2, true]);
    same(await run({phrases: false, vocals: false, autocue: false}), [[], 0, false]);
    same((await run({other: true}))[0], ["both", "vocals false true", "bulk false"], "Editor inzwischen zu");
  },

  "Zeilenmenue: Historie in Bearbeiten und DJ direkt vor Loeschen"() {
    for (const layout of ["edit", "dj"]) {
      const items = load({r: {p: "/a.mp3"}, state: {layout}, apiMode: true, REKORDBOX_NAME: "", BPMKEY_AVAILABLE: false, GENREMOOD_AVAILABLE: false,
        PHRASES_AVAILABLE: false, STEMS_AVAILABLE: false, ICONS: {}, LUCIDE_ICONS: {}, SVG: () => "", t: k => k,
        currentPlaylistNode: () => null, currentRekordboxPlaylist: () => null, currentMusicPlaylist: () => null,
        isFixable: () => false, keyNeedsSync: () => false, djVocalsMeasurable: () => false}, "() => rowMoreMenuItems(r)");
      same(items.slice(-4).map(i => i.head || i.label), ["rowmenu.group_info", "dj.history", "bulk.group_delete", "rowmenu.trash"], layout);
    }
  },

  "Reiter: Beatgrid zeigt Info, Phrasen die Phrasen, Beatjump laesst die Leiste stehen"() {
    const ed = {mode: "cue", side: "hot"};
    const set = mode => load({ed, mode, djPrefs: () => ({}), djSavePrefs() {}, djRenderChrome() {}, djRenderSide() {}, djRenderTools() {},
      requestWavePaint() {}}, "() => djSetMode(ed, mode)");
    const sides = ["grid", "cue", "phrase", "cue"].map(mode => { set(mode); return ed.side; });
    same(sides, ["info", "info", "phrases", "phrases"]);
  },

  "Tastenkuerzel: Beschriftung folgt dem Layout, jeder Text ist uebersetzt"() {
    const de = vm.runInNewContext(read("i18n/de.js") + ";I18N_DE");
    const groups = layout => load({DJ_KEY_LAYOUT: layout, LANG: "de", t: k => { assert.ok(de[k], k); return de[k]; }},
      "() => { const g = djShortcutGroups(); g.forEach(x => [x.title, x.note, ...(x.rows || []).map(r => r[1])].forEach(k => k && t(k))); return g; }");
    const loops = layout => groups(layout).find(g => g.title === "dj.keys_loops").caps;
    same(loops("qwertz").slice(5, 8), [["Z", "2"], ["U", "1"], ["I", "1/2"]]);
    same(loops("qwerty")[5], ["Y", "2"]);
    same(loops("azerty").slice(0, 2), [["A", "64"], ["Z", "32"]]);
  },

  "Uebersetzungen: gleiche Schluessel und Platzhalter"() {
    const table = f => vm.runInNewContext(read(f) + `;${f.includes("de") ? "I18N_DE" : "I18N_EN"}`);
    const de = table("i18n/de.js"), en = table("i18n/en.js");
    const holes = s => [...new Set(String(s).match(/\{\w+\}/g) || [])].sort().join();
    const bad = [];
    for (const k of Object.keys(de)) {
      if (!(k in en)) bad.push(`${k}: fehlt in en.js`);
      else if (holes(de[k]) !== holes(en[k])) bad.push(`${k}: ${holes(de[k])} / ${holes(en[k])}`);
    }
    for (const k of Object.keys(en)) if (!(k in de) && !/^s[gfo]\./.test(k)) bad.push(`${k}: fehlt in de.js`);
    same(bad, []);
  },

  // Nutzervorgabe: rot heisst "nicht in der Playlist"; gemeldet wird sonst nur, was schon in
  // DIESER Playlist steht. Dass ein Track in Rekordbox schon existiert (rb), fragt nichts.
  async "Rekordbox-Playlist: Ziehen fragt nur nach der Ziel-Playlist"() {
    const run = async (add, opts = {}) => {
      const rb = rbQueue({"/api/rekordbox-add-playlist": () => ({added: [], skipped: [], errors: {}, playlist: "Techno", ...add})}, opts);
      await rb.api.drop("1", "Techno", ["a", "b"]);
      await rb.idle();
      return rb;
    };
    const both = await run({added: ["a", "b"]});
    same(both.seen, [["ok", "toast.rekordbox_added:2"]]);
    same(both.calls.map(c => c.url), ["/api/rekordbox-add-playlist"], "keine Uebertragung auf vorhandene Tracks");
    same(both.calls[0].body.paths, ["a", "b"]);
    same((await run({added: ["a"], skipped: ["b"]})).seen, [["ok", "toast.rekordbox_added:1, toast.rekordbox_skipped_suffix:1"]]);
    same((await run({skipped: ["a", "b"]})).seen, [["ok", "toast.rekordbox_already:2"]]);
    same((await run({added: ["a"], errors: {b: "x"}})).seen, [["error", "toast.rekordbox_not_added:1"], ["ok", "toast.rekordbox_added:1"]]);
    // Geschrieben, nur die Ansicht hakt: hoechstens gelb.
    same((await run({added: ["a", "b"]}, {refresh: true})).seen, [["ok", "toast.rekordbox_added:2"], ["warn", "rbqueue.after_failed"]]);
  },

  async "Rekordbox-Warteschlange: nacheinander, eine Sicherung, neue Playlist ist sofort Ziel"() {
    let active = 0, most = 0;
    const slow = async data => { most = Math.max(most, ++active); await new Promise(r => setImmediate(r)); active--; return data; };
    const rb = rbQueue({
      "/api/rekordbox-playlist-edit": b => slow({id: b.op === "move" ? b.id : "77", name: b.name}),
      "/api/rekordbox-add-playlist": b => slow({added: b.paths, skipped: [], errors: {}}),
    });
    const names = () => rb.api.nodes().sort((a, b) => a.seq - b.seq).map(n => n.name);
    const all = [rb.api.duplicate("rekordbox", rb.api.nodes()[0])];
    same(names(), ["Eins", "Eins (Kopie)", "Zwei"], "steht sofort hinter dem Original");
    const copy = rb.api.nodes().find(n => n.name === "Eins (Kopie)");
    assert.ok(copy.id.startsWith("tmp-"));
    same([copy.kind, copy.count], ["playlist", 5]);
    all.push(rb.api.drop(copy.id, copy.name, ["a"]), rb.api.move(copy.id, "9"));
    assert.equal(rb.api.open(), 3);
    await Promise.all(all); await rb.idle();
    same(rb.calls.map(c => [c.body.op || "add", c.body.id || c.body.playlist_id]), [["duplicate", "1"], ["add", "77"], ["move", "77"]]);
    assert.equal(new Set(rb.calls.map(c => c.body.session)).size, 1, "ein Token je Lauf");
    assert.equal(most, 1, "nie zwei gleichzeitig");
    assert.equal(rb.reloads(), 1, "erst am Ende neu gelesen");
    assert.equal(rb.api.open(), 0);
    assert.ok(!rb.api.nodes().some(n => String(n.id).startsWith("tmp-")));
  },

  // Nutzervorgabe: alle TrackTab-Regeln zeigen, was Rekordbox nicht kennt gesperrt mit Grund.
  "Rekordbox-Regeln: jedes TrackTab-Feld steht zur Wahl, Unbekanntes gesperrt"() {
    const python = path.join(UI, "..", "..", ".venv", "bin", "python");
    const server = JSON.parse(require("child_process").execFileSync(fs.existsSync(python) ? python : "python3", ["-c",
      "import json; from app import rbsmart as r; print(json.dumps([{k: v[1] for k, v in r.FIELDS.items()}, r.UNITS]))"],
      {cwd: path.join(UI, "..", "..")}));
    const out = load({t: k => k, META: {}}, `() => {
      const list = rbSmartFieldList(), labels = list.map(o => o.label), row = r => rbSmartRowHtml(r, 0, {keys: ["8A", "9A"], mytags: [{id: "7", name: "Peak", group: "Situation"}], colors: [{id: "2", name: "Rot"}]});
      const c = (prop, op, left = "", unit = "", right = "") => ({prop, op, unit, left, right});
      const setOp = (rule, op) => { rbSmartSetOp(rule, op); return rule; };
      return {list, labels, sorted: [...labels].sort(cmpText), all: smartFields().map(f => f.key), fields: RB_SMART_FIELDS,
        ops: Object.fromEntries(RB_SMART_FIELDS.map(f => [f.prop, RB_SMART_OPS[f.kind].map(o => o[0]).sort((a, b) => a - b)])),
        units: RB_SMART_UNITS, genre: row(c("genre", 8, 'a"<b')), range: row(c("stockDate", 5, "2024-01-01", "", "2024-01-31")),
        tag: row(c("myTag", 8, "9")), mix: row(c("mixName", 8, "Edit")), created: row(c("dateCreated", 5, "2026-12-21", "", "2026-12-27")), foreign: row(c("discNo", 1, "1")), bpm: row(c("bpm", 1, "12811", "0", "0")),
        stars: row(c("rating", 5, "3", "", "5")), color: row(c("grouping", 1, "2")), bpmRange: setOp(c("bpm", 1, "12811", "0", "0"), 5), week: row(c("stockDate", 6, "2", "week")),
        toRange: setOp(c("stockDate", 6, "30", "day"), 5), keep: setOp(c("year", 5, "1990", "", "1999"), 3)};
    }`);
    // Nutzervorgabe: eine alphabetische Liste, nicht nach bekannt/unbekannt getrennt.
    same(out.labels, [...out.sorted]);
    const lockedBy = why => out.list.filter(o => o.locked === why).map(o => o.value);
    const unknown = lockedBy("rbsmart.lock_unknown");
    const mapped = out.fields.map(f => f.key).filter(Boolean);
    same([...mapped, ...unknown.map(v => v.slice(2))].sort(), [...out.all].sort(), "kein TrackTab-Feld fehlt");
    // Dieselben Felder, Operatoren und Einheiten wie der Server (rbsmart.py).
    const sorted = Object.fromEntries(Object.entries(server[0]).map(([k, v]) => [k, [...v].sort((a, b) => a - b)]));
    assert.deepStrictEqual(JSON.parse(JSON.stringify(out.ops)), sorted);
    same(out.units, server[1]);
    assert.ok(/<option value="x-co" disabled>[^<]*\(rbsmart\.lock_unknown\)</.test(out.genre) && !out.genre.includes("<optgroup") && /<option value="genre" selected>/.test(out.genre));
    assert.ok(out.genre.includes("a&quot;&lt;b"));
    same([(out.range.match(/type="date"/g) || []).length, out.tag.includes("rbsmart.value_missing")], [2, true]);
    // Nicht bearbeitbar: ohne Eingabefeld, bleibt aber sichtbar.
    assert.ok(/<input[^>]*value="Edit"/.test(out.mix));
    same((out.created.match(/type="date"/g) || []).length, 2);
    for (const html of [out.foreign, out.week]) assert.ok(html.includes("rulekept") && !/<input|<select/.test(html));
    assert.ok(/step="0.01"[^>]*value="128.11"/.test(out.bpm), "BPM mal 100 gespeichert, mit Komma gezeigt");
    same([out.bpmRange.right, (out.stars.match(/ selected>★+/g) || []).length], ["", 2]);
    assert.ok(/<option value="2" selected>Rot</.test(out.color));
    same([out.toRange.left, out.toRange.unit, out.keep.left, out.keep.right], ["", "", "1990", ""]);
  },

  async "Rekordbox-Regeln: anlegen, aendern und umbenennen ueber die Warteschlange"() {
    const rb = rbQueue({"/api/rekordbox-playlist-edit": b => ({id: b.id || "77", name: b.name || "x"})});
    const base = {match: "all", conditions: [{prop: "genre", op: 8, unit: "", left: "House", right: ""}]};
    const next = {...base, match: "any"};
    const job = rb.api.smart.create(null, "Neu", base, 4);
    const fresh = rb.api.nodes().find(n => n.name === "Neu");
    same([fresh.kind, fresh.count], ["smart", 4]);
    await Promise.all([job, rb.api.smart.save(rb.api.nodes().find(n => n.id === "2"), "Zwo", base, next, 9)]);
    await rb.idle();
    same(rb.calls.map(c => [c.body.op, c.body.id || null]), [["create", null], ["rules", "2"], ["rename", "2"]]);
    same([rb.calls[1].body.rules, rb.calls[1].body.base], [next, base]);
    rb.calls.length = 0;
    await rb.api.smart.save({id: "2", name: "Zwo"}, "Zwo", base, base, 9);
    same(rb.calls, [], "nichts geaendert, nichts geschrieben");
    const open = rbQueue({}, {running: true});
    await open.api.smart.save({id: "2", name: "Zwei"}, "Zwei", base, next, 9);
    same(open.api.plan().map(j => j.op), ["rules"]);
    same(open.api.nodes().find(n => n.id === "2").count, null, "Anzahl erst nach dem Uebertragen");
  },

  async "Rekordbox geoeffnet: vormerken, von Hand uebertragen, Reihenfolge und Kennungen"() {
    const rb = rbQueue({}, {running: true, inList: ["b"]});
    const urls = () => rb.calls.map(c => c.url).filter(Boolean);
    await rb.api.duplicate("rekordbox", rb.api.nodes()[0]);
    const copy = rb.api.nodes().find(n => n.name === "Eins (Kopie)");
    await Promise.all([rb.api.drop(copy.id, copy.name, ["a", "b"]), rb.api.drop("1", "Eins", ["b"])]);
    await rb.idle();
    assert.ok(urls().every(u => u === "/api/rekordbox-jobs"), "nichts nach Rekordbox geschrieben");
    same(rb.seen, [["ok", "rbplan.queued"], ["ok", "rbplan.queued rbplan.queued_skipped:1"], ["ok", "toast.rekordbox_already:1"]]);
    same([rb.reloads(), rb.api.plan().map(j => j.op)], [0, ["duplicate", "add"]]);
    same(rb.api.nodes().find(n => n.id === copy.id).count, 6, "steht samt Anzahl im Baum");
    // Geschlossen, aber es wartet noch etwas: hinten anstellen, sonst stimmt die Reihenfolge nicht.
    rb.opts.running = false;
    await rb.api.move("2", "1");
    await rb.idle();
    same([rb.api.plan().map(j => j.op), urls().includes("/api/rekordbox-playlist-edit")], [["duplicate", "add", "move"], false]);
    // Loeschen saehe einen Baum, den Rekordbox noch nicht hat.
    await rb.api.remove(rb.api.nodes().find(n => n.id === "1"));
    same([rb.seen.at(-1), rb.calls.at(-1).url], [["warn", "rbplan.first"], "/api/rekordbox-jobs"]);
    await rb.api.transfer();
    same(rb.seen.at(-1), ["ok", "rbplan.done"]);
    same([rb.api.plan(), new Set(rb.calls.filter(c => /step/.test(c.url || "")).map(c => c.body.session)).size], [[], 1]);
  },

  async "Rekordbox: Kopie wartet, das Original laesst sich bis dahin nicht aendern"() {
    const job = {id: 1, op: "duplicate", node_id: "8", parent_id: null, before_id: null, name: "Kopie", node_name: null, folder: true, tmp_id: "tmp-1", paths: [], error: null};
    const nodes = [{id: "8", parent: null}, {id: "1", parent: "8"}, {id: "2", parent: null}];
    const notes = [], sent = [];
    let current = "1";
    const api = load({EXT_TREES: {rekordbox: {nodes, base: nodes}}, RB_PLAN: [job], rbRunning: false, RB_PLAN_BUSY: false, t: k => k, note: text => notes.push(text),
      state: {selected: new Set()}, DATA: [{k: "a"}, {k: "b"}], extRowKey: r => r.k, saveFilters() {}, syncSortHeaders() {}, askConfirmSimple: async () => true,
      currentRekordboxPlaylist: () => ({id: current, key: "k", name: "x"}), EXT_CONTENTS: new Map([["k", {entries: [{key: "a", entryId: "e1"}, {key: "b", entryId: "e2"}]}]]),
      rbEntriesForRows: () => [{key: "a", entryId: "e1"}], rbPreviewEntries() {}, rbEnqueue: async j => { sent.push(j.node); }},
      "() => { [rbCopyWaits, rbShownId, RB_TMP_IDS]; return {remove: removeFromRekordboxPlaylist, reorder: reorderRekordboxPlaylist}; }");
    await api.remove([{}]);
    await api.reorder([0], {k: "b"}, "after");
    same([notes, sent], [["rbplan.copy_first", "rbplan.copy_first"], []]);
    current = "2";
    await api.remove([{}]);
    await api.reorder([0], {k: "b"}, "after");
    same([notes.length, sent], [2, ["2", "2"]]);
    // Rueckgaengig aus einem Toast von vorher laeuft ueber die Warteschlange.
    const rb = rbQueue({"/api/rekordbox-restore-entries": () => ({restored: ["c1"]})}, {jobs: [{...job, node_id: "1", folder: false}]});
    await rb.api.reload();
    await rb.api.undo("1", "Eins", ["c1"]);
    await rb.api.undo("2", "Zwei", ["c1"]);
    await rb.idle();
    same([rb.seen.map(x => x[0]), rb.calls.map(c => c.body.playlist_id)], [["error", "ok"], ["2"]]);
  },

  async "Backup einlesen: eigene Backups aller Plaene, neueste zuerst"() {
    const set = (name, created, ok = true) => ({name, created, parts: {tracktab: {ok}}});
    const calls = [], picked = {has: {}, source: "/x"};
    const api = load({MOVE_PICK: null, t: k => k, esc: s => String(s), fbRow: (i, tone, title, sub, btn) => title + btn, moveCard: h => h, fbDate: d => "D" + d,
      moveBtn: (act, icon, label, arg) => act === "pick-set" ? `[${arg}]` : "", fbParts: () => "", moveDraw() {}, fbNote: () => "",
      FB_STATUS: {plans: [{id: "bp_a", name: "SSD", sets: [set("alt", 1), set("kaputt", 9, false)]}, {id: "bp_b", name: "NAS", sets: [set("neu", 5)]}]},
      fbApi: async (url, body) => { calls.push([url, body]); return picked; }}, "() => { [fbUsable]; return {step: moveStepSource, act: moveAction}; }");
    const html = api.step()[0];
    same(html.match(/D\d[^\[]*\[[^\]]*\]/g), ["D5 · NAS[bp_b/neu]", "D1 · SSD[bp_a/alt]"]);
    await api.act("pick-set", "bp_b/neu");
    same(calls, [["/api/migrate/pick", {plan: "bp_b", name: "neu"}]]);
  },

  async "Beenden waehrend Backup oder Wiederherstellung: Grund nennen und zum Lauf springen"() {
    const de = vm.runInNewContext(read("i18n/de.js") + ";I18N_DE"), en = vm.runInNewContext(read("i18n/en.js") + ";I18N_EN");
    const seen = [];
    const overlay = {style: {display: "none"}};
    const show = load({t: k => k, note: (text, warn) => { assert.ok(de[text] && en[text], text); seen.push([text, warn]); },
      document: {getElementById: id => id === "settingsOverlay" ? overlay : id}, openMove: async () => seen.push("move"),
      openSettings: async () => { seen.push("settings"); overlay.style.display = "flex"; }, fbLoad: async () => seen.push("load"),
      showSettingsSpot: (sg, el) => seen.push([sg, el])}, "() => { [fbShowJob]; return showQuitBlocker; }");
    const run = async (blocked, cancellable) => { seen.length = 0; await show({blocked, cancellable}); return [...seen]; };
    same(await run("backup", true), [["quit.blocked_backup", "soft"], "settings", ["fullbackup", "fbPlans"]]);
    same(await run("backup", true), [["quit.blocked_backup", "soft"], "load", ["fullbackup", "fbPlans"]]);
    same(await run("restore", true), [["quit.blocked_restore", "soft"], "move"]);
    same(await run("restore", false), [["quit.blocked_restore_short", "soft"]]);
    same(await run("backup", false), [["quit.blocked_backup_short", "soft"]]);
  },

  "Laufendes Backup: Zeile unter dem Titel"() {
    const part = () => ({innerHTML: "", textContent: "", className: "", firstElementChild: {style: {}}});
    const el = {hidden: true, children: [part(), part(), part(), part()]}, shown = [];
    const line = load({t: (k, v) => v ? k + JSON.stringify(v) : k, document: {getElementById: () => el}, FB_STATUS: null, fbIcon: n => n,
      fbSize: n => n + "B", fbNum: String, fbDuration: s => s + "s", fbShowJob: r => shown.push(r)}, "() => { [fbJobText, fbJobSub]; return fbLine; }");
    line({running: true, kind: "backup", phase: "music", done: 5, total: 10, files: [1, 2], rest: 60});
    const [, bar, phase, nums] = el.children;
    same([el.hidden, bar.className, bar.firstElementChild.style.width, phase.textContent], [false, "bar", "50%", "fb.line_saving"]);
    assert.match(nums.textContent, /fb\.phase_music.*5B.*10B.* · fb\.files.* · fb\.rest/);
    el.onclick();
    line({running: true, kind: "migrate", phase: "unpack", done: 0, total: 0});
    same([bar.className, bar.firstElementChild.style.width, phase.textContent, nums.textContent], ["bar indet", "", "fb.phase_unpack", ""]);
    el.onclick();
    same(shown, [false, true]);
    line({running: false});
    assert.equal(el.hidden, true);
  },

  async "Automatisches Backup: ein Fehler meldet sich ohne offene Einstellungen"() {
    const notes = [];
    const lines = [];
    let job = {seq: 0, running: false}, watched = 0, quiet = 0, plans = [];
    const plan = more => ({name: "SSD", interval: "daily", due: true, target: {state: "ok"}, last_ok: null, last_error: null, ...more});
    const api = load({FB_TIMER: null, FB_SEQ: null, MOVE_ACTIVE: false, setInterval() {}, t: k => k, note: (text, warn) => notes.push([text, warn]), fbDate: String, fbErrorText: e => e.code, fbAsk() {},
      esc: String, fbSendBrowserState() {}, openMove() {}, fbLoad: async () => ({plans, job}), fbWatch: q => { if (q) quiet++; else watched++; }, fbLine: j => lines.push(j.running), fbApi: async () => ({job})},
      "() => { [FB_POLL_MS, fbMustTell]; return {init: initFullBackup, poll: fbPollJob}; }");
    await api.poll();
    job = {seq: 1, running: true, scheduled: true}; await api.poll();
    assert.equal(watched, 0);
    same([quiet, lines], [1, [true]], "Lauf aus einem anderen Fenster: Zeile zeigen, still verfolgen");
    job = {seq: 1, running: false, scheduled: true, error: {code: "space"}}; await api.poll();
    assert.equal(watched, 1);
    job = {seq: 2, running: false, scheduled: true, result: {complete: true}}; await api.poll();
    job = {seq: 3, running: false, kind: "verify", error: {code: "x"}}; await api.poll();
    assert.equal(watched, 1, "gelungen oder aus einem anderen Fenster: keine Meldung");
    // Schon vor dem Laden gescheitert; ein Plan ohne Platte meldet sich nur einmal.
    plans = [plan({last_error: {code: "space", ts: 1}}), plan({last_error: {code: "space", ts: 1}, target: {state: "missing"}}), plan({interval: "off", last_error: {code: "space", ts: 1}})];
    await api.init();
    same(notes, [["fb.due_unavailable", "soft"], ["fb.plan_failed", true]]);
    // Abgerissen und faellig: das steht in der Nachfrage, nicht noch als Meldung.
    notes.length = 0;
    plans = [plan({last_error: {code: "interrupted", ts: 1}})]; await api.init();
    same(notes, []);
    plans = [plan({last_error: {code: "interrupted", ts: 1}, due: false})]; await api.init();
    same(notes, [["fb.plan_failed", true]]);
  },

  async "Backup-Nachfrage: antworten, zweites Fenster, Start ohne Antwort"() {
    const els = {}, notes = [], calls = [];
    let status = {ask: null, job: {running: false}}, fail = null, watched = 0;
    const el = id => els[id] || (els[id] = {style: {}});
    const api = load({LANG: "de", document: {getElementById: el}, setInterval: () => 7, clearInterval() {}, esc: String, t: (k, v) => k + (v && v.name ? ":" + v.name : ""),
      note: (text, soft) => notes.push([text, soft || ""]), fbSendBrowserState: async () => calls.push("browser"), fbLoad: async () => calls.push("load"),
      fbWatch: () => { watched++; }, fbNote: (tone, html) => html, fbErrorText: e => e.code, FB_ASK: null,
      fbApi: async (url, body) => { if (!body) return status; calls.push(body.action); if (fail) throw {code: fail}; return {next: 2e9}; }},
      "() => { [fbNext, fbDate, fbAge, fbDuration, fbNum, fbAskCount]; return {ask: fbAsk, answer: fbAnswer, tick: fbAskTick}; }");
    const ask = {plan: "a", name: "SSD", seconds: 272, last_ok: null, last_secs: 360, interrupted: true};
    const open = () => el("backupAskOverlay").style.display === "flex";
    api.ask(ask);
    assert.ok(open() && el("backupAskNote").textContent.includes("fb.ask_interrupted"));
    fail = "missing"; await api.answer("now");
    assert.ok(open() && el("backupAskError").innerHTML === "missing", "Fehler steht im Dialog");
    fail = null; await api.answer("60");
    assert.ok(!open());
    same(calls, ["browser", "now", "60", "load"]);
    same(notes.splice(0), [["fb.ask_moved", ""]]);
    api.ask(ask); fail = "ask_gone"; await api.answer("skip");
    assert.ok(!open());
    same(notes.splice(0), [["ask_gone", "soft"]]);
    // Frist um: der Server hat gestartet, das Fenster schliesst sich und beobachtet den Lauf.
    api.ask(ask); status = {ask: null, job: {running: true, plan: "a"}};
    for (let n = 0; n < 5; n++) await api.tick();
    assert.ok(!open() && watched === 1);
    same(notes, [["fb.ask_started:SSD", ""]]);
  },

  "Backup-Fortschritt: Dateien, Restzeit, Dauer und Rhythmus"() {
    const api = load({LANG: "de", t: (k, v) => k + (v ? JSON.stringify(Object.values(v)) : ""), FB_STATUS: {plans: [{id: "a", last_secs: 360}]}},
      "() => { [fbNum, fbSize, fbWeekday]; return {dur: fbDuration, sub: fbJobSub, text: fbJobText, rhythm: fbRhythm}; }");
    same([5, 60, 560, 860, 3500, 3600, 5000, 7300].map(api.dur), ['fb.dur_minute', 'fb.dur_minute', 'fb.dur_minutes[9]', 'fb.dur_minutes[15]', 'fb.dur_hours["1"]',
      'fb.dur_hours["1"]', 'fb.dur_hours_minutes["1",20]', 'fb.dur_hours["2"]']);
    same(api.sub({kind: "backup", plan: "a", files: [2310, 5840], rest: 860}), 'fb.files["2.310","5.840"] · fb.rest["fb.dur_minutes[15]"]');
    same(api.sub({kind: "backup", plan: "a", files: [1, 2], rest: null}), 'fb.files["1","2"]');
    same(api.sub({kind: "backup", plan: "a", files: [0, 4, 13510], rest: null}), 'fb.files["0","4"] · fb.kept["13.510"]');
    same([api.sub({kind: "backup", plan: "a", files: null, rest: null}), api.sub({kind: "once", plan: ""})], ['fb.last_took["fb.dur_minutes[6]"]', ""]);
    assert.ok(api.text({phase: "tracktab", done: 7e8, total: 8e8}).includes("700 MB"));
    same([{interval: "biweekly", weekday: 6, time: "20:00"}, {interval: "daily", weekday: -1, time: ""}].map(api.rhythm),
      ['fb.rhythm_biweekly fb.on_day["Sonntag"] fb.from_time["20:00"]', "fb.rhythm_daily"]);
  },

  async "Rekordbox-Ordner duplizieren: Inhalt steht als Vorschau da und bekommt seine echten Kennungen"() {
    const base = () => [{id: "1", parent: null, kind: "folder", name: "Sets", seq: 1, count: 0}, {id: "2", parent: "1", kind: "folder", name: "Unter", seq: 1, count: 0},
      {id: "3", parent: "2", kind: "playlist", name: "Tief", seq: 1, count: 4}, {id: "4", parent: null, kind: "playlist", name: "Zwei", seq: 2, count: 1}];
    const look = () => ({state: {extStyles: {"rekordbox:3": {color: "fl2"}}, treeClosed: ["rekordbox:1", "rekordbox:2"]}, base: base()});
    const kids = (rb, id) => rb.api.nodes().filter(n => n.parent === id);
    const copyOf = rb => rb.api.nodes().find(n => n.name === "Sets (Kopie)");
    // Direkt geschrieben.
    const rb = rbQueue({"/api/rekordbox-playlist-edit": b => ({id: "70", name: b.name, ids: {2: "72", 3: "73"}})}, look());
    const all = rb.api.duplicate("rekordbox", rb.api.nodes()[0]), tmp = copyOf(rb).id;
    same(kids(rb, tmp).map(n => [n.id, n.name, n.preview]), [[tmp + "/2", "Unter", true]]);
    same(kids(rb, tmp + "/2").map(n => [n.id, n.name, n.count, n.preview]), [[tmp + "/3", "Tief", 4, true]]);
    await all; await rb.idle();
    same([kids(rb, "70").map(n => [n.id, n.preview]), kids(rb, "72").map(n => n.id)], [[["72", false]], ["73"]]);
    same([rb.state.extStyles, rb.state.treeClosed], [{"rekordbox:3": {color: "fl2"}, "rekordbox:73": {color: "fl2"}},
      ["rekordbox:1", "rekordbox:2", "rekordbox:70", "rekordbox:72"]]);
    // Vorgemerkt: ansehen ja, verschieben nein; Verwerfen raeumt alles ab.
    const plan = rbQueue({}, {...look(), running: true, ids: {2: "78", 3: "79"}});
    await plan.api.duplicate("rekordbox", plan.api.nodes()[0]); await plan.idle();
    same(plan.api.plan().map(j => [j.op, j.node_id, j.folder]), [["duplicate", "1", true]]);
    const deep = plan.api.nodes().find(n => n.name === "Tief" && n.preview);
    plan.api.seed("3", {paths: ["a"], entries: [{key: "a", entryId: "e", contentId: "c"}], set: new Set(["a"])});
    same((await plan.api.contents(deep.id)).entries, [{key: "a", entryId: null, contentId: "c", queued: null}]);
    const before = plan.calls.length;
    await plan.api.moveNode({source: "rekordbox", node: deep}, {dataset: {lazy: "rekordbox"}}, "into");
    same([plan.calls.length, plan.seen.at(-1)], [before, ["warn", "rbplan.copy_waits"]]);
    plan.opts.running = false;
    await plan.api.transfer();
    same(plan.state.treeClosed, ["rekordbox:1", "rekordbox:2", "rekordbox:77", "rekordbox:78"]);
    assert.ok(!plan.api.nodes().some(n => String(n.id).startsWith("tmp-")));
    const drop = rbQueue({}, {...look(), running: true});
    await drop.api.duplicate("rekordbox", drop.api.nodes()[0]); await drop.idle();
    await drop.api.discard([1]);
    same([drop.api.nodes().length, drop.state.treeClosed, drop.state.extStyles], [4, ["rekordbox:1", "rekordbox:2"], {"rekordbox:3": {color: "fl2"}}]);
    // Scheitert das Schreiben, bleibt ebenfalls nichts zurueck.
    const bad = rbQueue({"/api/rekordbox-playlist-edit": () => { throw new Error("kaputt"); }}, look());
    await bad.api.duplicate("rekordbox", bad.api.nodes()[0]); await bad.idle();
    same([bad.api.nodes().length, bad.state.treeClosed, bad.seen], [4, ["rekordbox:1", "rekordbox:2"], [["error", "tree.duplicate_failed"]]]);
  },

  async "Rekordbox startet waehrend der Uebertragung: der Rest bleibt vorgemerkt"() {
    const rb = rbQueue({}, {running: true, startsAfter: 1});
    await rb.api.duplicate("rekordbox", rb.api.nodes()[0]);
    const tmp = rb.api.nodes().find(n => n.name === "Eins (Kopie)").id;
    await rb.api.drop(tmp, "Eins (Kopie)", ["a"]);
    await rb.idle();
    await rb.api.transfer();
    same([rb.seen.at(-1), rb.api.plan().map(j => [j.op, j.node_id])], [["error", "rbplan.interrupted:1"], [["add", "77"]]]);
    // Startet es genau beim direkten Schreiben, geht die Aenderung nicht verloren.
    const late = rbQueue({"/api/rekordbox-add-playlist": () => { throw Object.assign(new Error("laeuft"), {sticky: true}); }});
    await late.api.drop("1", "Eins", ["a"]);
    await late.idle();
    same([late.seen, late.api.plan().map(j => j.paths)], [[["ok", "rbplan.queued_behind"]], [["a"]]]);
  },

  async "Rekordbox-Uebertragung: Mitverworfenes und Abgelehntes steht in der Meldung"() {
    const job = (id, op, more) => ({id, op, node_id: null, parent_id: null, before_id: null, name: null, node_name: "Eins", folder: false, tmp_id: null, paths: [], error: null, ...more});
    const jobs = [job(1, "duplicate", {node_id: "1", name: "Kopie", tmp_id: "tmp-1"}), job(2, "add", {node_id: "tmp-1", node_name: "Kopie", paths: ["a", "b"]}),
      job(3, "add", {node_id: "2", node_name: "Zwei", paths: ["a", "b"]})];
    const rb = rbQueue({}, {jobs, steps: [
      () => { const gone = jobs.splice(0, 2); return {job: gone[0], done: true, dropped: "gibt es nicht mehr", dropped_ids: [1, 2], jobs: [...jobs]}; },
      () => { jobs[0] = {...jobs[0], paths: ["b"]}; return {job: jobs[0], done: false, result: {added: ["a"], errors: {b: "kaputt"}}, jobs: [...jobs]}; },
      () => { throw new Error("b: kaputt"); }]});
    await rb.api.transfer();
    same(rb.failures, [["rbqueue.job_duplicate", "gibt es nicht mehr"], ["rbqueue.job_add:2", "rbplan.dropped_with"], ["b", "kaputt"]]);
    same([rb.seen.at(-1), rb.api.plan().map(j => j.paths)], [["error", "rbplan.failed:1"], [["b"]]]);
  },

  async "Rekordbox-Uebertragung: Verwerfen wartet, bis sie fertig ist"() {
    const jobs = [{id: 1, op: "create", node_id: null, parent_id: null, before_id: null, name: "Neu", node_name: null, folder: false, tmp_id: "tmp-1", paths: [], error: null}];
    const rb = rbQueue({}, {jobs, steps: [async () => { await rb.api.discard([1]); return {job: jobs.shift(), done: true, result: {id: "77"}, jobs: []}; }]});
    await rb.api.transfer();
    same([rb.seen, rb.calls.filter(c => c.url === "/api/rekordbox-jobs-discard").length], [[["warn", "rbplan.discard_busy"], ["ok", "rbplan.done"]], 0]);
  },

  "Rekordbox geoeffnet: Sperre nur fuer das, was sich nicht vormerken laesst"() {
    const menu = (rbRunning, node) => load({rbRunning, rbAgent: false, ICONS: {}, EXT_SOURCES: {rekordbox: {prefix: "rb:"}}, document: {addEventListener() {}},
      t: k => k, node, columnViewMenuItem: () => null}, "() => extNodeMenuItems('rekordbox', node).filter(i => i.label).map(i => [i.label, i.rblock || null, rbLockAttr(i.rblock)])");
    const list = {id: "1", kind: "playlist", name: "Eins"}, by = rows => Object.fromEntries(rows.map(r => [r[0], r[2]]));
    const open = by(menu(true, list));
    same(open["rbpush.menu"], ' data-rblock="rbpush.menu" aria-disabled="true"');
    same(open["tree.delete"], ' data-rblock="tree.delete" aria-disabled="true"');
    // Wird vorgemerkt: bleibt bedienbar.
    same([open["tree.edit"], open["tree.duplicate"]], ["", ""]);
    // Geschlossen: nur die Kennzeichnung fuer rbSyncLocks(), keine Sperre.
    same(by(menu(false, list))["tree.delete"], ' data-rblock="tree.delete"');
    // Nur vorgemerkte Playlist: verwerfen geht immer.
    same(by(menu(true, {...list, id: "tmp-1"}))["rbplan.discard_node"], "");
  },

  "Rekordbox geoeffnet: Entfernen gesperrt, ausser fuer blosse Vormerkungen"() {
    const attr = load({rbRunning: true, extRowKey: r => r.p,
      EXT_CONTENTS: new Map([["1", {entries: [{key: "a", entryId: "9"}, {key: "b", queued: 3}]}]])},
      "() => { [rbLockAttr, rbLockEntries, rbLock, rbWrittenKeys, esc]; return paths => rbLockAttr(rbLockEntries({key: '1'}, paths.map(p => ({p})), {title: 'weg'}).rblock); }");
    same([attr(["a"]), attr(["b"]), attr(["a", "b"])],
      [' data-rblock="weg" aria-disabled="true"', "", ' data-rblock="weg" aria-disabled="true"']);
  },

  "Rekordbox geoeffnet: der Hinweis nennt Aktion und Grund"() {
    const text = rbAgent => load({rbAgent, t: (k, v) => (v ? `${k}:${v.action}` : k)}, "() => rbLockText('Update')");
    same(text(false), {title: "rbplan.is_open", hint: "rbplan.locked_open:Update"});
    same(text(true), {title: "rbplan.is_agent", hint: "rbplan.locked_agent:Update"});
  },

  async "Zweites Fenster: gleiche Anzahl, anderer Inhalt wird neu geladen"() {
    let loads = 0, jobs = [{id: 1}];
    const set = [];
    const api = load({RB_PLAN: [{id: 1}], RB_PLAN_LOADED: true, RB_PLAN_REV: "1.1", RB_PLAN_BUSY: false, RB_QUEUE_BUSY: false, rbRunning: false, rbAgent: false,
      fetch: async () => { loads++; return {json: async () => ({ok: true, jobs})}; }, renderTree() {}, renderBulkBar() {},
      rbSetPlan: list => set.push(list.map(j => j.id)), set}, "() => { [rbLoadPlan]; return {adopt: rbAdoptStatus, set}; }");
    const tick = async rev => { api.adopt({running: false, agent: false, jobs: 1, rev}); await new Promise(r => setImmediate(r)); await new Promise(r => setImmediate(r)); };
    await tick("1.1");
    same(loads, 0);
    jobs = [{id: 2}];
    await tick("1.2");
    await tick("1.2");
    same([loads, api.set], [1, [[2]]]);
  },

  async "Rekordbox geoeffnet: vorgemerkte Playlist loeschen verwirft nur die Vormerkung"() {
    const rb = rbQueue({}, {running: true});
    await rb.api.duplicate("rekordbox", rb.api.nodes()[0]);
    await rb.idle();
    await rb.api.remove(rb.api.nodes().find(n => n.name === "Eins (Kopie)"));
    same([rb.api.plan(), rb.api.nodes().map(n => n.name), rb.calls.at(-1).url], [[], ["Eins", "Zwei"], "/api/rekordbox-jobs-discard"]);
  },

  async "Rekordbox-Warteschlange: gescheitertes Anlegen schreibt an keine erfundene Kennung"() {
    // Scheitert nur das Anlegen, geht nichts an eine erfundene Kennung.
    const bad = rbQueue({"/api/rekordbox-playlist-edit": () => { throw new Error("kaputt"); }, "/api/rekordbox-add-playlist": () => ({added: ["a"], skipped: [], errors: {}})});
    const first = bad.api.duplicate("rekordbox", bad.api.nodes()[0]);
    const tmp = bad.api.nodes().find(n => String(n.id).startsWith("tmp-"));
    await Promise.all([first, bad.api.drop(tmp.id, tmp.name, ["a"])]);
    await bad.idle();
    same(bad.calls.map(c => c.url), ["/api/rekordbox-playlist-edit"]);
    same(bad.seen.map(x => x[0]), ["error", "error"]);
  },

  "Einstellungen: jede Gruppe steht auf genau einer Seite"() {
    const {pages, layout, icons} = JSON.parse(load({}, () => JSON.stringify({pages: SETTINGS_PAGES, layout: SETTINGS_LAYOUT,
      icons: SETTINGS_PAGES.filter(p => !LUCIDE_ICONS[p.icon]).map(p => p.icon)})));
    // Eine Gruppe ohne Seite waere unsichtbar, bliebe aber im DOM und wuerde gespeichert.
    same([...layout].sort(), pages.flatMap(p => [...p.groups]).sort(), "Gruppen ohne oder mit zwei Seiten");
    // Gleiche Reihenfolge: innerhalb einer Seite entscheidet das DOM, bei der Suche ueber alle.
    same(layout, pages.flatMap(p => [...p.groups]), "Reihenfolge");
    const py = fs.readFileSync(path.join(UI, "..", "settings.py"), "utf8");
    const groups = [...py.matchAll(/^        "id": "(\w+)",(?:\s*"parent": "(\w+)")?/gm)];
    assert.ok(groups.length > 10, "Gruppen in settings.py nicht gefunden");
    for (const [, id, parent] of groups) if (!parent) assert.ok(layout.includes(id), id + " fehlt in SETTINGS_LAYOUT");
    same(icons, [], "Icon fehlt");
    for (const f of ["i18n/de.js", "i18n/en.js"]) for (const p of pages) for (const key of [p.nav, p.label])
      assert.ok(read(f).includes(`"${key}": `), `${f}: ${key} fehlt`);
    // Seiten einer Gruppe stehen zusammen, sonst kaeme ihre Ueberschrift doppelt.
    const navs = pages.map(p => p.nav).filter((n, i, all) => n !== all[i - 1]);
    assert.strictEqual(new Set(navs).size, navs.length);
  },
  "Einstellungen: automatisch gemessen wird nur, was eingeschaltet ist"() {
    const parts = v => load({v}, '() => autoDropParts(v, ["bpm", "key"])');
    same(parts({measure_bpm: true, measure_key: true, bpm_auto_drops: false, key_auto_drops: true}), ["key"]);
    same(parts({measure_bpm: true, measure_key: false, bpm_auto_drops: true, key_auto_drops: true}), ["bpm"]);
  },
  "Einstellungen: Sperr-Hinweis nur, wenn die Freigabe woanders liegt"() {
    const near = id => load({id, document: {getElementById: () => ({checked: false, value: "", closest: () => "rekordbox"})}},
      '() => !!settingSourceNear(settingRequirement(id), {closest: () => "rekordbox"})');
    same([near("on:rekordbox_mytags"), near("rekordbox"), near("vocals")], [true, true, false]);
    const far = load({document: {getElementById: () => ({closest: () => "stems"})}},
      '() => settingSourceNear(settingRequirement("stems"), {closest: () => "rekordbox"})');
    assert.strictEqual(far, null);
  },
  "Komplettes Backup: Plaene, fehlende Platte, Meldungen am richtigen Ort"() {
    const boxes = {fbPlans: {}, fbSets: {}, fbMove: {}};
    const part = {ok: true, size: 5};
    const plan = (id, state, more) => ({id, name: id.toUpperCase(), folder: "/Users/x/" + id, interval: "weekly", keep: 3,
      rekordbox: true, music: false, last_ok: 1e9, next_due: 2e9, due: false, last_error: null,
      target: {state, folder: "/Users/x/" + id, volume: "", free: 0, same_disk: false}, sets: [], ...more});
    const status = {job: {running: false}, moving: false, has_rekordbox: false, once: {}, plans: [
      plan("a", "ok", {sets: [{name: "s1", created: 1e9, complete: true, parts: {tracktab: part}}]}),
      plan("b", "missing", {due: true})]};
    const draw = (...args) => load({LANG: "de", boxes, status, args, esc: x => String(x), document: {getElementById: id => boxes[id]},
      t: (key, vars) => key + (vars && vars.name ? ":" + vars.name : ""), SVG: x => x},
      "function () { FB_STATUS = status; fbDraw(...args); return fbPath('/Users/x/Musik'); }");
    same(draw(), "~/Musik");
    const count = (html, act) => html.split(`data-fb="${act}"`).length - 1;
    same(["start", "edit", "add", "once"].map(a => count(boxes.fbPlans.innerHTML, a)), [1, 2, 1, 1], "Knoepfe");
    assert.ok(boxes.fbPlans.innerHTML.includes("fb.due_away") && !boxes.fbPlans.innerHTML.includes("fb.part_rekordbox"));
    assert.ok(boxes.fbSets.innerHTML.includes("fb.sets_away"));
    draw("MELDUNG", false, "a/s1");
    same([boxes.fbPlans, boxes.fbSets].map(b => b.innerHTML.includes("MELDUNG")), [false, true], "am Stand");
    draw("MELDUNG", true, "b/weg");
    assert.ok(boxes.fbPlans.innerHTML.indexOf("MELDUNG") > boxes.fbPlans.innerHTML.indexOf("fb.due_away"), "am Plan");
    status.job = {running: true, kind: "once", plan: "", set: "", phase: "music", done: 1, total: 2};
    draw();
    same(["start", "edit", "once", "cancel"].map(a => count(boxes.fbPlans.innerHTML, a)), [0, 0, 0, 1], "waehrend eines Laufs");
    // Ein gelungenes einmaliges Backup meldet nur seinen Abschluss, ein halbes nennt die Dateien.
    const result = r => load({LANG: "de", r, esc: x => String(x), t: k => k},
      "function () { return fbResultHtml({kind: 'once', plan: '', result: r}); }");
    same(result({complete: true, parts: {tracktab: part}}), ["fb.once_done", false]);
    // Ergebnisse bleiben bis OK stehen, der Verlauf nennt jeden Lauf.
    status.job = {running: false};
    status.plans[0].history = [{ts: 1, result: "cancelled"}, {ts: 1, result: "failed", code: "", message: "GRUND", times: 3}, {ts: 1, result: "complete", copied: 4, kept: 9}];
    status.plans[0].last_error = {code: "", message: "ALT", ts: 1};
    const held = steps => load({LANG: "de", boxes, status, steps, esc: x => String(x), document: {getElementById: id => boxes[id]}, t: k => k, SVG: x => x,
      LUCIDE_ICONS: {}, STRINGS: {}, fbApi: async () => ({})},
      "function () { FB_STATUS = status; FB_NOTICE = ['ERGEBNIS', true, 'a']; fbDraw(); fbDraw(); const kept = boxes.fbPlans.innerHTML; fbAction('ok'); return [kept, boxes.fbPlans.innerHTML]; }");
    const [before, after] = held();
    assert.ok(before.includes("ERGEBNIS") && before.includes('data-fb="ok"') && !after.includes("ERGEBNIS"), "bleibt bis OK");
    assert.ok(!before.includes("fb.last_error") && after.includes("fb.last_error") && after.includes('data-fb="seen"'), "alter Fehler, sobald das Ergebnis bestaetigt ist");
    for (const text of ["fb.result_cancelled", "fb.result_failed", "GRUND", "fb.times", "fb.result_complete", "fb.copied_kept"]) assert.ok(after.includes(text), text);
    status.plans[0].last_error.seen = true;
    assert.ok(!held()[1].includes("fb.last_error"), "bestaetigt");
    // Ist das Ergebnis der letzte Fehler des Plans, reicht ein OK fuer beide.
    status.plans[0].last_error = {code: "", message: "NEU", ts: 1};
    const sent = [];
    const once = load({LANG: "de", boxes, status, sent, esc: x => String(x), document: {getElementById: id => boxes[id]}, t: k => k, SVG: x => x,
      LUCIDE_ICONS: {}, STRINGS: {}, fbApi: async (url, body) => { sent.push([url, body]); return {}; }},
      "function () { FB_STATUS = status; FB_NOTICE = ['ERGEBNIS', true, 'a', 'a']; fbDraw(); fbAction('ok'); return boxes.fbPlans.innerHTML; }");
    assert.ok(!once.includes("ERGEBNIS") && !once.includes("fb.last_error"), "ein OK genuegt");
    same(sent, [["/api/fullbackup/seen", {plan: "a"}]]);
    const tell = job => load({job}, "() => fbMustTell(job)");
    same([tell({scheduled: true, error: {}, noted: "new"}), tell({scheduled: true, error: {}, noted: "known"}), tell({scheduled: true, error: {}}), tell({error: {}, noted: "new"})],
      [true, false, true, false], "Bestaetigtes meldet der Zeitplan nicht noch einmal");
    const [html, bad] = result({complete: false, parts: {music: {ok: false, code: "files", error: "x", failed: [{path: "/Users/x/kaputt.mp3", error: "e"}]}}});
    assert.ok(bad && html.includes("~/kaputt.mp3") && html.includes("fb.once_partial"));
  },
  "Tags-Dialog: Online-Suche auf oder zu, linker Rand bleibt stehen"() {
    const start = (w, stored) => load({w, stored}, "function () { return tagsLookupStart(w, stored); }");
    same([[1280, null], [1279, null], [600, null], [1920, "0"], [1100, "1"]].map(a => start(...a)), [true, false, false, false, true]);
    const key = w => load({w}, "function () { return tagsLookupKey(w); }");
    assert.ok(key(1280) !== key(1279) && key(1279) === key(700));
    // Fenster 1600: Rand bleibt bei 370. 1400: nur so weit nach links wie noetig. Zuklappen wieder ohne Sprung.
    const shift = (left, rect, w) => load({left, rect, w}, "function () { return tagsLookupShift(left, rect, w); }");
    same([shift(370, {left: 205, right: 1395}, 1600), shift(270, {left: 105, right: 1295}, 1400), shift(205, {left: 370, right: 1230}, 1600)], [165, 85, -165]);
  },
  "Jedes benutzte Symbol gibt es in ICONS"() {
    const known = new Set([...declaration("ICONS").matchAll(/^  (\w+):/gm)].map(m => m[1]));
    const used = [...SOURCE.matchAll(/(?<![\w.])ICONS\.(\w+)/g)].map(m => m[1]);
    assert.ok(known.size > 50 && used.length > 50);
    same([...new Set(used)].filter(k => !known.has(k)), []);
  },
  "Aufnehmen: Hinweis unterscheidet neue Tracks von bekannten"() {
    const notes = results => { const out = []; load({results, esc: x => String(x), failureItem: p => p,
      t: (k, v) => v && v.count ? `${k}:${v.count}` : k, note: text => out.push(text)}, "() => noteAddedToLibrary({results})"); return out; };
    const r = (known, music, more = {}) => ({path: "/a", final: "/b", status: "imported", known, music, error: "", ...more});
    same(notes([r(true, "failed")]), ["library.music_refused:1"]);
    same(notes([r(true, "added"), r(false, "added"), r(false, "unsupported")]),
      ["library.added:2library.added_in_folder:1", "library.to_music:1"]);
  },
  async "Verknuepfte Playlist: von Music.app Abgelehntes wird nur einmal angeboten"() {
    let asked = 0;
    const skipped = [];
    const fakes = {PLAYLISTS: [{id: "1", name: "P", kind: "list"}], LINK_RUNNING: new Set(), LINK_IMPORT_DECLINED: new Map(),
      DATA: [{p: "/x.mp3"}], PLAYLIST_LINKS: [], linksFor: () => ({music: {ext_id: "9"}}), t: k => k, esc: x => x, note() {},
      renderPlaylistHeader() {}, rbSessionToken: () => "", withExtBusy: (s, id, fn) => fn(), adoptLibraryRows() {}, loadPlaylistLinks: async () => {},
      askConfirmSimple: async () => { asked++; return true; },
      addToLibrary: async () => ({rows: [], results: [{path: "/x.mp3", final: "/x.mp3", music: "failed"}]}),
      linkPost: async b => { if (b.apply) skipped.push(b.skip_import); return {needs_import: ["/x.mp3"], guard: [], summary: {music: {add: 1, remove: 0}}}; }};
    const sync = load(fakes, "() => syncLinkedPlaylist");
    await sync("1", false); await sync("1", false);
    same([asked, skipped], [1, [["/x.mp3"], ["/x.mp3"]]]);
  },
  "Aufgenommene Tracks zaehlen sofort in Listen und Playlisten"() {
    const rows = [{p: "/alt.mp3", v: "OK"}];
    const run = load({DATA: rows, ROW_BY_PATH: new Map([["/alt.mp3", rows[0]]]), SMART_CACHE: new Map([["s", new Set(["/neu.mp3"])]]),
      PLAYLISTS: [{id: "s", kind: "smart"}, {id: "p", kind: "playlist"}], PLAYLIST_SETS: {p: new Set(["/alt.mp3", "/neu.mp3"])}, PLAYLIST_ITEMS: {},
      dupGroupsDirty: false, invalidateFieldValueCache() {}, applyRowUpdate() {}},
      "() => { adoptLibraryRows([{p: '/neu.mp3', v: 'UNKLAR'}]); return [playlistCount('s'), playlistCount('p')]; }");
    same(run, [1, 2]);
  },
  async "Spaltenansicht: Wurzel und feste Liste (ohne Knoten) speichern die Auswahl"() {
    const els = {}, el = id => els[id] || (els[id] = {id, style: {}, classList: {toggle() {}}, value: "", focus() {}, select() {}});
    const saved = [];
    const edit = load({document: {getElementById: el, querySelectorAll: () => []}, t: k => k, attachAutocomplete() {}, columnViewOptionsHTML: () => "", COLUMN_ASSIGN: {},
      setColumnAssign: (key, id) => saved.push([key, id]), syncColumnsForView: () => false, renderColsMenu() {}, render() {}, parseIcon: () => null},
      "() => { askPlaylistProps; isCustomColor; return editColumnAssign; }");
    for (const key of ["root:tracktab", "all"]) {
      const done = edit(key, "Alle");
      els.nameColsSelect.value = "cv_std_check";
      els.nameYes.onclick();
      await done;
    }
    const off = edit("all", "Alle"); els.nameNo.onclick(); await off;
    same(saved, [["root:tracktab", "cv_std_check"], ["all", "cv_std_check"]], "Abbrechen speichert nichts");
  },
  "Tonart-Tag mit dem Namen einer eingebauten Eigenschaft"() {
    const out = load({META: {keyTable: {"8A": ["8A", "1m", "Am"]}, keyAliases: {am: "8A"}, keyNotation: "camelot"}, t: k => k}, `() =>
      ["toString", "constructor", "__proto__", "Am", "8A"].map(k => [keyCanon(k), keyLabel(keyCanon(k)), keyNotationOf(k), keyBubble(keyCanon(k), k).slice(0, 15)])`);
    same(out, [["toString", "toString", -1, "toString"], ["constructor", "constructor", -1, "constructor"], ["__proto__", "__proto__", -1, "__proto__"],
      ["8A", "8A", 2, "<span class=\"ke"], ["8A", "8A", 0, "<span class=\"ke"]]);
  },
  "Ein Titel aus Leerzeichen haelt nichts an"() {
    const start = Date.now();
    load({baseName: p => p}, `() => {
      for (const gap of [" ", ". ", "\\t ", "- ", "128 "]) {
        const x = "a feat. b" + gap.repeat(60000) + "c 100 - 128", r = {t: x, a: x, p: x};
        dupTitleKey(x); dupArtistSet(x, x); dupMainArtistKey(x); searchQuery(r); stripTitleTempo(x); titleTempoInfo(r);
      }
    }`);
    assert.ok(Date.now() - start < 3000, `${Date.now() - start} ms`);
    same(load({baseName: p => p}, `() => [stripTitleTempo("A (100 - 128 BPM)"), titleTempoInfo({t: "A 100-128 Transition", p: "/a.mp3"}).seq, dupTitleKey("Latch  [feat. Sam Smith]")]`),
      [{text: "A", seqs: [[100, 128]]}, [100, 128], "latch"]);
  },
  "Farben und Breiten aus einem fremden Backup bleiben Werte"() {
    same(load({DEFAULT_COL_WIDTHS: {t: 200}}, `() => [plColor("red;}</style>"), plColorBg("fl2"), plOnColor('x"'), plColor("#12ab34"), rgbCss([1, "2);x", 3]),
      widthOf({t: "9px\\"><b>"}, "t"), widthOf({t: 120}, "t"), widthOf({t: NaN}, "t")]`),
    ["var(--fl1)", "var(--fl2-bg)", "var(--fl1-on, #fff)", "#12ab34", "rgb(1,0,3)", 200, 120, 200]);
  },
  "Keine Inline-Handler im Markup (report._script_policy)"() {
    for (const f of ["index.html", "app.js", "dj.js", "generator.js", "replace.js", "backup.js", "rbsmart.js", "rating.js"]) {
      const m = /<[a-z][^<>`]*\son[a-z]+\s*=\s*["'$]/i.exec(read(f));
      assert.ok(!m, `${f}: ${m && m[0]}`);
    }
  },
};

(async () => {
  let failed = 0;
  for (const [name, fn] of Object.entries(tests)) {
    try { await fn(); console.log("ok   " + name); } catch (e) { failed++; console.log("FEHLER " + name + "\n" + (e.stack || e)); }
  }
  process.exit(failed ? 1 : 0);
})();
