// Prépare les fichiers publiés (GitHub Pages) que le site lit :
//   index.json                       réglages, catalogue, zones, lieux, campagnes (avec positions), stations (avec dernières valeurs)
//   campaigns/<id>/data.csv          mesures d'une campagne (+ fichier d'origine)
//   stations/<slug>/<AAAA-MM>.csv    mesures d'une station, avec drapeau qualité calculé ici
//
// Contrôle qualité des stations (le même qu'avant dans la base) :
//   hors de la plage plausible -> 4 ; saut brutal depuis la dernière mesure bonne -> 3 ;
//   même valeur 6 fois de suite -> 3 (sauf vent nul) ; aucun instrument déclaré à cette date -> 4.
//   Puis les périodes de stations/<slug>/flags.csv (écrites par les validateurs) remplacent le drapeau.
//
// Utilisation :  node tools/build.mjs            (écrit dans _site/, ou dans OUT)
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, loadObs, readJSON, writeJSON, readCsv, csvLine, git, settings } from './lib.mjs';
import { listProblems } from './lists.mjs';

const wrong = listProblems();
if (wrong.length) { console.error('Listes à corriger avant de publier :\n- ' + wrong.join('\n- ')); process.exit(1); }

const OUT = path.resolve(ROOT, process.env.OUT || '_site');
const Obs = loadObs();
const variables = readJSON(path.join(ROOT, 'variables.json'));
const cat = Object.fromEntries(variables.map(v => [v.name, v]));
const ls = d => fs.existsSync(d) ? fs.readdirSync(d).filter(x => !x.startsWith('.')).sort() : [];
const num = s => s === '' || s == null ? null : Number(s);
const firstCommit = rel => { try { return git('log', '--diff-filter=A', '--follow', '--format=%cI', '--', rel).split('\n').filter(Boolean).pop() || null; } catch { return null; } };

fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(OUT, { recursive: true });

// ---------------------------------------------------------------- campagnes
const campaigns = [];
for (const id of ls(path.join(ROOT, 'campaigns'))) {
  const dir = path.join(ROOT, 'campaigns', id);
  if (!fs.existsSync(path.join(dir, 'campaign.json')) || !fs.existsSync(path.join(dir, 'data.csv'))) continue;
  const c = readJSON(path.join(dir, 'campaign.json'));
  const rows = readCsv(Obs, fs.readFileSync(path.join(dir, 'data.csv'), 'utf8'));
  const g = new Map();
  for (const r of rows) {
    const lat = +(+r.lat).toFixed(5), lon = +(+r.lon).toFixed(5), k = lat + ',' + lon;
    let s = g.get(k);
    if (!s) g.set(k, s = { rows: [], lat, lon, t_start: r.time_utc, t_end: r.time_utc, n: 0, max_depth: null, variables: [] });
    s.n++; s.rows.push({ ...r, time: r.time_utc });
    if (r.time_utc < s.t_start) s.t_start = r.time_utc;
    if (r.time_utc > s.t_end) s.t_end = r.time_utc;
    if (r.depth_m !== '') s.max_depth = Math.max(s.max_depth ?? 0, +r.depth_m);
    if (!s.variables.includes(r.variable)) s.variables.push(r.variable);
  }
  const out = path.join(OUT, 'campaigns', id);
  fs.mkdirSync(out, { recursive: true });
  for (const f of ls(dir)) if (f === 'data.csv' || f === 'route.csv' || f.startsWith('original.')) fs.copyFileSync(path.join(dir, f), path.join(out, f));
  // route.csv (facultatif) : route du bateau, une ligne par étape, dessinée sous les mesures.
  // source = gps (trace enregistrée) ou reconstruit (d'après les escales et positions connues)
  let route = null;
  if (fs.existsSync(path.join(dir, 'route.csv'))) {
    const legs = new Map();
    for (const r of readCsv(Obs, fs.readFileSync(path.join(dir, 'route.csv'), 'utf8'))) {
      if (!legs.has(r.leg)) legs.set(r.leg, { leg: r.leg, t_start: null, t_end: null, coords: [] });
      const l = legs.get(r.leg);
      if (r.source === 'reconstruit') l.approx = true;     // parcours reconstruit, pas une trace GPS
      l.coords.push([+r.lon, +r.lat]);
      if (r.time_utc) { if (!l.t_start || r.time_utc < l.t_start) l.t_start = r.time_utc; if (!l.t_end || r.time_utc > l.t_end) l.t_end = r.time_utc; }
    }
    route = [...legs.values()].filter(l => l.coords.length > 1);
  }
  // Nombre de descentes de sonde, compté comme sur le site (plusieurs descentes possibles à une même position)
  // casts : descentes à cette position, s'il y en a plusieurs (un repère chacune sur la carte)
  const positions = [...g.values()].map(({ rows: l, ...s }) => {
    const casts = c.kind === 'profile' ? Obs.countCasts(l) : 1;
    return casts > 1 ? { ...s, casts } : s;
  });
  const profiles = c.kind === 'profile' ? { profiles: Obs.countCasts(rows.map(r => ({ ...r, time: r.time_utc }))) } : {};
  campaigns.push({ ...c, ...profiles, id, published_at: firstCommit(`campaigns/${id}/campaign.json`), n: rows.length, positions, ...(route ? { route } : {}) });
}

