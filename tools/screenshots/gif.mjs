// Nimmt das GIF am Anfang der README auf: Startbildschirm, Track oeffnen, Auto Cue, Sprung zum Drop.
//   node tools/screenshots/gif.mjs                 beide Sprachen nach docs/
//   node tools/screenshots/gif.mjs en --out <ordner>
// Startet und beendet die Demo-Instanz selbst (Port muss frei sein, Demo muss angelegt sein) und
// setzt ihre Datenbank vor jeder Sprache und am Ende zurueck: der Track darf noch kein Beatgrid haben.
import { spawn, spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import net from 'node:net';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '../..');
const DEMO = '/Users/Shared/TrackTabDemo', DB = `${DEMO}/data/data/quality.db`, PORT = 8797;
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const PYTHON = path.join(ROOT, '.venv/bin/python');
const W = 1440, H = 860;                               // auch in gif_compose.py (Zoom)
const ARTIST = 'Sunday Voltage', TRACK = 'Gravity Drive';

const args = process.argv.slice(2);
const at = args.indexOf('--out');
const outDir = path.resolve(at < 0 ? path.join(ROOT, 'docs') : args.splice(at, 2)[1]);
const langs = args.length ? args : ['de', 'en'];
const sleep = ms => new Promise(r => setTimeout(r, ms));
const portOpen = () => new Promise(ok => {
  const s = net.connect(PORT, '127.0.0.1', () => { s.destroy(); ok(true); });
  s.on('error', () => ok(false));
});
const until = async (what, test, ms = 15000) => {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(100)) if (await test()) return;
  throw new Error(`Zeit abgelaufen: ${what}`);
};

// Laeuft in der Seite: Mauszeiger, Klick-Kreis, Meldungen in den Zoom-Ausschnitt ruecken. Die Demo hat
// kein trainiertes Modell: Beatgrid und Phrasen misst der Server wirklich, die Cues liegen auf den Phrasen.
function prepare() {
  AUTOCUE_AVAILABLE = true;
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const css = document.createElement('style');
  css.textContent = '#toasts { left:372px !important; bottom:92px !important }';
  document.head.append(css);
  const cur = document.createElement('div');
  cur.style.cssText = 'position:fixed;left:0;top:0;z-index:999999;pointer-events:none;transform:translate(700px,560px);transition:transform .55s cubic-bezier(.4,0,.2,1)';
  cur.innerHTML = '<svg width="26" height="30" viewBox="0 0 26 30"><path d="M3 2l0 21 5.5-5 3.6 8.3 3.8-1.7-3.6-8.1 7.4-.4z" fill="#111" stroke="#fff" stroke-width="1.8"/></svg>';
  document.body.append(cur);
  window.gifPoint = async (el, fx = 0.5) => {
    const r = el.getBoundingClientRect(), x = r.x + r.width * fx, y = r.y + r.height / 2;
    cur.style.transform = `translate(${x - 3}px,${y - 2}px)`;
    await wait(650);
    const dot = document.createElement('div');
    dot.style.cssText = `position:fixed;z-index:999998;pointer-events:none;width:36px;height:36px;border-radius:50%;background:rgba(37,99,235,.35);left:${x - 18}px;top:${y - 18}px`;
    document.body.append(dot);
    dot.animate([{ transform: 'scale(.2)', opacity: 1 }, { transform: 'scale(1.3)', opacity: 0 }], { duration: 450 }).onfinish = () => dot.remove();
    await wait(90);
  };
  const real = window.fetch;
  window.fetch = async (url, opt) => {
    if (String(url).split('?')[0] !== '/api/autocue') return real(url, opt);
    const file = DJ.path;
    await real('/api/phrases', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: file, what: 'both', apply: true }) });
    const data = await (await real('/api/dj-track?path=' + encodeURIComponent(file))).json();
    const found = data.phrases.items || [];
    if (found.length < 5) return new Response(JSON.stringify({ ok: false, error: 'zu wenige Phrasen' }));
    const cues = [['Intro', 0, [40, 226, 20]], ['Break 1', 1, [48, 90, 255]], ['Drop 1', 2, [230, 40, 40]],
      ['Break 2', 4, [255, 160, 0]], ['Outro', found.length - 1, [180, 50, 255]]];
    return new Response(JSON.stringify({ ok: true, status: 'done', measured: true,
      cues: cues.map(([name, i, color], n) => ({ kind: 'hot', slot: n + 1, position_s: found[i].start, name, color })) }));
  };
}

