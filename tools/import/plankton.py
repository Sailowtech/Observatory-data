"""Convertit des échantillons de plancton imagés au PlanktoScope et triés sur EcoTaxa en campagnes Observatory.

Source : un projet EcoTaxa public (le nôtre, Sailowtech_Lake, est dans settings.json), lu par l'API publique d'EcoTaxa
(pas besoin de compte). Seuls les objets VALIDÉS par une personne sont pris : les classes prédites par l'ordinateur
et non relues ne sont pas assez fiables pour être publiées comme données.

Valeur publiée pour chaque taxon d'un échantillon : sa part (%) parmi les organismes validés de l'échantillon
(bulles, reflets, détritus et images floues exclus). Le nombre d'images, la part validée et le volume filtré
sont dans la fiche de l'échantillon (campaign.json, samples).

Chaque campagne de plancton décrit elle-même ses échantillons, dans le bloc « ecotaxa » de son campaign.json :
    project    n° du projet EcoTaxa
    samples    noms des échantillons sur EcoTaxa ; « Nom* » = tous ceux qui commencent par « Nom »
    label      texte mis devant le nom court affiché (le nom moins le début commun), ex. « Bret »
    names      noms affichés, un par échantillon : {"Lake_Bret_1": "Bret 25-1"} (lac, année, numéro dans l'année) ;
               sans nom ici, c'est label + reste du nom EcoTaxa
    fixes      par nom affiché, corrections de position : {"Léman 25-13": {"lat": .., "lon": .., "note": ".."}}
               ou raison d'un tri inachevé, ajoutée à l'avertissement automatique du site : {"Bret 25-3": {"sorting": {"fr": "..", "en": ".."}}}
               ou ce qui manque sur EcoTaxa : volume_filtered_l (litres), net_opening_mm (diamètre du filet), note
    date       vrai jour de la sortie (AAAA-MM-JJ) quand celui d'EcoTaxa est faux ; les heures sont gardées
    no_volume  échantillons dont le volume filtré d'EcoTaxa est écarté
Ce bloc, le nom, la description et la licence sont écrits par une personne (formulaire « Proposer une
campagne de plancton », puis relecture d'un validateur) ; le script ne réécrit que les échantillons, les
taxons et data.csv.

Usage, depuis la racine du dépôt de données (Python 3, bibliothèque standard, connexion internet) :
        python tools/import/plankton.py                 met à jour toutes les campagnes de plancton
        python tools/import/plankton.py --out DOSSIER   écrit ailleurs (pour comparer avant de remplacer)
        --orphans FICHIER                               écrit aussi les échantillons rattachés à aucune campagne
                                                        qui ont au moins une image vérifiée
        python tools/import/plankton.py --issue EVENEMENT.json
                                                        prépare la campagne proposée dans une issue
                                                        (appelé par .github/workflows/proposition-plancton.yml)
"""
import json, os, re, sys, csv, unicodedata, urllib.request, urllib.error
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

API = 'https://ecotaxa.obs-vlfr.fr/api/'
IMAGES_PER_TAXON = 3
CONVERTER = 'tools/import/plankton.py'
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
CAMPAIGNS_DIR = os.path.join(ROOT, 'campaigns')
MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']

COMMON_VALUES = (
    "Valeurs : part de chaque taxon parmi les organismes dont la classe a été validée par une personne "
    "(bulles, reflets, détritus et images floues exclus). Les classes proposées par l'ordinateur et non relues "
    "ne sont pas comptées : la part d'images validées varie selon l'échantillon et figure dans sa fiche. "
    "Ce sont des proportions, pas des concentrations.")

def read(name):
    with open(os.path.join(ROOT, name), encoding='utf-8') as f:
        return json.load(f)


SETTINGS = read('settings.json')
HOME_PROJECT = SETTINGS['ecotaxa_project']    # projet de l'association : ses échantillons sans campagne sont signalés

