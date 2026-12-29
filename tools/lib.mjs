// Outils communs aux scripts du dépôt de données.
// La lecture des fichiers et les vérifications viennent du site (js/csv.js du dépôt
// Sailowtech/Observatory) : le site et GitHub appliquent exactement les mêmes règles.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
// Dossier du code du site : « site » dans les Actions, le dépôt voisin en local
export const SITE_DIR = path.resolve(ROOT, process.env.SITE_DIR || '../Observatory');

export function loadObs() {
  const file = path.join(SITE_DIR, 'js', 'csv.js');
  if (!fs.existsSync(file)) throw new Error(`js/csv.js introuvable dans ${SITE_DIR} (variable SITE_DIR)`);
  const ctx = { Obs: {}, console };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(file, 'utf8'), ctx, { filename: file });
  return ctx.Obs;
}

export const readJSON = f => JSON.parse(fs.readFileSync(f, 'utf8'));
export const writeJSON = (f, o) => { fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, JSON.stringify(o, null, 2) + '\n'); };
export const catalogue = () => Object.fromEntries(readJSON(path.join(ROOT, 'variables.json')).map(v => [v.name, v]));
export const zones = () => readJSON(path.join(ROOT, 'zones.json'));

export const settings = () => readJSON(path.join(ROOT, 'settings.json'));

// Licence de settings.json citée dans le texte, sans tenir compte du numéro de version ; sinon la première.
// La même règle que pick_license dans tools/import/plankton.py.
export function pickLicense(text) {
  const key = l => l.replace(/\s[\d.]+$/, '').toLowerCase(), all = settings().licenses;
  return [...all].sort((a, b) => key(b).length - key(a).length).find(l => String(text || '').toLowerCase().includes(key(l))) || all[0];
}

export const slugify = (s, n = 40) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, n).replace(/-$/, '');

const q = v => v == null ? '' : /[",\n\r]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v);
export const csvLine = a => a.map(q).join(',');

// Fichier CSV écrit par nos scripts -> tableau d'objets (en-tête = clés)
export function readCsv(Obs, text) {
  const p = Obs.parseDelimited(text);
  return p.rows.map(r => Object.fromEntries(p.header.map((h, i) => [h, (r[i] ?? '').trim()])));
}

export const git = (...args) => execFileSync('git', args, { cwd: ROOT, encoding: 'utf8' }).trim();

// Campagne déposée : lignes normalisées de readTable -> data.csv au format standard
export const CAMPAIGN_HEADER = ['time_utc', 'lat', 'lon', 'depth_m', 'variable', 'value', 'unit', 'quality_flag', 'instrument_id'];
export function campaignCsv(rows) {
  return [CAMPAIGN_HEADER.join(','), ...rows.map(r => csvLine([new Date(r.time).toISOString().replace('.000Z', 'Z'), r.lat, r.lon,
    r.depth == null || isNaN(r.depth) ? '' : r.depth, r.variable, r.value, r.unit, r.quality_flag, r.instrument_id || '']))].join('\n') + '\n';
}

// Les mêmes champs que le formulaire du site et le formulaire GitHub
export function normalizeMeta(m) {
  const flat = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  const k = flat(m.kind);
  const kind = /^(prof|ctd)/.test(k) ? 'profile' : /^(traj|track|bateau)/.test(k) ? 'track' : /^(stat|fix|meteo|co2)/.test(k) ? 'fixed' : null;
  const license = pickLicense(m.license);
  let cal = String(m.calibration_date || '').trim();
  const d = cal.match(/^(\d{1,2})[./](\d{1,2})[./](\d{4})$/);
  if (d) cal = `${d[3]}-${d[2].padStart(2, '0')}-${d[1].padStart(2, '0')}`;
  if (cal && !/^\d{4}-\d\d-\d\d$/.test(cal)) cal = '';
  const t = s => String(s || '').trim() || null;
  return { name: t(m.name), organization: t(m.organization), kind, kind_raw: m.kind, instrument: t(m.instrument), serial_number: t(m.serial_number),
    calibration_date: cal || null, license, description: t(m.description) };
}

export const ICONS = { ok: '✅', info: 'ℹ️', warn: '⚠️', err: '❌' };
export const checksMd = C => C.map(c => `- ${ICONS[c.level]} ${c.text}`).join('\n');
