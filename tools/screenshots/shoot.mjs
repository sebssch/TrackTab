// Nimmt die Screenshots der Doku auf: steuert ein Chrome ohne Fenster ueber CDP (Node >= 22, keine Pakete).
//   node tools/screenshots/shoot.mjs              alle Szenen aus scenes.mjs
//   node tools/screenshots/shoot.mjs 005 013      nur Szenen, deren Name so beginnt
//   node tools/screenshots/shoot.mjs --eval "js"  Ausdruck in der Seite auswerten (zum Bauen neuer Szenen)
// --out <ordner> legt die Bilder woanders ab (Standard: docs/).
// --lang en nimmt die englische Oberflaeche auf (Standard dann: docs/en/, fuer die englische README).
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import scenes from './scenes.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const DEMO = '/Users/Shared/TrackTabDemo';
const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
// Ganze Ansichten breiter (sonst brechen Sammelleiste und Spalten um), Ausschnitte schaerfer.
const FULL = { width: 1680, height: 1000, scale: 1.25 }, PART = { width: 1440, height: 900, scale: 1.5 };
const view = s => ({ ...(s.clip ? PART : FULL), ...(s.height ? { height: s.height } : {}) });

const args = process.argv.slice(2);
const take = flag => { const i = args.indexOf(flag); return i < 0 ? null : args.splice(i, 2)[1]; };
const lang = take('--lang') || 'de';
const outDir = path.resolve(take('--out') || path.join(ROOT, 'docs', lang === 'de' ? '' : lang));
const expr = take('--eval');
const sleep = ms => new Promise(r => setTimeout(r, ms));

const profile = mkdtempSync(path.join(tmpdir(), 'tt-shot-'));
const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
  '--hide-scrollbars', '--autoplay-policy=no-user-gesture-required', '--mute-audio', '--lang=de-DE', 'about:blank'],
  { stdio: 'ignore' });

async function connect() {
  const portFile = path.join(profile, 'DevToolsActivePort');
  for (let i = 0; i < 100 && !existsSync(portFile); i++) await sleep(100);
  await sleep(200);
  const port = readFileSync(portFile, 'utf8').split('\n')[0];
  const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
  const ws = new WebSocket(pages.find(p => p.type === 'page').webSocketDebuggerUrl);
  await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = no; });
  let id = 0;
  const waiting = new Map(), errors = [];
  ws.onmessage = e => {
    const msg = JSON.parse(e.data);
    if (msg.id) { waiting.get(msg.id)?.(msg); waiting.delete(msg.id); }
    else if (msg.method === 'Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.exception?.description);
  };
  const send = (method, params = {}) => new Promise((ok, no) => {
    waiting.set(++id, m => m.error ? no(new Error(`${method}: ${m.error.message}`)) : ok(m.result));
    ws.send(JSON.stringify({ id, method, params }));
  });
  return { send, errors, close: () => ws.close() };
}

async function freshUrl() {
  writeFileSync(`${DEMO}/url.request`, '');
  for (let i = 0; i < 50 && existsSync(`${DEMO}/url.request`); i++) await sleep(100);
  await sleep(150);
  return readFileSync(`${DEMO}/url.txt`, 'utf8');
}