async function record(lang, dir) {
  const profile = mkdtempSync(path.join(tmpdir(), 'tt-gif-'));
  const chrome = spawn(CHROME, ['--headless=new', '--no-first-run', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
    '--hide-scrollbars', '--autoplay-policy=no-user-gesture-required', '--mute-audio', 'about:blank'], { stdio: 'ignore' });
  try {
    const portFile = path.join(profile, 'DevToolsActivePort');
    await until('Chrome', () => existsSync(portFile));
    await sleep(200);
    const port = readFileSync(portFile, 'utf8').split('\n')[0];
    const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const ws = new WebSocket(pages.find(p => p.type === 'page').webSocketDebuggerUrl);
    await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = no; });
    let id = 0, recording = false;
    const waiting = new Map(), frames = [], marks = {};
    const send = (method, params = {}) => new Promise((ok, no) => {
      waiting.set(++id, m => m.error ? no(new Error(`${method}: ${m.error.message}`)) : ok(m.result));
      ws.send(JSON.stringify({ id, method, params }));
    });
    ws.onmessage = e => {
      const msg = JSON.parse(e.data);
      if (msg.id) { waiting.get(msg.id)?.(msg); waiting.delete(msg.id); return; }
      if (msg.method !== 'Page.screencastFrame') return;
      ws.send(JSON.stringify({ id: ++id, method: 'Page.screencastFrameAck', params: { sessionId: msg.params.sessionId } }));
      if (!recording) return;
      const name = `${String(frames.length).padStart(5, '0')}.jpg`;
      writeFileSync(path.join(dir, name), Buffer.from(msg.params.data, 'base64'));
      frames.push([name, msg.params.metadata.timestamp]);
    };
    const evaluate = async js => {
      const r = await send('Runtime.evaluate', { expression: js, awaitPromise: true, returnByValue: true, userGesture: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result.value;
    };
    const page = js => evaluate(`(async () => { const wait = ms => new Promise(r => setTimeout(r, ms));
      const $ = q => document.querySelector(q); ${js} })()`);
    const mark = name => { marks[name] = Date.now() / 1000; };

    await send('Page.enable');
    await send('Runtime.enable');
    await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: 1, mobile: false });
    await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }] });
    await send('Page.addScriptToEvaluateOnNewDocument', { source:
      `Object.defineProperty(navigator, 'language', { get: () => ${JSON.stringify(lang === 'de' ? 'de-DE' : 'en-US')} });` });
    writeFileSync(`${DEMO}/url.request`, '');
    await until('Adresse der Demo', () => !existsSync(`${DEMO}/url.request`));
    await sleep(200);
    await send('Page.navigate', { url: readFileSync(`${DEMO}/url.txt`, 'utf8') });
    await sleep(3500);

    // Nie eine fremde Instanz aufnehmen oder bedienen (echte Bibliothek!).
    if (!await evaluate(`typeof DATA !== 'undefined' && DATA.length > 0 && DATA.every(r => r.p.startsWith(${JSON.stringify(DEMO)}))`))
      throw new Error('Abbruch: das ist nicht die Demo-Instanz.');
    const home = await evaluate('location.origin + location.pathname');
    await page(`$('[data-layout=dj]').click(); await wait(1200); sessionStorage.clear();`);

    // Ab hier mit Startbildschirm; die Liste wird darunter schon gefiltert.
    await send('Page.startScreencast', { format: 'jpeg', quality: 95, everyNthFrame: 2 });
    recording = true;
    mark('start');
    await send('Page.navigate', { url: home });
    let filtered = false;
    await until('Startbildschirm', async () => {
      filtered ||= await evaluate(`(() => { if (typeof DATA === 'undefined' || !document.querySelector('#tb tr.row')) return false;
        const q = document.querySelector('#q'); q.value = ${JSON.stringify(ARTIST)}; q.dispatchEvent(new Event('input', { bubbles: true }));
        setTimeout(() => { q.blur(); document.querySelectorAll('.ac-list').forEach(e => e.style.display = 'none'); }, 700); return true; })()`).catch(() => false);
      return filtered && await evaluate(`!document.getElementById('bootSplash')`).catch(() => false);
    });
    mark('list');
    await evaluate(`(${prepare})()`);
    mark('open');
    await page(`await wait(500); const row = [...document.querySelectorAll('#tb tr.row')].find(t => t.textContent.includes(${JSON.stringify(TRACK)}));
      await gifPoint(row.querySelector('td:nth-child(3)'), 0.4); onRowClick(row); await wait(1500);
      if (DJ.segs.length || DJ.cues.length) throw new Error('Track ist schon analysiert, Demo neu anlegen (make_demo.py).');`);
    mark('autocue');
    await page(`const b = [...document.querySelectorAll('#tb [data-dj=autocue]')].find(x => x.offsetParent); await gifPoint(b); b.click();
      for (let i = 0; i < 100 && !DJ.cues.length; i++) await wait(100);
      if (!DJ.cues.length) throw new Error('Auto Cue hat keine Cues gesetzt.'); await wait(1500);`);
    mark('play');
    await page(`await gifPoint(document.querySelectorAll('#tb .dj-pad')[2]); djSeek(DJ, DJ.cues.filter(c => c.kind === 'hot')[2].position_s);
      await wait(300); $('#tb [data-act=toggle]').click(); await wait(3400);`);
    mark('end');
    recording = false;
    ws.close();
    writeFileSync(path.join(dir, 'meta.json'), JSON.stringify({ frames, marks }));
  } finally {
    chrome.kill();
    await sleep(300);
    rmSync(profile, { recursive: true, force: true });
  }
}

