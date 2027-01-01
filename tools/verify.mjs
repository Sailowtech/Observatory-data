// Vérifie une pull request : elle ne touche qu'aux données, et chaque fichier est lisible.
// Appelé par .github/workflows/verify.yml.  En local :  node tools/verify.mjs origin/main
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, loadObs, catalogue, zones, readJSON, readCsv, git, checksMd } from './lib.mjs';
import { listProblems } from './lists.mjs';

const base = process.argv[2] || process.env.BASE || 'origin/main';
const changed = git('diff', '--name-only', '--diff-filter=ACMR', `${base}...HEAD`).split('\n').filter(Boolean);
const removed = git('diff', '--name-only', '--diff-filter=D', `${base}...HEAD`).split('\n').filter(Boolean);
const Obs = loadObs(), cat = catalogue(), Z = zones();
const problems = listProblems(), notes = [];
const err = (f, t) => problems.push(`\`${f}\` : ${t}`);

const ALLOWED = [
  /^campaigns\/[a-z0-9-]+\/(campaign\.json|data\.csv|route\.csv|original\.\w+)$/,
  /^stations\/[a-z0-9-]+\/(station\.json|flags\.csv)$/,
  /^stations\/[a-z0-9-]+\/data\/\d{4}-\d\d\.csv$/
];
for (const f of [...changed, ...removed]) if (!ALLOWED.some(r => r.test(f))) err(f, 'en dehors des dossiers de données. Les changements d’outils, de formulaires ou du catalogue passent par un administrateur.');
for (const f of removed.filter(f => /^campaigns\//.test(f))) notes.push(`Suppression : \`${f}\` (à justifier dans la discussion).`);

const iso = s => /^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:\d\d)$/.test(s) && !isNaN(Date.parse(s));
const json = f => { try { return readJSON(path.join(ROOT, f)); } catch (e) { err(f, 'JSON illisible : ' + e.message); return null; } };

// Campagnes : mêmes vérifications que sur le site
for (const id of new Set(changed.filter(f => f.startsWith('campaigns/')).map(f => f.split('/')[1]))) {
  const d = `campaigns/${id}`;
  if (!fs.existsSync(path.join(ROOT, d, 'campaign.json')) || !fs.existsSync(path.join(ROOT, d, 'data.csv'))) { err(d, 'il faut campaign.json et data.csv.'); continue; }
  const c = json(`${d}/campaign.json`); if (!c) continue;
  if (c.id && c.id !== id) err(`${d}/campaign.json`, `id « ${c.id} » différent du nom du dossier.`);
  if (!['profile', 'track', 'fixed', 'sample', 'plankton'].includes(c.kind)) err(`${d}/campaign.json`, 'kind doit valoir profile, track, fixed, sample ou plankton.');
  if (c.authors != null && !(Array.isArray(c.authors) && c.authors.every(x => typeof x === 'string' && x.trim())))
    err(`${d}/campaign.json`, 'authors : liste de noms attendue, écrits comme dans une citation (« Nom, P. »).');
  if (c.kind === 'plankton' && c.converter) {
    // bloc lu par l'import quotidien (tools/import/plankton.py) : il doit rester utilisable
    const e = c.ecotaxa || {}, f = `${d}/campaign.json`;
    if (c.net_mesh_um != null && !(c.net_mesh_um > 0 && c.net_mesh_um < 2000)) err(f, 'net_mesh_um : maille du filet en µm (un nombre) attendue.');
    if (!Number.isInteger(e.project)) err(f, 'ecotaxa.project doit être le numéro du projet EcoTaxa.');
    if (!Array.isArray(e.samples) || !e.samples.length || e.samples.some(x => typeof x !== 'string' || !x.replace('*', '').trim()))
      err(f, 'ecotaxa.samples doit lister les noms des échantillons sur EcoTaxa (« Nom* » pour tous ceux qui commencent par Nom).');
    const names = Object.values(e.names || {});
    if (names.some(x => typeof x !== 'string' || !x.trim()) || new Set(names).size < names.length)
      err(f, 'ecotaxa.names : un nom affiché différent pour chaque échantillon attendu.');
    for (const [k, x] of Object.entries(e.fixes || {}))
      // lat et lon vont ensemble ; une correction sans position (note, tri en cours, volume, ouverture du filet) est permise
      if (!x || typeof x !== 'object' || ((x.lat != null || x.lon != null) && !(typeof x.lat === 'number' && typeof x.lon === 'number' && Math.abs(x.lat) <= 90 && Math.abs(x.lon) <= 180)))
        err(f, `ecotaxa.fixes.${k} : lat et lon (nombres) attendus.`);
      else if (['volume_filtered_l', 'volume_concentrated_ml', 'net_opening_mm'].some(k2 => x[k2] != null && !(x[k2] > 0)))
        err(f, `ecotaxa.fixes.${k} : volume_filtered_l (litres), volume_concentrated_ml (mL) et net_opening_mm (mm) doivent être des nombres positifs.`);
    if (e.date != null && !(/^\d{4}-\d{2}-\d{2}$/.test(e.date) && !isNaN(Date.parse(e.date)))) err(f, 'ecotaxa.date : jour de la sortie attendu (AAAA-MM-JJ).');
    if (e.no_volume != null && !Array.isArray(e.no_volume)) err(f, 'ecotaxa.no_volume doit être une liste de noms courts d’échantillons.');
  }
  const table = Obs.readTable(fs.readFileSync(path.join(ROOT, d, 'data.csv'), 'utf8'));
  const checks = Obs.runChecks(table, c, cat, Z);
  if (checks.some(x => x.level === 'err')) err(`${d}/data.csv`, '\n' + checksMd(checks.filter(x => x.level !== 'ok')));
  else notes.push(`**${c.name || id}** :\n${checksMd(checks)}`);
}

// Routes du bateau : leg, time_utc (facultatif), lat, lon, source (facultatif : gps ou reconstruit)
for (const f of changed.filter(f => /^campaigns\/[^/]+\/route\.csv$/.test(f))) {
  const rows = readCsv(Obs, fs.readFileSync(path.join(ROOT, f), 'utf8'));
  if (!rows.length) err(f, 'fichier vide.');
  rows.forEach((r, i) => {
    if (!r.leg) err(f, `ligne ${i + 2} : leg (nom de l’étape) manquant.`);
    if (!(Math.abs(+r.lat) <= 90) || !(Math.abs(+r.lon) <= 180) || r.lat === '' || r.lon === '') err(f, `ligne ${i + 2} : lat / lon invalides.`);
    if (r.time_utc && !iso(r.time_utc)) err(f, `ligne ${i + 2} : time_utc n’est pas une date ISO.`);
    if (r.source && !['gps', 'reconstruit'].includes(r.source)) err(f, `ligne ${i + 2} : source doit valoir gps ou reconstruit.`);
  });
}

// Stations
for (const f of changed.filter(f => /^stations\/[^/]+\/station\.json$/.test(f))) {
  const s = json(f); if (!s) continue;
  for (const k of ['name', 'kind', 'organization', 'license', 'interval_s']) if (s[k] == null || s[k] === '') err(f, `champ ${k} manquant.`);
  if (!['fixed', 'mobile'].includes(s.kind)) err(f, 'kind doit valoir fixed ou mobile.');
  if (s.kind === 'fixed' && (typeof s.lat !== 'number' || typeof s.lon !== 'number')) err(f, 'une station fixe a besoin de lat et lon (nombres).');
  (s.deployments || []).forEach((d, i) => {
    if (!d.instrument || !d.started_at || !iso(d.started_at)) err(f, `instrument n° ${i + 1} : instrument et started_at (date ISO, UTC) obligatoires.`);
    if (!d.calibration_date) err(f, `instrument n° ${i + 1} : calibration_date manquante.`);
    if (d.ended_at && !iso(d.ended_at)) err(f, `instrument n° ${i + 1} : ended_at n’est pas une date ISO.`);
    const unk = (d.variables || []).filter(v => !cat[v]);
    if (!(d.variables || []).length || unk.length) err(f, `instrument n° ${i + 1} : variables vides ou inconnues (${unk.join(', ')}).`);
  });
}
for (const f of changed.filter(f => f.endsWith('/flags.csv'))) {
  readCsv(Obs, fs.readFileSync(path.join(ROOT, f), 'utf8')).forEach((r, i) => {
    if (!iso(r.t0) || !iso(r.t1) || Date.parse(r.t1) <= Date.parse(r.t0)) err(f, `ligne ${i + 2} : période t0 – t1 invalide (dates ISO en UTC, t1 après t0).`);
    if (!['1', '3', '4'].includes(r.flag)) err(f, `ligne ${i + 2} : flag doit valoir 1, 3 ou 4.`);
    if (r.variable && !cat[r.variable]) err(f, `ligne ${i + 2} : variable « ${r.variable} » inconnue.`);
  });
}
for (const f of changed.filter(f => /\/data\/\d{4}-\d\d\.csv$/.test(f))) {
  const rows = readCsv(Obs, fs.readFileSync(path.join(ROOT, f), 'utf8'));
  const bad = rows.filter(r => isNaN(Obs.parseTime(r.time_utc)) || isNaN(Number(r.value)) || !r.variable).length;
  if (bad) err(f, `${bad} ligne(s) illisible(s) (attendu : time_utc,variable,value[,lat,lon]).`);
}

const md = `## Vérification des données\n\n${problems.length ? `### ❌ À corriger\n\n${problems.map(p => '- ' + p).join('\n')}\n\n` : '✅ Tout est lisible et dans les bons dossiers.\n\n'}${notes.join('\n\n')}\n`;
if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, md);
console.log(md);
process.exit(problems.length ? 1 : 0);
