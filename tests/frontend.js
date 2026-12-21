// Pruefungen fuer die Oberflaeche, laufen in node (tests/test_frontend.py).
// Die Funktionen kommen aus den echten Dateien: load() schneidet benannte
// Deklarationen der obersten Ebene heraus und holt nach, was sie brauchen.
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const UI = path.join(__dirname, "..", "app", "webui");
const read = f => fs.readFileSync(path.join(UI, f), "utf8");
const SOURCE = ["i18n/de.js", "i18n/en.js", "lucide-icons.js", "app.js", "replace.js"].map(read).join("\n");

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