# Espèces : variables.json est la seule liste (« ecotaxa » = numéros des classes EcoTaxa comptées dans cette ligne)
SPECIES = [v for v in read('variables.json') if v.get('ecotaxa')]
GROUP = {v['name']: v['taxon_group'] for v in SPECIES}
# Classes qui ne comptent pas pour un organisme : bulle, filament, flou, agrégats, reflet, et « multiple » (plusieurs
# objets sur la même image)
NOT_COUNTED = [85060, 93724, 93733, 93738, 93755, 85079]
# Classe EcoTaxa -> variable du catalogue Observatory (None = pas un organisme, exclu)
TAXA = {**{k: None for k in NOT_COUNTED}, **{k: v['name'] for v in SPECIES for k in v['ecotaxa']}}


def swiss_to_utc(date, time):
    """Heure locale suisse (saisie dans EcoTaxa) -> UTC. Heure d'été du dernier dimanche de mars au dernier d'octobre."""
    t = datetime.fromisoformat(f'{date}T{time}')
    last_sunday = lambda m: max(datetime(t.year, m, d) for d in range(25, 32) if datetime(t.year, m, d).weekday() == 6)
    summer = last_sunday(3).replace(hour=2) <= t < last_sunday(10).replace(hour=3)
    return (t - timedelta(hours=2 if summer else 1)).replace(tzinfo=timezone.utc)