const work = mkdtempSync(path.join(tmpdir(), 'tt-gif-work-'));
const resetDb = () => {
  for (const ext of ['-wal', '-shm']) rmSync(DB + ext, { force: true });
  copyFileSync(path.join(work, 'quality.db'), DB);
};
if (await portOpen()) throw new Error(`Port ${PORT} ist belegt: laufende Demo-Instanz zuerst beenden.`);
if (!existsSync(DB)) throw new Error('Demo fehlt: zuerst make_demo.py.');
if (existsSync(`${DB}-wal`)) throw new Error('Demo wurde nicht sauber beendet: run_demo.py einmal starten und beenden.');
copyFileSync(DB, path.join(work, 'quality.db'));
try {
  for (const lang of langs) {
    const dir = path.join(work, lang);
    mkdirSync(dir);
    const server = spawn(PYTHON, [path.join(HERE, 'run_demo.py')], { cwd: ROOT, stdio: 'ignore' });
    try {
      await until('Demo-Server', portOpen);
      await sleep(800);
      await record(lang, dir);
    } finally {
      server.kill();
      await until('Ende des Demo-Servers', async () => !await portOpen());
      await sleep(300);
      resetDb();
    }
    mkdirSync(outDir, { recursive: true });
    const file = path.join(outDir, `tracktab-auto-cue.${lang}.gif`);
    const done = spawnSync(PYTHON, [path.join(HERE, 'gif_compose.py'), dir, file], { stdio: 'inherit' });
    if (done.status !== 0) throw new Error('gif_compose.py fehlgeschlagen');
  }
} finally {
  rmSync(work, { recursive: true, force: true });
}
