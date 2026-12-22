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

const tests = {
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
          sent.push([b.t1, b.beats, b.double > 0]);
          return new Promise(done => answers.push(() => done({ok: true, json: async () => (
            {ok: true, count: b.double || b.beats, beats: [[1, b.t0 + 0.4, 1]], supports: []})})));
        }};
      const step = async () => { answers.shift()(); await new Promise(setImmediate); await new Promise(setImmediate); };
      const fit = "[djRampFit, djRampSig, djRampAnchors, djAnchorManual, djIsRamp, djRampOctaves, djRampDefaultBeats, djRampBeatRest, djRampBeatLimits];";
      load(fakes, `() => { ${fit} djRampFit(ed, 1, true, true); }`);
      change(ed, () => load(fakes, `() => { ${fit} djRampFit(ed, 1, true, true); }`));
      while (answers.length) await step();
      return {sent, ramp: ed.segs[1].ramp, busy: ed.rampFitBusy};
    };
    let got = await run((ed, again) => { ed.segs[2].t = 85.6565; again(); });
    same(got.sent, [[85, 44, true], [85.6565, 44, true]]);
    same([got.ramp.beats, got.ramp.octave, got.busy], [64, true, false], "die Wahl der Schlagzahl kommt an");
    // Danach rueckgaengig gemacht: der vorgemerkte Aufruf gilt nicht mehr.
    got = await run((ed, again) => { ed.segs[2].t = 85.6565; again(); ed.segs[2].t = 84; });
    same([got.sent.length, got.ramp.beats], [1, 44]);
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
      ["Hot B, Hot C weggelassen: Drop 2 zu unsicher (15 %, nötig 18 %)."]);
    same(lines([{code: "loop_short", role: "memory_2", slot: null, name: "Drop", wanted: 64, beats: 32}]),
      ["Memory „Drop“: Loop auf 32 statt 64 Schläge gekürzt."]);
    for (const code of ["missing", "tail", "outside", "same_spot", "budget", "zone", "loop_none", "only_intro"]) {
      assert.ok(!/undefined|\{/.test(lines([{code, role: "drop1", slot: null, name: "X"}])[0]), code);
    }
  },

  async "DJ-Vorschau: nichts geht verloren, nichts uebernimmt sich selbst"() {
    const cue = sec => ({kind: "hot", slot: 1, name: "", position_s: sec, loop_s: null, color: [1, 2, 3]});
    // save: Antwort auf /api/dj-track, autocue: Antwort (oder Funktion) auf /api/autocue
    const editor = opts => {
      const sent = [], toasts = [], none = () => {};
      const ed = {path: "/a", segs: [], phrases: [], cues: [cue(1)], undo: [], redo: [], dirty: new Set(),
        edited: {}, locks: {}, preview: null, autocue: {cues: [cue(9)]}, audio: {close: none}, r: {}};
      const fakes = {ed, opts, sent, DJ_NEXT_ID: 0, setTimeout: () => 0, clearTimeout: none, clearInterval: none,
        AUTOCUE_PROPOSALS: new Map([["/a", {path: "/a", hot: 1, memory: 0}]]), DJ: ed, state: {layout: "dj"},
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
        djDropAutoCue, autocueDiscard]`;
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