// ---------------------------------------------------------------- stations
function qcStation(st, readings, flags) {
  const deps = st.deployments || [];
  const depAt = (v, t) => deps.find(d => (d.variables || []).includes(v) && Date.parse(d.started_at) <= t && (!d.ended_at || Date.parse(d.ended_at) > t));
  const byVar = new Map();
  for (const r of readings) { if (!byVar.has(r.variable)) byVar.set(r.variable, []); byVar.get(r.variable).push(r); }
  const out = [];
  for (const [v, arr] of byVar) {
    arr.sort((a, b) => a.t - b.t);
    const c = cat[v];
    let lastGood = null;
    const done = [];
    for (let i = 0; i < arr.length; i++) {
      const m = arr[i];
      if (i + 1 < arr.length && arr[i + 1].t === m.t) continue;          // doublon : on garde le dernier envoi
      let flag = 1, reason = null;
      if (!c) { flag = 4; reason = 'variable hors catalogue'; }
      else if (!depAt(v, m.t)) { flag = 4; reason = 'aucun instrument déclaré à cette date'; }
      else if ((c.min_value != null && m.value < c.min_value) || (c.max_value != null && m.value > c.max_value)) { flag = 4; reason = 'hors de la plage plausible'; }
      else if (lastGood && c.max_step != null && m.t - lastGood.t <= 3 * (st.interval_s || 600) * 1000 && Math.abs(m.value - lastGood.value) > c.max_step) { flag = 3; reason = 'saut brutal'; }
      else if (!(v === 'wind_speed' && m.value === 0)) {
        const prev = done.slice(-6);
        if (prev.length === 6 && prev.every(x => x.value === m.value)) { flag = 3; reason = 'valeur bloquée'; }
      }
      for (const f of flags) if ((!f.variable || f.variable === v) && m.t >= f.t0 && m.t < f.t1) { flag = f.flag; reason = f.reason || (flag === 1 ? null : reason); }
      const row = { ...m, quality_flag: flag, qc_reason: reason };
      out.push(row); done.push(row);
      if (flag === 1) lastGood = row;
    }
  }
  return out.sort((a, b) => a.t - b.t || a.variable.localeCompare(b.variable));
}