def api(path, body=None):
    req = urllib.request.Request(API + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'sailowtech-observatory-converter'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def objects(project, sample_id, status):
    """Tous les objets d'un échantillon ayant ce statut (V validé, P prédit, D douteux)."""
    fields = 'obj.objdate,obj.objtime,obj.classif_id,img.file_name'
    out, start = [], 0
    while True:
        r = api(f'object_set/{project}/query?window_start={start}&window_size=5000&fields={fields}',
                {'statusfilter': status, 'samples': str(sample_id)})
        out += [dict(zip(['id', 'date', 'time', 'taxon', 'img'], [oid] + d)) for oid, d in zip(r['object_ids'], r['details'])]
        start += 5000
        if start >= r['total_ids']:
            return out


class Problem(Exception):
    """Erreur à expliquer à la personne (message en français, sans trace Python)."""


def project_url(p):
    return f'https://ecotaxa.obs-vlfr.fr/prj/{p}'


def match(name, patterns):
    """Reste du nom après le motif reconnu (« » pour un nom exact), ou None."""
    for pat in patterns:
        if pat.endswith('*') and name.startswith(pat[:-1]):
            return name[len(pat) - 1:]
        if name == pat:
            return ''
    return None


def short_name(name, eco):
    if name in (eco.get('names') or {}):
        return eco['names'][name]
    rest = match(name, eco['samples'])
    label = (eco.get('label') or '').strip()
    if not rest:
        return name
    return f'{label} {rest}' if label else rest


def project_samples(p, cache={}):
    if p not in cache:
        try:
            cache[p] = api(f'samples/search?project_ids={p}&id_pattern=')
        except urllib.error.HTTPError as e:
            raise Problem(f"projet EcoTaxa n° {p} illisible sans compte (erreur {e.code}) : il doit être visible par tous "
                          "(réglage « Visible for all visitors » du projet)")
    return cache[p]


def imaged_ml(project, sample_ids):
    """Volume photographié (mL) par échantillon : somme de ses acquisitions, absent s'il en manque un."""
    acqs = [a for a in api(f'acquisitions/search?project_id={project}') if a['acq_sample_id'] in sample_ids]
    with ThreadPoolExecutor(4) as pool:
        cols = pool.map(lambda a: api(f"acquisition/{a['acquisid']}")['free_columns'] or {}, acqs)
    vols = defaultdict(list)
    for a, fc in zip(acqs, cols):
        vols[a['acq_sample_id']].append(float(fc.get('imaged_volume') or 0))
    return {i: round(sum(v), 4) for i, v in vols.items() if all(v)}


def build(eco):
    """Lit sur EcoTaxa les échantillons décrits par eco -> (meta, rows, analytes, skipped)."""
    p = int(eco['project'])
    samples = [s for s in project_samples(p) if match(s['orig_id'], eco['samples']) is not None]
    if not samples:
        raise Problem(f"aucun échantillon du projet EcoTaxa n° {p} ne correspond à : {', '.join(eco['samples'])}")
    stats = {x['sample_id']: x for x in api('sample_set/taxo_stats?sample_ids=' + ','.join(str(s['sampleid']) for s in samples))}
    imaged = imaged_ml(p, {s['sampleid'] for s in samples})
    fixes, no_volume = eco.get('fixes') or {}, set(eco.get('no_volume') or [])
    rows, meta, seen, skipped = [], [], set(), []
    for s in samples:
        d = api(f"sample/{s['sampleid']}")
        fc = d['free_columns'] or {}
        V = objects(p, s['sampleid'], 'V')
        unknown = {o['taxon'] for o in V} - set(TAXA)
        if unknown:
            raise Problem(f"{s['orig_id']} : classes EcoTaxa encore inconnues de l'Observatory ({', '.join(map(str, sorted(unknown)))}). "
                          "Un administrateur doit les ajouter dans variables.json (champ « ecotaxa » de l'espèce)")
        living = [o for o in V if TAXA[o['taxon']]]
        if not living:
            skipped.append(s['orig_id'])
            continue
        n = Counter(TAXA[o['taxon']] for o in living)
        st = stats[s['sampleid']]
        total = st['nb_validated'] + st['nb_predicted'] + st['nb_dubious'] + st.get('nb_unclassified', 0)
        first = min((o['date'], o['time'] or '00:00:00') for o in V)
        tu = swiss_to_utc(eco.get('date') or first[0], first[1]).strftime('%Y-%m-%dT%H:%M:%SZ')
        sid = short_name(s['orig_id'], eco)
        if any(m['id'] == sid for m in meta):
            raise Problem(f"deux échantillons s'appellent « {sid} » : changez ecotaxa.names dans campaign.json")
        fx = fixes.get(sid) or {}
        lat, lon, note = fx.get('lat', d['latitude']), fx.get('lon', d['longitude']), fx.get('note')
        if lat is None or lon is None:
            raise Problem(f"{s['orig_id']} : pas de position sur EcoTaxa (latitude / longitude de l'échantillon)")
        imgs = defaultdict(list)
        for o in sorted(living, key=lambda o: o['id']):
            v = TAXA[o['taxon']]
            if len(imgs[v]) < IMAGES_PER_TAXON:
                imgs[v].append({'object': o['id'], 'file': o['img']})
        for v, k in sorted(n.items(), key=lambda x: -x[1]):
            seen.add(v)
            rows.append([tu, lat, lon, '', v, round(100 * k / len(living), 2), '%', 1, sid])
        num = lambda x: float(x) if x not in (None, '') else None
        meta.append({
            'id': sid, 'ecotaxa_sample': s['orig_id'], 'ecotaxa_sample_id': s['sampleid'], 'time_utc': tu, 'lat': lat, 'lon': lon,
            'images_total': total, 'images_validated': st['nb_validated'],
            'images_to_check': st['nb_predicted'] + st.get('nb_unclassified', 0), 'organisms_validated': len(living),
            'volume_filtered_l': None if sid in no_volume else num(fx.get('volume_filtered_l', fc.get('total_volume'))),
            'volume_concentrated_ml': num(fx.get('volume_concentrated_ml', fc.get('concentrated_sample_volume'))),
            'volume_imaged_ml': imaged.get(s['sampleid']),
            'net_opening_mm': num(fx.get('net_opening_mm', fc.get('gear_net_opening'))), 'boat_speed_kn': num(fc.get('speed_through_water')),
            'images': dict(imgs), 'note': note,
            **({'sorting': fx['sorting']} if fx.get('sorting') else {}),
        })
        print(f"{sid:8} {tu}  {len(living):5} organismes validés sur {total:6} images ({100 * st['nb_validated'] / total:.0f} % validées)")
    if not meta:
        raise Problem("aucun organisme validé par une personne dans ces échantillons : validez d'abord des images sur EcoTaxa")
    meta.sort(key=lambda m: (m['time_utc'], m['id']))
    rows.sort(key=lambda r: (r[0], r[8], -r[5]))
    return meta, rows, [v for v in GROUP if v in seen], skipped


def write(camp, rows, out_dir):
    d = os.path.join(out_dir, camp['id'])
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'campaign.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(camp, ensure_ascii=False, indent=2) + '\n')
    with open(os.path.join(d, 'data.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['time_utc', 'lat', 'lon', 'depth_m', 'variable', 'value', 'unit', 'quality_flag', 'instrument_id'])
        w.writerows(rows)


def plankton_campaigns():
    """campaign.json de chaque campagne produite par ce script."""
    out = []
    for name in sorted(os.listdir(CAMPAIGNS_DIR)):
        f = os.path.join(CAMPAIGNS_DIR, name, 'campaign.json')
        if os.path.isfile(f):
            with open(f, encoding='utf-8') as fh:
                c = json.load(fh)
            if c.get('converter') == CONVERTER:
                out.append(c)
    return out


def update(camp, out_dir):
    """Relit EcoTaxa pour une campagne existante ; tout ce qu'une personne a écrit est gardé."""
    meta, rows, analytes, skipped = build(camp['ecotaxa'])
    camp = dict(camp, analytes=analytes, groups={v: GROUP[v] for v in analytes}, samples=meta)
    write(camp, rows, out_dir)
    if skipped:
        print(f"  sans organisme validé, laissés de côté : {', '.join(skipped)}")
    print(f"{camp['id']}: {len(rows)} valeurs, {len(meta)} échantillons, {len(analytes)} taxons\n")


# ---------- Proposition d'une campagne par le formulaire GitHub (une issue) ----------

FIELDS = {'Nom de la sortie': 'name', 'Organisation': 'organization', 'Projet EcoTaxa': 'project',
          'Échantillons sur EcoTaxa': 'samples', 'Nom court des échantillons': 'label',
          'Description': 'description', 'Licence': 'license'}


def parse_issue(body):
    out = {}
    for part in re.split(r'^###\s+', (body or '').replace('\r\n', '\n'), flags=re.M)[1:]:
        title, _, val = part.partition('\n')
        k = FIELDS.get(title.strip())
        if k:
            val = val.strip()
            out[k] = '' if val == '_No response_' else val
    return out


def slugify(s, n=40):
    s = unicodedata.normalize('NFD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')[:n].rstrip('-')


def pick_license(text):
    """Licence de settings.json citée dans le texte, sans tenir compte du numéro de version ; sinon la première.
    La même règle que pickLicense dans tools/lib.mjs."""
    key = lambda l: re.sub(r'\s[\d.]+$', '', l).lower()
    found = [l for l in sorted(SETTINGS['licenses'], key=lambda l: -len(key(l))) if key(l) in (text or '').lower()]
    return (found or SETTINGS['licenses'])[0]


def day(iso):
    d = datetime.fromisoformat(iso[:10])
    return f"{d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]} {d.year}"


def osm(lat, lon):
    return f'https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=13/{lat}/{lon}'


def propose(event_path):
    with open(event_path, encoding='utf-8') as f:
        issue = json.load(f)['issue']
    n, login = issue['number'], issue['user']['login']
    gh_out = os.environ.get('GITHUB_OUTPUT')
    def output(k, v):
        line = k + '=' + re.sub(r'[\r\n]+', ' ', str(v)) + '\n'
        if gh_out:
            with open(gh_out, 'a', encoding='utf-8') as fh:
                fh.write(line)
        else:
            print(line, end='')
    def report(text, ok):
        with open(os.path.join(ROOT, 'report.md'), 'w', encoding='utf-8') as fh:
            fh.write(text)
        output('ok', 'true' if ok else 'false')

    f = parse_issue(issue.get('body'))
    if 'samples' not in f:
        return report("Ce message ne vient pas du formulaire « Proposer une campagne de plancton » : rien à vérifier.", False)
    errors = []
    name = (f.get('name') or '').strip()
    organization = (f.get('organization') or '').strip()
    if not name:
        errors.append('le nom de la sortie est vide.')
    if not organization:
        errors.append("l'organisation est vide.")
    proj = re.sub(r'\D', '', f.get('project') or '')
    if not proj:
        errors.append('numéro de projet EcoTaxa manquant (le nombre dans l’adresse du projet).')
    patterns = [l.strip().strip('`').strip() for l in (f.get('samples') or '').splitlines()]
    patterns = [re.sub(r'^[-*•]\s+', '', l) for l in patterns if l]
    if not patterns:
        errors.append('aucun échantillon donné.')
    if any(pat in ('*', '') for pat in patterns):
        errors.append('« * » seul prendrait tout le projet : donnez le début du nom des échantillons, par exemple « Lake_Bret_* ».')
    license = pick_license(f.get('license'))
    eco = {'project': int(proj) if proj else None, 'url': project_url(proj), 'vault': 'https://ecotaxa.obs-vlfr.fr/vault/',
           'samples': patterns, 'label': (f.get('label') or '').strip() or None, 'names': {}, 'fixes': {}, 'no_volume': []}
    head = '## Vérification automatique\n\n'
    if errors:
        return report(head + '\n'.join(f'- ❌ {e}' for e in errors) +
                      '\n\nModifiez cette issue (menu « … » puis « Edit ») : la vérification se relance toute seule.\n', False)

    # échantillons déjà publiés dans une autre campagne
    others = [c for c in plankton_campaigns() if c.get('issue') != n]
    taken = []
    try:
        for s in project_samples(eco['project']):
            if match(s['orig_id'], patterns) is None:
                continue
            for c in others:
                if int(c['ecotaxa']['project']) == eco['project'] and match(s['orig_id'], c['ecotaxa']['samples']) is not None:
                    taken.append(f"`{s['orig_id']}` (déjà dans « {c['name']} »)")
        if taken:
            raise Problem('ces échantillons sont déjà publiés : ' + ', '.join(taken))
        meta, rows, analytes, skipped = build(eco)
        title = api(f"projects/{eco['project']}").get('title') or f"n° {eco['project']}"
    except Problem as e:
        return report(head + f'- ❌ {e}.\n\nModifiez cette issue (menu « … » puis « Edit ») : la vérification se relance toute seule.\n', False)

    t0, t1 = meta[0]['time_utc'], meta[-1]['time_utc']
    dates = f'le {day(t0)}' if t0[:10] == t1[:10] else f'du {day(t0)} au {day(t1)}'
    intro = (f"Plancton récolté au filet {dates}, puis photographié au PlanktoScope : {len(meta)} échantillon"
             f"{'s' if len(meta) > 1 else ''}. Les images ont été triées sur EcoTaxa (projet {title}, n° {eco['project']}).")
    desc = (f.get('description') or '').strip()
    m = re.search(r'maille\D{0,15}(\d{1,4})\s*[µμu]m', desc, re.I)      # le site l'affiche pour comparer les sorties
    mesh = int(m.group(1)) if m else None
    slug = slugify(name)
    cid = f"{t0[:10]}-{slug}{'' if 'plancton' in slug else '-plancton'}"
    existing = os.path.join(CAMPAIGNS_DIR, cid, 'campaign.json')
    if os.path.isfile(existing):
        with open(existing, encoding='utf-8') as fh:
            if json.load(fh).get('issue') != n:
                cid += f'-{n}'
    camp = {
        'id': cid, 'name': name, 'organization': organization,
        'kind': 'plankton', 'method': 'imaging', 'converter': CONVERTER,
        'instrument': 'PlanktoScope (imagerie), tri des images sur EcoTaxa',
        'serial_number': None, 'calibration_date': None, 'matrix': 'plankton',
        'net_mesh_um': mesh,
        'analytes': analytes, 'groups': {v: GROUP[v] for v in analytes}, 'samples': meta,
        'ecotaxa': eco, 'license': license,
        'description': '\n\n'.join(x for x in (intro, COMMON_VALUES, desc) if x),
        'submitted_by': login, 'submitted_at': issue['created_at'], 'issue': n,
        'raw_file': None, 'original_name': None, 'checks': [],
    }
    write(camp, rows, CAMPAIGNS_DIR)

    pct = lambda m: f"{100 * m['images_validated'] / m['images_total']:.0f} %" if m['images_total'] else '–'
    table = '\n'.join(
        f"| {m['id']} | `{m['ecotaxa_sample']}` | {m['time_utc'].replace('T', ' ').replace('Z', '')} | "
        f"[{m['lat']:.4f}, {m['lon']:.4f}]({osm(m['lat'], m['lon'])}) | {m['images_total']} | {pct(m)} | {m['organisms_validated']} |"
        for m in meta)
    md = (head +
          f"✅ {len(meta)} échantillon{'s' if len(meta) > 1 else ''} trouvé{'s' if len(meta) > 1 else ''} sur le "
          f"[projet EcoTaxa {title}]({project_url(eco['project'])}), {len(rows)} valeurs, {len(analytes)} taxons.\n\n"
          "| Échantillon | Sur EcoTaxa | Première image (UTC) | Position | Images | Validées | Organismes comptés |\n"
          "|---|---|---|---|---|---|---|\n" + table + '\n\n' +
          (f"ℹ️ Sans organisme validé, laissés de côté pour l'instant : {', '.join(f'`{x}`' for x in skipped)}. "
           "Ils seront ajoutés par l'import quotidien quand des images seront validées.\n\n" if skipped else '') +
          "**À vérifier par le validateur** : que cette sortie a bien eu lieu (date, lieu, qui y était), que ces "
          "échantillons sont bien les siens sur EcoTaxa, et que les positions sont plausibles (liens de la carte). "
          "Une position ou un volume à corriger se règle dans `ecotaxa.fixes` et `ecotaxa.no_volume` du campaign.json. "
          + (f"Maille du filet lue dans la description : {mesh} µm (`net_mesh_um`).\n\n" if mesh else
             "Maille du filet non trouvée dans la description : à demander, puis à écrire en µm dans `net_mesh_um`.\n\n") +
          f"Les fichiers sont prêts dans `campaigns/{cid}/`. Ensuite, la campagne se met à jour chaque jour avec les "
          "nouvelles images validées sur EcoTaxa.\n")
    output('id', cid)
    output('branch', f'plancton/issue-{n}')
    output('author', login)
    output('author_id', issue['user']['id'])
    with open(os.path.join(ROOT, 'pr_title.txt'), 'w', encoding='utf-8') as fh:
        fh.write(f'Plancton : {name}')
    report(md, True)


if __name__ == '__main__':
    try:
        if '--issue' in sys.argv:
            propose(sys.argv[sys.argv.index('--issue') + 1])
        else:
            out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else CAMPAIGNS_DIR
            if not os.path.isdir(out):
                sys.exit(f'Dossier de sortie introuvable : {out}')
            camps = plankton_campaigns()
            for c in camps:
                update(c, out)
            covered = [c['ecotaxa'] for c in camps if int(c['ecotaxa']['project']) == HOME_PROJECT]
            free = [s for s in project_samples(HOME_PROJECT)
                    if not any(match(s['orig_id'], e['samples']) is not None for e in covered)]
            # seuls ceux qui ont au moins une image vérifiée peuvent être proposés : les autres attendent
            stats = {x['sample_id']: x for x in api('sample_set/taxo_stats?sample_ids=' + ','.join(str(s['sampleid']) for s in free))} if free else {}
            orphans = sorted(s['orig_id'] for s in free if stats.get(s['sampleid'], {}).get('nb_validated'))
            waiting = sorted(s['orig_id'] for s in free if not stats.get(s['sampleid'], {}).get('nb_validated'))
            if orphans:
                print('Échantillons EcoTaxa rattachés à aucune campagne :', ', '.join(orphans))
            if waiting:
                print('Sans campagne ni image vérifiée (signalés quand une image le sera) :', ', '.join(waiting))
            if '--orphans' in sys.argv:
                # un nom par ligne, pour l'import quotidien qui les signale dans une issue
                with open(sys.argv[sys.argv.index('--orphans') + 1], 'w', encoding='utf-8', newline='\n') as f:
                    f.writelines(o + '\n' for o in orphans)
    except Problem as e:
        sys.exit(f'Erreur : {e}')
