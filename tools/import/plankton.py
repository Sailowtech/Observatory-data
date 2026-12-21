"""Convertit des échantillons de plancton imagés au PlanktoScope et triés sur EcoTaxa en campagnes Observatory.

Source : projet EcoTaxa « Sailowtech_Lake » (n° 16120), lu par l'API publique d'EcoTaxa (pas besoin de compte).
Seuls les objets VALIDÉS par une personne sont pris : les classes prédites par l'ordinateur et non relues
ne sont pas assez fiables pour être publiées comme données.

Valeur publiée pour chaque taxon d'un échantillon : sa part (%) parmi les organismes validés de l'échantillon
(bulles, reflets, détritus et images floues exclus). Le nombre d'images, la part validée et le volume filtré
sont dans la fiche de l'échantillon (campaign.json, samples).

Ce script est dans le dépôt de données (tools/import/plankton.py) : chaque campagne qu'il produit le cite
dans son champ « converter », et l'onglet Reproduire du site donne le lien. Il n'a besoin que de Python 3
(bibliothèque standard) et d'une connexion internet.

Usage, depuis la racine du dépôt de données :
        python tools/import/plankton.py                 réécrit campaigns/<id>/ pour chaque campagne de CAMPAIGNS
        python tools/import/plankton.py --out DOSSIER   écrit ailleurs (pour comparer avant de remplacer)
        python tools/import/plankton.py catalogue       affiche les entrées à mettre dans variables.json
        --orphans FICHIER                               écrit aussi les échantillons rattachés à aucune campagne
"""
import json, os, sys, csv, urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta

API = 'https://ecotaxa.obs-vlfr.fr/api/'
PROJECT = 16120
PROJECT_URL = f'https://ecotaxa.obs-vlfr.fr/prj/{PROJECT}'
IMAGES_PER_TAXON = 3
CONVERTER = 'tools/import/plankton.py'

COMMON_VALUES = (
    "Valeurs : part de chaque taxon parmi les organismes dont la classe a été validée par une personne "
    "(bulles, reflets, détritus et images floues exclus). Les classes proposées par l'ordinateur et non relues "
    "ne sont pas comptées : la part d'images validées varie selon l'échantillon et figure dans sa fiche. "
    "Ce sont des proportions, pas des concentrations.")

# Une entrée par campagne publiée. fix : id -> (lat, lon, note) ; no_volume : ids dont le volume EcoTaxa est écarté.
CAMPAIGNS = [
    {
        'id': '2025-02-10-alpine-lake-2025-plancton',
        'name': 'Alpine Lake 2025 – plancton du Haut-Lac au PlanktoScope',
        'keep': lambda o: o.startswith('Leman feb_') or o.startswith('AL2_2025_'),
        'short': lambda o: o.replace('Leman feb_', '').replace('AL2_2025_', ''),
        'description': lambda t0, t1, n: (
            f"Plancton récolté au filet pendant l'Alpine Lake 2025 (du {t0.rsplit(' ', 2)[0]} au {t1}), dans le Haut-Lac, depuis le bateau LV1, "
            f"puis photographié au PlanktoScope : {n} échantillons. Les images ont été triées sur EcoTaxa "
            f"(projet Sailowtech_Lake, n° {PROJECT}).\n\n" + COMMON_VALUES + "\n\n"
            "Filet de 32 cm de diamètre, maille 20 µm (récolte jusqu'à 200 µm), traits de surface d'environ 10 minutes."),
        # fiche de terrain planktosocope_metadonnées_02-2025.xlsx, onglet Alpine Lake-Fev2025
        'fix': {'G2': (46.4586162, 6.6465089,
                       "Position de fin du trait : celle du début (46.27013, 6.43683 dans la fiche de terrain, "
                       "46.2701, 6.4268 sur EcoTaxa) tombe à terre, sous Thonon, faute de frappe probable. "
                       "Volume filtré non donné : celui d'EcoTaxa (2 165 m³) vient de cette position fausse.")},
        'no_volume': {'G2'},
    },
    {
        'id': '2025-05-18-lac-de-bret-plancton',
        'name': 'Lac de Bret – plancton au PlanktoScope',
        'keep': lambda o: o.startswith('Lake_Bret_'),
        'short': lambda o: o.replace('Lake_Bret_', 'Bret '),
        'description': lambda t0, t1, n: (
            f"Plancton récolté au filet le {t0} au lac de Bret (Puidoux), depuis un paddle, puis photographié au "
            f"PlanktoScope : {n} échantillons. Les images ont été triées sur EcoTaxa (projet Sailowtech_Lake, n° {PROJECT}).\n\n"
            + COMMON_VALUES + "\n\n"
            "Très peu d'images de ces échantillons ont été vérifiées pour l'instant (environ 1 %) : les parts reposent sur "
            "peu d'organismes, à lire avec prudence. Elles seront complétées quand le tri avancera sur EcoTaxa.\n\n"
            "Filet de 32 cm de diamètre, maille 20 µm (récolte jusqu'à 200 µm), traits d'environ 3 minutes. Secchi : 1,5 m."),
        'fix': {},
        # un seul des trois échantillons a un volume sur EcoTaxa (34,8 m³), sans rapport avec un trait de 3 min à 1 nœud
        'no_volume': {'Bret 1', 'Bret 2', 'Bret 3'},
    },
]

