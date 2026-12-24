// Pruefungen fuer die Oberflaeche, laufen in node (tests/test_frontend.py).
// Die Funktionen kommen aus den echten Dateien: load() schneidet benannte
// Deklarationen der obersten Ebene heraus und holt nach, was sie brauchen.
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const UI = path.join(__dirname, "..", "app", "webui");
const read = f => fs.readFileSync(path.join(UI, f), "utf8");
const SOURCE = ["i18n/de.js", "i18n/en.js", "lucide-icons.js", "app.js", "replace.js", "dj.js"].map(read).join("\n");

function declaration(name) {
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

const PHRASE_CARRY_NAMES = `djTouched, djRebuildBeats, djCarryPhrases, djCarryTempo, djPhrasesStay, djPhraseKey, djSnapPhrases, djPhrasesFollow, djPhrasesStale, djTempoNow, djTempoMoved, djTempoSig, djSameTempo,
      djNearestBeat, djLowerBeat, djIsRamp, djRampTimes, djRampBpms, djRampAnchors, djRampPeriods, djRampOctaves, djRampFrom, djGridStartTolerance, djMainBpm,
      djRenumberPhrases, djPhraseIsHigh, djPhraseCategory, djRenumberFrom, djSegBeats`;

const tests = {
  async "Dateien oeffnen: Zeilen erscheinen waehrend des Laufs, Abbrechen beendet ihn"() {
    // Jede Messung dauert eine Sekunde; `at(n)` laeuft, waehrend Datei n gemessen wird.
    const run = async (count, at = () => {}) => {
      let now = 0;
      const ctl = {drops: [], detail: null, drawn: [], asked: [], done: null, cancel: null, auto: []};
      const fakes = {console, ctl, drops: ctl.drops, BPMKEY_AUTO: true, BPMKEY_AVAILABLE: true, GENREMOOD_AUTO: false,
        GENREMOOD_AVAILABLE: false, t: (k, v) => k + (v ? JSON.stringify(v) : ""), setDropsVisible() {},
        performance: {now: () => now}, document: {querySelector: s => (s.includes("detail") ? ctl.detail : null)},
        renderDrops: () => { ctl.detail = null; ctl.drawn.push(ctl.drops.map(r => r.p)); },
        fromServerRow: row => ({p: row.path}), analyseBpmKey: async rows => { ctl.auto.push(rows.map(r => r.p)); },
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
    same(c.auto, [["f1", "f2", "f4", "f5", "f6"]]);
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

  "Keine Inline-Handler im Markup (report._script_policy)"() {
    for (const f of ["index.html", "app.js", "dj.js", "generator.js", "replace.js"]) {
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