const stations = [];
for (const slug of ls(path.join(ROOT, 'stations'))) {
  const dir = path.join(ROOT, 'stations', slug);
  if (!fs.existsSync(path.join(dir, 'station.json'))) continue;
  const st = readJSON(path.join(dir, 'station.json'));
  st.deployments = (st.deployments || []).map((d, i) => ({ id: `${slug}-${i + 1}`, ...d }));
  const readings = [];
  for (const f of ls(path.join(dir, 'data')).filter(f => f.endsWith('.csv'))) {
    for (const r of readCsv(Obs, fs.readFileSync(path.join(dir, 'data', f), 'utf8'))) {
      const t = Obs.parseTime(r.time_utc), value = num(r.value);
      if (isNaN(t) || value == null || isNaN(value) || !r.variable) continue;
      readings.push({ t, variable: r.variable.trim(), value, lat: num(r.lat), lon: num(r.lon) });
    }
  }
  const flags = fs.existsSync(path.join(dir, 'flags.csv'))
    ? readCsv(Obs, fs.readFileSync(path.join(dir, 'flags.csv'), 'utf8')).map(f => ({ t0: Date.parse(f.t0), t1: Date.parse(f.t1), variable: f.variable || null, flag: +f.flag, reason: f.reason || null })).filter(f => f.t0 < f.t1 && [1, 3, 4].includes(f.flag))
    : [];
  const rows = qcStation(st, readings, flags);
  const months = new Map();
  for (const r of rows) { const k = new Date(r.t).toISOString().slice(0, 7); if (!months.has(k)) months.set(k, []); months.get(k).push(r); }
  const out = path.join(OUT, 'stations', slug);
  fs.mkdirSync(out, { recursive: true });
  for (const [k, list] of months) {
    fs.writeFileSync(path.join(out, `${k}.csv`), ['time_utc,variable,value,quality_flag,qc_reason,lat,lon',
      ...list.map(r => csvLine([new Date(r.t).toISOString().replace('.000Z', 'Z'), r.variable, r.value, r.quality_flag, r.qc_reason, r.lat, r.lon]))].join('\n') + '\n');
  }
  if (fs.existsSync(path.join(dir, 'flags.csv'))) fs.copyFileSync(path.join(dir, 'flags.csv'), path.join(out, 'flags.csv'));
  const latest = [];
  for (const v of new Set(rows.map(r => r.variable))) {
    const m = rows.filter(r => r.variable === v && r.quality_flag < 4).pop();
    if (m) latest.push({ variable: v, time: new Date(m.t).toISOString(), value: m.value, quality_flag: m.quality_flag, lat: m.lat, lon: m.lon });
  }
  stations.push({ id: slug, slug, ...st, months: [...months.keys()], n: rows.length, has_flags: fs.existsSync(path.join(dir, 'flags.csv')), latest });
}

writeJSON(path.join(OUT, 'index.json'), {
  generated_at: new Date().toISOString(),
  commit: (() => { try { return git('rev-parse', 'HEAD'); } catch { return null; } })(),
  settings: settings(),       // projet EcoTaxa et licences proposés par les formulaires du site
  variables, zones: readJSON(path.join(ROOT, 'zones.json')), campaigns, stations,
  // lieux suivis régulièrement : le site y rattache les mesures faites dans leur rayon
  sites: fs.existsSync(path.join(ROOT, 'sites.json')) ? readJSON(path.join(ROOT, 'sites.json')) : [],
  // secteurs d'un lac : regroupent les mesures sur la carte en vue large
  sectors: fs.existsSync(path.join(ROOT, 'sectors.json')) ? readJSON(path.join(ROOT, 'sectors.json')) : []
});
fs.writeFileSync(path.join(OUT, '.nojekyll'), '');
fs.writeFileSync(path.join(OUT, 'index.html'), `<!DOCTYPE html><meta charset="utf-8"><title>Données du Sailowtech Observatory</title>
<p>Fichiers de données publiés automatiquement depuis le dépôt Observatory-data. Point d’entrée : <a href="index.json">index.json</a>.</p>\n`);
console.log(`${campaigns.length} campagne(s), ${stations.length} station(s) -> ${path.relative(ROOT, OUT) || OUT}`);
