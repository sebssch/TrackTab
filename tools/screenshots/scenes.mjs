// Eine Szene je Bild: name = Dateiname unter docs/, run = JS in der Seite (await,
// wait(ms) und $(selektor) stehen bereit), clip = nur dieses Fenster aufnehmen,
// height = Fensterhoehe (Standard 900). prepare: true = Vorbereitung ohne Bild, laeuft immer.
const layout = l => `$('[data-layout=${l}]').click(); await wait(600);`;
const box = id => ({ clip: `#${id} > :first-child` });
const view = id => `selectView('${id}'); await wait(900);`;
const rows = `[...document.querySelectorAll('#tb tr.row')]`;
// Zeile eines Tracks per Titel (deterministisch, unabhaengig von der Sortierung).
const rec = title => `DATA.find(r => r.p.includes(${JSON.stringify(title)}))`;
const find = title => `{ const i = $('#q'); i.value = ${JSON.stringify(title)}; i.dispatchEvent(new Event('input', { bubbles: true })); await wait(900); i.blur(); document.querySelectorAll('.ac-list').forEach(e => e.style.display = 'none'); }`;
const dj = `${layout('dj')} ${find('Crossfade')} onRowClick(${rows}[0]); await wait(3500);`;
const open = `onRowClick(${rows}[0]); await wait(1800);`;
const check = n => `${rows}.slice(0, ${n}).forEach(tr => tr.querySelector('.selchk').click()); await wait(400);`;
const settings = page => `await openSettings(); await wait(800); showSettingsPage('${page}'); await wait(600);`;
const TRACK = 'Crossfade City';

// Antwort eines Endpunkts in der Seite nachstellen (Music.app/Rekordbox gibt es in der Demo nicht).
const mock = (route, fn) => `{ const real = window.fetch; window.fetch = async (u, o) => {
  if (String(u).split('?')[0] !== '${route}') return real(u, o);
  const fn = ${fn}; return new Response(JSON.stringify(await fn(() => real(u, o).then(r => r.json()), String(u)))); }; }`;
const musicLists = mock('/api/music-playlists', `() => ({ ok: true, playlists: [
  { id: 'A', parent: '', kind: 'folder', count: 0, name: 'Events', seq: 0 },
  { id: 'B', parent: 'A', kind: 'playlist', count: 12, name: 'Summer Vibes', seq: 1 },
  { id: 'C', parent: 'A', kind: 'playlist', count: 9, name: 'Closing Set', seq: 2 },
  { id: 'D', parent: '', kind: 'smart', count: 31, name: 'Zuletzt gespielt', seq: 3 }] })`);
const musicTracks = mock('/api/music-playlist', `() => ({ ok: true, tracks: DATA.slice(4, 16).map((r, i) =>
  i % 4 === 2 ? { path: '', artist: 'Lumen & Vale', title: 'Cloud Atlas ' + (i + 1) } : { path: r.p, artist: r.a, title: r.t }) })`);
const rbStats = mock('/api/stats', `async real => { const d = await real(); const top = DATA.slice(0, 10).map((r, i) =>
  ({ path: r.p, artist: r.a, title: r.t, has_cover: 1, plays: 14 - i }));
  const walk = o => { if (o && typeof o === 'object') { if ('rekordbox_top_tracks' in o) { o.rekordbox_top_tracks = top;
    o.rekordbox_top_artists = top.slice(0, 6).map(t => ({ artist: t.artist, plays: t.plays * 3 }));
    o.rekordbox_top_genres = ['House', 'Tech House', 'Trance'].map((g, i) => ({ genre: g, plays: 40 - i * 9 })); }
    Object.values(o).forEach(walk); } }; walk(d); return d; }`);