# Classe EcoTaxa -> variable du catalogue Observatory (None = pas un organisme, exclu)
TAXA = {
    28208: 'asterionella', 55540: 'fragilaria_crotonensis', 28290: 'aulacoseira', 28189: 'diatoma',
    55482: 'diatoma_tenuis', 28117: 'tabellaria',
    17572: 'dinobryon', 17562: 'uroglena', 17605: 'mallomonas', 13673: 'synurales',
    85708: 'ceratium', 31777: 'gymnodinium', 93566: 'dinoflagellate_other', 93567: 'dinoflagellate_other',
    12461: 'staurastrum', 15230: 'pediastrum',
    94601: 'zooplankton',
    85060: None, 93724: None, 93733: None, 93738: None, 93755: None,   # bulle, filament, flou, agrégats, reflet
}
GROUP = {'asterionella': 'Diatomées', 'fragilaria_crotonensis': 'Diatomées', 'aulacoseira': 'Diatomées', 'diatoma': 'Diatomées',
         'diatoma_tenuis': 'Diatomées', 'tabellaria': 'Diatomées', 'dinobryon': 'Chrysophycées', 'uroglena': 'Chrysophycées',
         'mallomonas': 'Chrysophycées', 'synurales': 'Chrysophycées', 'ceratium': 'Dinoflagellés', 'gymnodinium': 'Dinoflagellés',
         'dinoflagellate_other': 'Dinoflagellés', 'staurastrum': 'Algues vertes', 'pediastrum': 'Algues vertes', 'zooplankton': 'Zooplancton'}
LABEL = {'asterionella': 'Asterionella', 'fragilaria_crotonensis': 'Fragilaria crotonensis', 'aulacoseira': 'Aulacoseira',
         'diatoma': 'Diatoma', 'diatoma_tenuis': 'Diatoma tenuis', 'tabellaria': 'Tabellaria', 'dinobryon': 'Dinobryon',
         'uroglena': 'Uroglena', 'mallomonas': 'Mallomonas', 'synurales': 'Synurales (autres)', 'ceratium': 'Ceratium',
         'gymnodinium': 'Gymnodinium', 'dinoflagellate_other': 'Autres dinoflagellés', 'staurastrum': 'Staurastrum',
         'pediastrum': 'Pediastrum', 'zooplankton': 'Zooplancton'}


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


def objects(sample_id, status):
    """Tous les objets d'un échantillon ayant ce statut (V validé, P prédit, D douteux)."""
    fields = 'obj.objdate,obj.objtime,obj.classif_id,img.file_name'
    out, start = [], 0
    while True:
        r = api(f'object_set/{PROJECT}/query?window_start={start}&window_size=5000&fields={fields}',
                {'statusfilter': status, 'samples': str(sample_id)})
        out += [dict(zip(['id', 'date', 'time', 'taxon', 'img'], [oid] + d)) for oid, d in zip(r['object_ids'], r['details'])]
        start += 5000
        if start >= r['total_ids']:
            return out


