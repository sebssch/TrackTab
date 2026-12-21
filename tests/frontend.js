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

let failed = 0;
for (const [name, fn] of Object.entries(tests)) {
  try { fn(); console.log("ok   " + name); } catch (e) { failed++; console.log("FEHLER " + name + "\n" + (e.stack || e)); }
}
process.exit(failed ? 1 : 0);