export default [
  { name: 'vorbereiten-spalten', prepare: true, run: `
      const show = { edit: ['v','co','kb','cv','ta','bp','ky','ge'], player: ['cv','ta','al','ge','yr','du','da'] };
      for (const l of ['edit', 'player']) {
        $('[data-layout=' + l + ']').click(); await wait(600);
        const v = activeColumnView(); if (!v) continue;
        v.order = show[l]; v.hidden = OPTIONAL_COLUMNS.map(c => c.key).filter(k => !show[l].includes(k)); v.widths = {};
        postColumnView(v); await wait(800);
      }
      const d = COLUMN_VIEWS.find(x => x.id === 'cv_std_drop');
      d.order = ['v', 'co', 'kb', 'cv', 'ta', 'du', 'bp', 'ky']; d.widths = {};
      d.hidden = OPTIONAL_COLUMNS.map(c => c.key).filter(k => !d.order.includes(k));
      postColumnView(d); await wait(800);` },
  { name: 'vorbereiten-dj', prepare: true, run: `${dj}
      const b = $('[data-dj=analyseall]');
      if (b && !DJ.segs.length) { b.click(); await wait(3000);
        for (let i = 0; i < 180 && DJ_ANALYSE; i++) await wait(1000); await wait(4000); }
      if (!DJ.cues.length) for (const [slot, part] of [[1, 0.12], [2, 0.34], [3, 0.62], [4, 0.82]]) {
        djSeek(DJ, DJ.dur * part); djAddHot(DJ, slot); await wait(500); }
      await wait(2500);` },

  // ── Ansichten ──
  { name: '001-player-view', run: layout('player') },
  { name: '002-bearbeiten-view' },
  { name: '004-mehrfach-bearbeiten', run: check(2) },
  { name: '005-waveform', run: open, wait: 3000 },
  { name: '012-warteschlange', run: `${layout('player')} $('#tb [data-play]').click(); await wait(2500); $('#pbarQueueBtn').click(); await wait(800);`, ...box('queuePopup'), clip: '#queuePopup' },
  { name: '014-duplikate', run: view('duplicates') },
  { name: '016-2-erweiterte-suche', run: `$('#btnAdvSearch').click();` },
  { name: '016-suchparameter', run: `$('#btnSearchHelp').click();`, ...box('searchHelpOverlay'), height: 1400 },
  { name: '021-playlisten-baum', run: `$('#tree [data-rootmenu]').click();` },
  { name: '022-spalten-anbpassen', run: `$('#btnCols').click();`, clip: '#colsMenu' },
  { name: '023-merklisten-feature', run: check(1) },
  { name: '026-auffaeligkeiten', run: view('tag_issues') },
  { name: '027-genre', run: view('grp:genre') },
  { name: '028-album-clean-up-vorschlaege', run: `${view('grp:album')} [...document.querySelectorAll('button')].find(b => b.textContent.trim().startsWith('Vorschläge'))?.click(); await wait(900);` },
  { name: '030-dj-ansicht-ramp', height: 1100, run: `${dj} djSeek(DJ, DJ.dur * 0.36); djSide: $('[data-dj=mode][data-mode=grid]')?.click(); await wait(1500);` },
  { name: '031-dj-ansicht', height: 1100, run: `${dj} djSeek(DJ, DJ.dur * 0.3); $('[data-dj=mode][data-mode=phrases]')?.click(); await wait(1500);` },
  { name: '036-playlist-builder', run: `${view('gen:demo-gen')} $('.gentools button').click(); await wait(2500); window.scrollTo(0, 0);`, height: 1000 },
  { name: '037-playlist-builder-output', run: `${view('gen:demo-gen')} $('.gentools button').click(); await wait(9000); $('.gentools').scrollIntoView(); window.scrollBy(0, -260); await wait(1200);`, height: 1100 },

  // ── Fenster ──
  { name: '006-metadaten-edit', run: `${mock('/api/lookup', `() => ({ ok: true, results: [
        ['iTunes', 'Transitions', 'House', 2026], ['Deezer', 'Transitions EP', 'House', 2026], ['MusicBrainz', 'Night Drive', 'Electronic', 2025]]
        .map(([source, album, genre, year], i) => ({ source, album, genre, year, artist: 'Sunday Voltage', title: 'Crossfade City', label: i === 1 ? 'Harbor Records' : '', bpm: 0, cover: '' })) })`)}
      const r = ${rec(TRACK)}; r.rt = 4; openTagsPopup(r); await wait(1200);
      [...document.querySelectorAll('#tagsOverlay button')].find(b => b.textContent.trim() === 'Suchen')?.click(); await wait(900);`, ...box('tagsOverlay'), height: 1100, wait: 1500 },
  { name: '007-playlist-smart-regeln', run: `openRulesDialog(PLAYLISTS.find(n => n.id === 'demo-smart'));`, ...box('rulesOverlay') },
  { name: '008-scan-bibliothek', run: `openScanDialog('update'); await wait(1200);`, ...box('scanOptionsOverlay') },
  { name: '011-konverter', run: `openConvertPopup([${rec('.aiff')}]);`, ...box('convertOverlay') },
  { name: '013-statistik', run: `$('#btnStats').click(); await wait(2000);`, ...box('statsOverlay'), height: 1400 },
  { name: '013-1-statistik-bib', run: `$('#btnStats').click(); await wait(1500); $('#statsTabs [data-tab=library]').click(); await wait(1200);`, ...box('statsOverlay'), height: 1400 },
  { name: '015-neue-plalist', run: `createPlaylistNode('playlist');`, ...box('nameOverlay'), height: 1000 },
  { name: '018-bitrate-korrigieren', run: `openFixPopup(DATA.find(r => r.p.includes('Ocean Lights')) || DATA.find(r => r.v === 'FAKE'));`, ...box('fixOverlay') },
  { name: '042-pruefliste-spectrum', run: `openSpectrogram(DATA.find(r => r.v === 'FAKE').p); await wait(5000);`, ...box('specOverlay') },
  { name: '034-rekordbox-schreiben', run: `openRekordboxWriteDialog();`, ...box('rbWriteOverlay') },
  { name: '043-backup-plan', run: `openBackupPlan(null);`, ...box('planOverlay'), height: 1100 },
  { name: '044-umzug', run: `openMove(); await wait(800);`, ...box('moveOverlay') },
  { name: '045-suchen-ersetzen', run: `${check(3)} openReplaceDialog(); await wait(600); const i = document.querySelector('#replaceOverlay input'); i.value = 'EP'; i.dispatchEvent(new Event('input', { bubbles: true })); await wait(900);`, ...box('replaceOverlay'), height: 1000 },
  { name: '046-track-historie', run: `${dj} const d = await (await fetch('/api/dj-history?path=' + encodeURIComponent(DJ.path))).json(); djOpenHistory(DJ, d); await wait(800);`, ...box('djHistoryOverlay'), height: 1000 },

  // ── Einstellungen ──
  { name: '003-einstellungen', run: settings('library'), ...box('settingsOverlay') },
  { name: '029-verweiste-ordner', run: settings('library'), ...box('settingsOverlay') },
  { name: '032-dj-autocue-model', run: settings('autocue'), ...box('settingsOverlay'), height: 1100 },
  { name: '033-dj-autocue-setting', run: settings('cueslots'), ...box('settingsOverlay'), height: 1100 },
  { name: '035-settings-stems', run: settings('stems'), ...box('settingsOverlay') },
  { name: '040-dj-ansicht-settings', run: settings('djview'), ...box('settingsOverlay') },
  { name: '041-genre-tonart-bpm-settings', run: settings('bpmkey'), ...box('settingsOverlay'), height: 1100 },
  { name: '047-settings-kommentar', run: settings('files'), ...box('settingsOverlay'), height: 1100 },
  { name: '048-settings-ersetzungsregeln', run: settings('titles'), ...box('settingsOverlay'), height: 1100 },
  { name: '049-settings-backup', run: settings('data'), ...box('settingsOverlay'), height: 1100 },
  { name: 'quickstart/02-1-quick-start-bibliothek-ordner', run: settings('library'), ...box('settingsOverlay') },
  { name: 'quickstart/02-2-quick-start-externe-programme', run: settings('music'), ...box('settingsOverlay') },
  { name: 'quickstart/03-quick-start-analyse', run: settings('quality'), ...box('settingsOverlay') },

  // ── Einzelpruefung und Zugriff ──
  { name: '017-einzelpruefung', run: `const paths = [${rec('Ocean Lights')}?.p || DATA[0].p, DATA[1].p];
      const real = window.fetch; window.fetch = (u, o) => String(u) === '/api/open-file-pick'
        ? Promise.resolve(new Response(JSON.stringify({ ok: true, paths, skipped: [], extensions: ['.mp3', '.m4a', '.aiff'] }))) : real(u, o);
      $('#dropPick').click(); await wait(20000);` },
  // ── Nachgestellte bzw. aufwendigere Szenen ──
  { name: '019-einzelpruefung-drag-and-drop-vs-datei-oeffnen', run: `const p = ${rec('Ocean Lights')}.p;
      const real = window.fetch; window.fetch = (u, o) => String(u) === '/api/open-file-pick'
        ? Promise.resolve(new Response(JSON.stringify({ ok: true, paths: [p], skipped: [], extensions: ['.mp3', '.m4a', '.aiff'] }))) : real(u, o);
      $('#dropPick').click(); await wait(9000);
      const blob = await (await real('/api/audio?path=' + encodeURIComponent(p))).blob();
      await handleDropped([new File([blob], p.split('/').pop(), { type: 'audio/mpeg' })]); await wait(20000);` },
  { name: '020-statistik-rekordbox', run: `${rbStats} $('#btnStats').click(); await wait(2500);
      [...document.querySelectorAll('#statsOverlay h4')].find(h => /Rekordbox/.test(h.textContent))?.scrollIntoView(); await wait(800);`, ...box('statsOverlay'), height: 1100 },
  { name: '024-merklisten-playlisten', run: `$('#tree [data-nodemenu="demo-fav"]').click(); await wait(400);
      [...document.querySelectorAll('button, [role=menuitem]')].find(b => b.textContent.trim() === 'Bearbeiten' && b.offsetParent && !b.dataset.layout).click(); await wait(600);`, ...box('nameOverlay'), height: 1000 },
  { name: '025-fremde-playlisten', run: `${musicLists} ${musicTracks} reloadExtTree('music'); await wait(800); selectView('mu:B'); await wait(2500);` },
  { name: '027-genre-vorschlag', run: `openTagsPopup(${rec('Ocean Lights')}); await wait(1500);
      const l = [...document.querySelectorAll('#tagsOverlay label')].find(e => e.textContent.trim() === 'Genre');
      const i = l.parentElement.querySelector('input'); i.focus(); i.click(); await wait(900);`, ...box('tagsOverlay'), height: 1100 },
  { name: '038-stem-generieren', run: `openStemsDialog(${rec('Ocean Lights')}); await wait(900);`, ...box('stemsOverlay') },
  { name: '039-stem-speichern', run: `openStemsDialog(${rec('Ocean Lights')}); await wait(900);
      [...document.querySelectorAll('#stemsOverlay button')].find(b => b.textContent.trim() === 'Stems generieren').click();
      for (let n = 0; n < 240 && !document.querySelector('#stemsOverlay [data-play]'); n++) await wait(1000); await wait(3000);`, ...box('stemsOverlay'), height: 1000 },

  // ── Abgleiche, Vormerkungen, Umbenennen, Auto-Cue-Vorschau, neue Dateien ──
  { name: '051-rekordbox-menue', run: `$('#tree [data-extmenu="rekordbox"]').click(); await wait(600);` },
  { name: '052-rekordbox-pfade-korrigieren', run: `const rows = DATA.slice(0, 3);
      const old = p => p.replace('/Music/', '/Alte Platte/');
      askRekordboxFixPreview({ moved: rows.map((r, i) => ({ id: 'm' + i, old_path: old(r.p), new_path: r.p, via: i < 2 ? 'id' : 'match', artist: r.a, title: r.t })),
        duplicates: [], ambiguous: [], missing: [] }); await wait(900);`, ...box('rbFixOverlay'), height: 1100 },
  { name: '053-music-aufraeumen', run: `const r = DATA.slice(0, 2);
      askMusicFixPreview({ dead: [{ pid: '1', artist: 'Lumen & Vale', name: 'Cloud Atlas', added: Date.parse('2026-03-12') / 1000 }, { pid: '2', artist: 'Kiro Stane', name: 'Night Signal', added: Date.parse('2026-05-02') / 1000 }],
        dups: [{ path: r[0].p, keep: { added: Date.parse('2025-11-04') / 1000 }, remove: [{ pid: '3', artist: r[0].a, name: r[0].t, added: Date.parse('2026-06-18') / 1000 }] }] }); await wait(600);`, ...box('musicFixOverlay'), height: 1000 },
  { name: '054-rekordbox-vormerkungen', run: `const r = DATA.slice(0, 3).map(x => x.p);
      ${mock('/api/rekordbox-jobs', `() => ({ ok: true, jobs: [
        { id: 1, op: 'create', tmp_id: 't1', parent_id: null, name: 'Sunset Session', folder: false },
        { id: 2, op: 'add', node_id: 't1', node_name: 'Sunset Session', paths: DATA.slice(0, 3).map(x => x.p) },
        { id: 3, op: 'rename', node_id: '12', node_name: 'Warm up', name: 'Warm-up 2027' }] })`)}
      ${mock('/api/rekordbox-pending', `() => ({ ok: true, count: 5 })`)}
      ${mock('/api/rekordbox-sync-counts', `() => ({ ok: true, tags: 12 })`)}
      ${mock('/api/rekordbox-status', `() => ({ ok: true, running: true, agent: false })`)}
      openRekordboxWriteDialog(); await wait(1500);`, ...box('rbWriteOverlay'), height: 1300 },
  { name: '055-datei-umbenennen', run: `const tr = $('#tb tr.row'); const b = tr.querySelector('[data-more]'); b.click(); await wait(600);`,
    clip: '#rowMoreMenu', height: 1100 },
  { name: '056-auto-cue-vorschau', height: 1100, run: `${dj}
      ${mock('/api/autocue', `() => { const at = f => Math.round(DJ.dur * f * 1000) / 1000;
        const hot = [0.02, 0.22, 0.41, 0.63, 0.84].map((f, i) => ({ kind: 'hot', slot: i + 1, position_s: at(f), name: ['Intro', 'Break 1', 'Drop 1', 'Break 2', 'Outro'][i], color: null }));
        return { ok: true, status: 'done', cues: hot.concat([0.12, 0.52].map(f => ({ kind: 'memory', position_s: at(f), name: '' }))) }; }`)}
      djAutoCue(DJ); await wait(3000); djSeek(DJ, DJ.dur * 0.3); await wait(9000);` },
  { name: '057-neue-dateien', run: `${mock('/api/new-files', `() => ({ ok: true, count: 12, waiting: 0, reconciling: false, paths: DATA.slice(0, 12).map(x => x.p.replace('/Music/', '/Music/Neu/')) })`)}
      await pollNewFiles(); await wait(600);` },

  // ── Bewertungen, Smart Playlists in Rekordbox, Backup-Nachfrage, Shops ──
  { name: '058-bewertungen-pruefen', run: `const p = DATA.slice(0, 6).map(x => x.p);
      RATING_GROUPS = [{ id: 1, kind: 'conflict', rb: 5, mine: 3, paths: p.slice(0, 2) },
        { id: 2, kind: 'removed', rb: 0, mine: 4, paths: p.slice(2, 3) }, { id: 3, kind: 'import', rb: 4, mine: 0, paths: p.slice(3, 6) }];
      openRatingDialog(); await wait(600);`, ...box('ratingOverlay') },
  { name: '059-rekordbox-smart-regeln', run: `${mock('/api/rekordbox-smart', `() => ({ ok: true, mytags: [], colors: [], keys: ['Am', 'Em'],
        rules: { match: 'all', conditions: [{ prop: 'genre', op: 1, unit: '', left: 'House', right: '' },
          { prop: 'bpm', op: 5, unit: '', left: '12000', right: '12600' }, { prop: 'rating', op: 3, unit: '', left: '3', right: '' },
          { prop: 'stockDate', op: 6, unit: 'day', left: '90', right: '' }] } })`)}
      ${mock('/api/rekordbox-smart-count', `() => ({ ok: true, count: 24 })`)}
      await openRbSmartDialog({ id: '12', name: 'House Favoriten' }); await wait(900);`, ...box('rulesOverlay') },
  { name: '060-backup-nachfrage', run: `fbAsk({ plan: 'demo', name: 'Externe Platte', seconds: 300,
      last_ok: Date.now() / 1000 - 7 * 86400, last_secs: 420 }); await wait(400);`, ...box('backupAskOverlay') },
  { name: '061-settings-shops', run: `${settings('tools')} $('[data-sg=shops] .sethead').click(); await wait(500);
      $('[data-sg=shops]').scrollIntoView(); await wait(400);`, ...box('settingsOverlay'), height: 1100 },

  { name: '050-zugriff-sperrseite', locked: true, height: 560 },
];
