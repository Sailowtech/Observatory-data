// Contrôle des listes partagées (settings.json, variables.json, zones.json) et des formulaires GitHub.
// Les formulaires ne peuvent pas lire settings.json : ils recopient le numéro du projet EcoTaxa et les licences.
// Un oubli arrête la publication et la vérification, avec un message qui dit quoi changer.
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, readJSON } from './lib.mjs';

export function listProblems() {
  const out = [], read = f => readJSON(path.join(ROOT, f));
  const S = read('settings.json'), V = read('variables.json');
  if (!Number.isInteger(S.ecotaxa_project)) out.push('`settings.json` : ecotaxa_project doit être un nombre.');
  if (!Array.isArray(S.licenses) || !S.licenses.length) out.push('`settings.json` : licenses doit lister au moins une licence.');

  // Une classe EcoTaxa ne compte que pour une espèce, et une espèce a tout ce qu'il faut
  const taken = new Map();
  for (const v of V) {
    if (v.group === 'Plancton' && !(v.ecotaxa?.length && v.taxon_group)) out.push(`\`variables.json\` : ${v.name} doit avoir ecotaxa et taxon_group.`);
    for (const k of v.ecotaxa || []) {
      if (taken.has(k)) out.push(`\`variables.json\` : la classe EcoTaxa ${k} est à la fois dans ${taken.get(k)} et ${v.name}.`);
      taken.set(k, v.name);
    }
  }
  const names = V.map(v => v.name), twice = names.filter((n, i) => names.indexOf(n) !== i);
  if (twice.length) out.push(`\`variables.json\` : ${twice.join(', ')} en double.`);
  // Un nom français répété (groupe d'espèces, groupe de lacs) garde la même traduction
  const en = new Map();
  for (const [f, list] of [['variables.json', V], ['zones.json', read('zones.json')], ['sectors.json', read('sectors.json')]])
    for (const x of list) for (const k of ['taxon_group', 'name', 'group']) {
      if (f === 'variables.json' && k !== 'taxon_group' || !x[k]) continue;
      const t = x[k + '_en'] || x[k];
      if (en.has(x[k]) && en.get(x[k]) !== t) out.push(`\`${f}\` : « ${x[k]} » est traduit de deux façons (${en.get(x[k])}, ${t}).`);
      en.set(x[k], t);
    }

  // Formulaires GitHub
  const form = f => fs.readFileSync(path.join(ROOT, '.github/ISSUE_TEMPLATE', f), 'utf8');
  for (const f of ['contribution.yml', 'plancton.yml']) {
    const line = form(f).split('\n').find(l => l.includes('label: Licence')) || '';
    const value = line.match(/value: "?(.*?)"? *\}/)?.[1];
    if (value !== S.licenses[0] || S.licenses.some(l => !line.includes(l)))
      out.push(`\`.github/ISSUE_TEMPLATE/${f}\` : le champ Licence doit citer ${S.licenses.join(', ')} et proposer ${S.licenses[0]} (settings.json).`);
  }
  if (!form('plancton.yml').includes(`value: "${S.ecotaxa_project}"`))
    out.push(`\`.github/ISSUE_TEMPLATE/plancton.yml\` : le champ Projet EcoTaxa doit proposer ${S.ecotaxa_project} (settings.json).`);
  return out;
}
