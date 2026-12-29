// Tient à jour l'issue « Nouveaux échantillons EcoTaxa à rattacher » : barre les échantillons
// publiés depuis, et ferme l'issue quand il n'en reste plus. Appelé par plankton.yml.
// Les noms barrés restent dans le texte : l'import s'en sert pour ne pas les signaler deux fois.
//   GITHUB_REPOSITORY=org/depot GH_TOKEN=… node tools/orphan-issue.mjs
//   DRY_RUN=1 : affiche ce qui changerait, sans rien écrire (GH_TOKEN inutile sur un dépôt public)
import { readFileSync, readdirSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const TITLE = 'Nouveaux échantillons EcoTaxa à rattacher';
const HOME_PROJECT = JSON.parse(readFileSync(new URL('../settings.json', import.meta.url), 'utf8')).ecotaxa_project;
const BOT = 'github-actions[bot]';    // on ne modifie que les textes écrits par le robot
const LINE = /^- `([^`]+)`[ \t]*(?=\r?$)/gm;   // un échantillon pas encore barré

/** Nom EcoTaxa -> identifiant de la campagne qui le publie. */
export function publishedSamples(root) {
  const out = new Map(), dir = join(root, 'campaigns');
  for (const id of readdirSync(dir)) {
    const file = join(dir, id, 'campaign.json');
    if (!existsSync(file)) continue;
    const c = JSON.parse(readFileSync(file, 'utf8'));
    if (c.ecotaxa?.project !== HOME_PROJECT) continue;
    for (const s of c.samples ?? []) if (s.ecotaxa_sample) out.set(s.ecotaxa_sample, id);
  }
  return out;
}

/** Barre les échantillons publiés ; left = ceux qui attendent encore. */
export function strike(text, published) {
  const done = [], left = [];
  const body = (text ?? '').replace(LINE, (line, name) => {
    if (!published.has(name)) { left.push(name); return line; }
    done.push(name);
    return `- ~~\`${name}\`~~ publié (${published.get(name)})`;
  });
  return { body, done, left };
}

async function main() {
  const repo = process.env.GITHUB_REPOSITORY, dry = !!process.env.DRY_RUN;
  const api = async (path, method = 'GET', data) => {
    if (dry && method !== 'GET') { console.log(`[essai] ${method} ${path}\n${data.body ?? JSON.stringify(data)}`); return {}; }
    const r = await fetch(`https://api.github.com/repos/${repo}/${path}`, {
      method, body: data && JSON.stringify(data),
      headers: { accept: 'application/vnd.github+json', 'user-agent': 'observatory-data',
        ...(process.env.GH_TOKEN && { authorization: `Bearer ${process.env.GH_TOKEN}` }) },
    });
    if (!r.ok) throw new Error(`GitHub ${r.status} : ${method} ${path}`);
    return r.json();
  };
  const published = publishedSamples(join(dirname(fileURLToPath(import.meta.url)), '..'));
  const issues = (await api(`issues?state=open&creator=${encodeURIComponent(BOT)}&per_page=100`))
    .filter(i => i.title === TITLE && !i.pull_request);
  if (!issues.length) console.log('Aucune issue d’échantillons à rattacher ouverte.');
  for (const issue of issues) {
    const comments = (await api(`issues/${issue.number}/comments?per_page=100`)).filter(c => c.user?.login === BOT);
    const done = [], left = [];
    for (const [path, text] of [[`issues/${issue.number}`, issue.body], ...comments.map(c => [`issues/comments/${c.id}`, c.body])]) {
      const r = strike(text, published);
      done.push(...r.done); left.push(...r.left);
      if (r.done.length) await api(path, 'PATCH', { body: r.body });
    }
    console.log(`Issue ${issue.number} : ${done.length} échantillon(s) barré(s), ${left.length} en attente.`);
    // on ne ferme que si on vient de barrer les derniers : une issue rouverte à la main le reste
    if (done.length && !left.length) {
      await api(`issues/${issue.number}/comments`, 'POST', { body: 'Tous ces échantillons sont maintenant publiés : je ferme cette issue.' });
      await api(`issues/${issue.number}`, 'PATCH', { state: 'closed', state_reason: 'completed' });
    }
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main();