try {
  const cdp = await connect();
  const { send } = cdp;
  const evaluate = async js => {
    const r = await send('Runtime.evaluate', { expression: js, awaitPromise: true, returnByValue: true, userGesture: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  await send('Page.enable');
  await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: FULL.width, height: FULL.height, deviceScaleFactor: FULL.scale, mobile: false });
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }, { name: 'prefers-reduced-motion', value: 'reduce' }] });
  if (lang !== 'de') await send('Page.addScriptToEvaluateOnNewDocument', { source:
    `Object.defineProperty(navigator, 'language', { get: () => ${JSON.stringify(lang)} });` });
  await send('Page.navigate', { url: await freshUrl() });
  await sleep(2500);                                   // setzt das Zugriffs-Cookie
  const home = await evaluate('location.origin + location.pathname');

  // Nie eine fremde Instanz fotografieren oder bedienen (echte Bibliothek!).
  const demoOnly = await evaluate(`typeof DATA !== 'undefined' && DATA.length > 0 && DATA.every(r => r.p.startsWith(${JSON.stringify(DEMO)}))`);
  if (!demoOnly) throw new Error(`Abbruch: ${home} ist nicht die Demo-Instanz (run_demo.py starten).`);

  const load = async () => {
    await evaluate('localStorage.clear(); sessionStorage.clear()');
    await send('Page.navigate', { url: home });
    await sleep(2200);
    // Namen der Demo-Playlisten (make_demo.py) sind deutsch.
    if (lang !== 'de') await evaluate(`(() => { const en = { 'demo-fav': 'Favourites', 'demo-smart': 'New in 6 months' };
      PLAYLISTS.forEach(n => { if (en[n.id]) n.name = en[n.id]; }); renderTree(); })()`);
  };

  if (expr) {
    await load();
    console.log(JSON.stringify(await evaluate(expr), null, 1), cdp.errors);
  } else {
    mkdirSync(outDir, { recursive: true });
    let failed = 0;
    // Gesperrte Seite zuletzt: dafuer wird das Zugriffs-Cookie geloescht.
    const wanted = scenes.filter(s => s.prepare || !args.length || args.some(a => s.name.startsWith(a)));
    for (const s of wanted.sort((a, b) => !!a.locked - !!b.locked)) {
      try {
        await send('Emulation.setDeviceMetricsOverride', { width: view(s).width, height: view(s).height, deviceScaleFactor: view(s).scale, mobile: false });
        if (s.locked) await send('Network.clearBrowserCookies');
        await load();
        if (s.run) await evaluate(`(async () => { const wait = ms => new Promise(r => setTimeout(r, ms));
          const $ = q => document.querySelector(q); ${s.run} })()`);
        await sleep(s.wait ?? 900);
        if (s.prepare) { console.log('vor ', s.name); continue; }
        // Versionsnummer aus den Fusszeilen nehmen, damit die Bilder nicht an ihr altern.
        await evaluate(`document.querySelectorAll('#settingsFoot > div, .appfoot').forEach(el => el.childNodes.forEach(n => {
          if (n.nodeType === 3) n.textContent = n.textContent.replace(/ v?\\d+\\.\\d+\\.\\d+/, ''); }))`);
        const shot = { format: 'png' };
        if (s.clip) {
          // Nur das Fenster bzw. der Ausschnitt: Hintergrund ausblenden, Rand lassen.
          await evaluate(`(() => { const el = document.querySelector(${JSON.stringify(s.clip)}); if (!el) return;
            let top = el; while (top.parentElement && top.parentElement !== document.body) top = top.parentElement;
            const css = document.createElement('style'); top.dataset.shot = '1';
            css.textContent = 'body > :not([data-shot]) { visibility: hidden !important } body > [data-shot].overlay { background: transparent !important; backdrop-filter: none !important }';
            document.head.append(css); })()`);
          await sleep(200);
          const box = await evaluate(`(() => { const el = document.querySelector(${JSON.stringify(s.clip)});
            if (!el) return null; const r = el.getBoundingClientRect();
            return { x: r.x, y: r.y, width: r.width, height: r.height }; })()`);
          if (!box || !box.width) throw new Error(`Ausschnitt fehlt: ${s.clip}`);
          const pad = s.pad ?? 16, x = Math.max(0, box.x - pad), y = Math.max(0, box.y - pad);
          shot.clip = { x, y, width: Math.min(view(s).width - x, box.width + 2 * pad), height: Math.min(view(s).height - y, box.height + 2 * pad), scale: 1 };
        }
        const { data } = await send('Page.captureScreenshot', shot);
        const file = path.join(outDir, `${s.name}.png`);
        mkdirSync(path.dirname(file), { recursive: true });
        writeFileSync(file, Buffer.from(data, 'base64'));
        console.log('ok  ', s.name);
      } catch (e) {
        failed++;
        console.log('FEHL', s.name, String(e.message).split('\n')[0]);
      }
    }
    if (cdp.errors.length) console.log('Fehler in der Seite:', [...new Set(cdp.errors)].slice(0, 5));
    process.exitCode = failed ? 1 : 0;
  }
  cdp.close();
} finally {
  chrome.kill();
  await sleep(300);
  rmSync(profile, { recursive: true, force: true });
}
