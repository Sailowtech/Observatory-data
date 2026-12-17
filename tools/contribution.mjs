// Lit une contribution déposée par le formulaire GitHub (une issue), la vérifie avec
// les règles du site, et prépare le dossier campaigns/<id>/ si tout est bon.
// Appelé par .github/workflows/contribution.yml. N'écrit rien sur GitHub lui-même :
// le workflow commente l'issue et ouvre la pull request avec ce que ce script prépare.
//
// Essai en local :  node tools/contribution.mjs chemin/vers/evenement.json
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { ROOT, loadObs, catalogue, zones, writeJSON, slugify, campaignCsv, normalizeMeta, checksMd, readJSON } from './lib.mjs';

// Titres des champs du formulaire (.github/ISSUE_TEMPLATE/contribution.yml) -> clés
const FIELDS = {
  'Nom de la campagne': 'name', 'Organisation': 'organization', 'Type de mesure': 'kind', 'Instrument': 'instrument',
  'Numéro de série': 'serial_number', 'Dernier étalonnage': 'calibration_date', 'Licence': 'license', 'Description': 'description',
  'Latitude par défaut': 'lat', 'Longitude par défaut': 'lon', 'Profondeur par défaut': 'depth', 'Fichier de mesures': 'data'
};
const MAX_BYTES = 20e6;

export function parseIssueBody(body) {
  const out = {};
  const parts = String(body || '').replace(/\r\n/g, '\n').split(/^###\s+/m).slice(1);
  for (const p of parts) {
    const nl = p.indexOf('\n'), title = (nl < 0 ? p : p.slice(0, nl)).trim(), val = nl < 0 ? '' : p.slice(nl + 1).trim();
    const k = FIELDS[title];
    if (k) out[k] = val === '_No response_' ? '' : val;
  }
  return out;
}

// Le champ « Fichier de mesures » : un fichier joint, ou le contenu collé (entre ``` ou non)
const ATTACH = /\[([^\]]*)\]\((https:\/\/github\.com\/(?:user-attachments\/files|[\w.-]+\/[\w.-]+\/files)\/[^)\s]+)\)/;
export async function dataOf(field) {
  const m = field.match(ATTACH);
  if (m) {
    const r = await fetch(m[2], { redirect: 'follow' });
    if (!r.ok) throw new Error(`fichier joint illisible (erreur ${r.status})`);
    const buf = Buffer.from(await r.arrayBuffer());
    if (buf.length > MAX_BYTES) throw new Error('fichier joint trop gros (20 Mo au plus)');
    return { text: buf.toString('utf8'), name: m[1] || path.basename(new URL(m[2]).pathname) };
  }
  const fence = field.match(/```[\w-]*\n([\s\S]*?)```/);
  return { text: fence ? fence[1] : field, name: null };
}

async function main() {
  const evPath = process.argv[2] || process.env.GITHUB_EVENT_PATH;
  const ev = readJSON(evPath), issue = ev.issue;
  const n = issue.number, login = issue.user.login;
  const out = (k, v) => process.env.GITHUB_OUTPUT ? fs.appendFileSync(process.env.GITHUB_OUTPUT, `${k}=${String(v).replace(/[\r\n]+/g, ' ')}\n`) : console.log(`${k}=${v}`);
  const report = (lines, ok) => {
    fs.writeFileSync(path.join(ROOT, 'report.md'), lines);
    out('ok', ok);
  };

  const f = parseIssueBody(issue.body);
  if (!('data' in f)) return report('Ce message ne vient pas du formulaire de contribution : rien à vérifier.', false);
  const meta = normalizeMeta(f);
  const Obs = loadObs(), cat = catalogue();

  let file = { text: '', name: null }, readErr = null;
  try { if (f.data) file = await dataOf(f.data); } catch (e) { readErr = e.message; }
  const table = file.text.trim() ? Obs.readTable(file.text, { lat: f.lat, lon: f.lon, depth: f.depth }) : null;
  const checks = Obs.runChecks(table, { ...meta, kind: meta.kind || 'profile' }, cat, zones());
  if (readErr) checks.unshift({ level: 'err', text: `Fichier : ${readErr}.` });
  if (!meta.kind) checks.unshift({ level: 'err', text: `Type de mesure « ${meta.kind_raw || 'vide'} » non reconnu : écrivez profils, trajet ou station fixe.` });
  const errs = checks.filter(c => c.level === 'err').length;

  const head = `## Vérification automatique\n\n${checksMd(checks)}\n\n`;
  if (errs) {
    return report(head + `**${errs} erreur${errs > 1 ? 's' : ''} à corriger.** Modifiez cette issue (menu « … » puis « Edit ») : la vérification se relance toute seule.\n` +
      `Le site vérifie aussi le fichier avant l’envoi : ${process.env.SITE_URL || 'page Contribuer'}.`, false);
  }

  // Identifiant : date de la première mesure + nom
  const t0 = Math.min(...table.rows.map(r => r.time).filter(t => !isNaN(t)));
  let id = `${new Date(t0).toISOString().slice(0, 10)}-${slugify(meta.name)}`;
  const dir = i => path.join(ROOT, 'campaigns', i);
  if (fs.existsSync(path.join(dir(id), 'campaign.json')) && readJSON(path.join(dir(id), 'campaign.json')).issue !== n) id += `-${n}`;
  const ext = (file.name && /\.(csv|txt|tsv)$/i.test(file.name)) ? file.name.match(/\.(\w+)$/)[1].toLowerCase() : 'csv';
  const { kind_raw, ...clean } = meta;
  writeJSON(path.join(dir(id), 'campaign.json'), {
    id, ...clean, submitted_by: login, submitted_at: issue.created_at, issue: n,
    raw_file: `original.${ext}`, original_name: file.name, checks
  });
  fs.writeFileSync(path.join(dir(id), `original.${ext}`), file.text);
  fs.writeFileSync(path.join(dir(id), 'data.csv'), campaignCsv(table.rows));

  out('id', id);
  out('branch', `contribution/issue-${n}`);
  out('author', login);
  out('author_id', issue.user.id);
  fs.writeFileSync(path.join(ROOT, 'pr_title.txt'), `Contribution : ${meta.name}`);
  const warn = checks.some(c => c.level === 'warn') ? '\n\nDes avertissements ci-dessus sont à regarder par le validateur.' : '';
  report(head + `Tout est bon. Les fichiers sont prêts dans \`campaigns/${id}/\`.${warn}`, true);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(e => { console.error(e); process.exit(1); });
}