def campaign(spec, all_samples, out_dir):
    samples = [s for s in all_samples if spec['keep'](s['orig_id'])]
    stats = {x['sample_id']: x for x in api('sample_set/taxo_stats?sample_ids=' + ','.join(str(s['sampleid']) for s in samples))}
    rows, meta, seen_taxa = [], [], set()
    for s in samples:
        d = api(f"sample/{s['sampleid']}")
        fc = d['free_columns']
        V = objects(s['sampleid'], 'V')
        unknown = {o['taxon'] for o in V} - set(TAXA)
        if unknown:
            sys.exit(f"{s['orig_id']} : classes EcoTaxa inconnues {unknown}, à ajouter dans TAXA")
        living = [o for o in V if TAXA[o['taxon']]]
        if not living:
            print(f"{s['orig_id']} : aucun organisme validé, échantillon laissé de côté")
            continue
        n = Counter(TAXA[o['taxon']] for o in living)
        st = stats[s['sampleid']]
        total = st['nb_validated'] + st['nb_predicted'] + st['nb_dubious']
        first = min((o['date'], o['time'] or '00:00:00') for o in V)
        tu = swiss_to_utc(*first).strftime('%Y-%m-%dT%H:%M:%SZ')
        sid = spec['short'](s['orig_id'])
        lat, lon, note = spec['fix'].get(sid, (d['latitude'], d['longitude'], None))
        imgs = defaultdict(list)
        for o in sorted(living, key=lambda o: o['id']):
            v = TAXA[o['taxon']]
            if len(imgs[v]) < IMAGES_PER_TAXON:
                imgs[v].append({'object': o['id'], 'file': o['img']})
        for v, k in sorted(n.items(), key=lambda x: -x[1]):
            seen_taxa.add(v)
            rows.append([tu, lat, lon, '', v, round(100 * k / len(living), 2), '%', 1, sid])
        num = lambda x: float(x) if x not in (None, '') else None
        meta.append({
            'id': sid, 'ecotaxa_sample': s['orig_id'], 'time_utc': tu, 'lat': lat, 'lon': lon,
            'images_total': total, 'images_validated': st['nb_validated'], 'organisms_validated': len(living),
            'volume_filtered_l': None if sid in spec['no_volume'] else num(fc.get('total_volume')),
            'net_opening_mm': num(fc.get('gear_net_opening')), 'boat_speed_kn': num(fc.get('speed_through_water')),
            'images': dict(imgs), 'note': note,
        })
        print(f"{sid:8} {tu}  {len(living):5} organismes validés sur {total:6} images ({100 * st['nb_validated'] / total:.0f} % validées)")
    meta.sort(key=lambda m: (m['time_utc'], m['id']))
    rows.sort(key=lambda r: (r[0], r[8], -r[5]))
    analytes = [v for v in LABEL if v in seen_taxa]
    MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']
    jour = lambda iso: (lambda d: f"{d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]} {d.year}")(datetime.fromisoformat(iso[:10]))
    t0, t1 = jour(meta[0]['time_utc']), jour(meta[-1]['time_utc'])
    camp = {
        'id': spec['id'], 'name': spec['name'], 'organization': 'Sailowtech',
        'kind': 'plankton', 'method': 'imaging', 'converter': CONVERTER,
        'instrument': 'PlanktoScope (imagerie), tri des images sur EcoTaxa',
        'serial_number': None, 'calibration_date': None,
        'matrix': 'plankton',
        'analytes': analytes,
        'groups': {v: GROUP[v] for v in analytes},
        'samples': meta,
        'ecotaxa': {'project': PROJECT, 'url': PROJECT_URL, 'vault': 'https://ecotaxa.obs-vlfr.fr/vault/'},
        'license': 'CC BY 4.0',
        'description': spec['description'](t0, t1, len(meta)),
        'submitted_by': None,
        'submitted_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'issue': None, 'raw_file': None, 'original_name': None, 'checks': [],
    }
    d = os.path.join(out_dir, spec['id'])
    os.makedirs(d, exist_ok=True)
    # date de première publication : gardée d'une exécution à l'autre, pour que le
    # fichier ne change que si les données d'EcoTaxa ont changé (import quotidien)
    try:
        with open(os.path.join(d, 'campaign.json'), encoding='utf-8') as f:
            camp['submitted_at'] = json.load(f).get('submitted_at') or camp['submitted_at']
    except (OSError, ValueError):
        pass
    with open(os.path.join(d, 'campaign.json'), 'w', encoding='utf-8') as f:
        f.write(json.dumps(camp, ensure_ascii=False, indent=2) + '\n')
    with open(os.path.join(d, 'data.csv'), 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['time_utc', 'lat', 'lon', 'depth_m', 'variable', 'value', 'unit', 'quality_flag', 'instrument_id'])
        w.writerows(rows)
    print(f"{spec['id']}: {len(rows)} valeurs, {len(meta)} échantillons, {len(analytes)} taxons\n")


# Entrées à ajouter au catalogue (variables.json du dépôt de données)
def catalogue():
    return [{'name': v, 'label': LABEL[v], 'unit': '%', 'min_value': 0, 'max_value': 100, 'max_step': None,
             'medium': 'sample', 'group': 'Plancton', 'taxon_group': GROUP[v]} for v in LABEL]


if __name__ == '__main__':
    if sys.argv[1:] == ['catalogue']:
        print(json.dumps(catalogue(), ensure_ascii=False, indent=2))
    else:
        # par défaut, campaigns/ du dépôt (le script est dans tools/import/)
        here = os.path.dirname(os.path.abspath(__file__))
        out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else os.path.join(here, '..', '..', 'campaigns')
        if not os.path.isdir(out):
            sys.exit(f'Dossier de sortie introuvable : {out}')
        all_samples = api(f'samples/search?project_ids={PROJECT}&id_pattern=')
        for spec in CAMPAIGNS:
            campaign(spec, all_samples, out)
        orphans = [s['orig_id'] for s in all_samples if not any(c['keep'](s['orig_id']) for c in CAMPAIGNS)]
        if orphans:
            print('Échantillons EcoTaxa rattachés à aucune campagne (à ajouter dans CAMPAIGNS) :', ', '.join(sorted(orphans)))
        if '--orphans' in sys.argv:
            # un nom par ligne, pour l'import quotidien qui les signale dans une issue
            with open(sys.argv[sys.argv.index('--orphans') + 1], 'w', encoding='utf-8', newline='\n') as f:
                f.writelines(o + '\n' for o in sorted(orphans))
