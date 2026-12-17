# Données du Sailowtech Observatory

Les mesures publiées sur le [Sailowtech Observatory](https://sailowtech.github.io/Observatory/) :
campagnes (profils CTD, trajets) et stations en continu (météo, CO2), sur le Léman.

Tout ce qui est dans la branche `main` a été vérifié automatiquement et relu par un validateur.
Chaque ajout reste dans l'historique : qui l'a proposé, qui l'a validé, et quand.

## Contenu

```
variables.json                       catalogue : nom, unité, plage plausible, saut maximal
zones.json                           zones connues (une position hors zone déclenche un avertissement)
sites.json                           lieux suivis régulièrement (nom, centre, rayon en m) : le site regroupe les mesures faites dans leur rayon
campaigns/<id>/campaign.json         informations : instrument, étalonnage, licence, vérifications
                                     (kind sample : échantillons analysés en laboratoire, avec analytes = composés recherchés,
                                      samples = fiche de chaque échantillon ; instrument_id = identifiant de l'échantillon)
campaigns/<id>/data.csv              mesures au format standard
campaigns/<id>/original.csv          fichier tel qu'il a été déposé
campaigns/<id>/route.csv             facultatif : route du bateau (leg,time_utc,lat,lon,source = gps ou reconstruit)
stations/<nom>/station.json          position, instruments et leurs étalonnages
stations/<nom>/data/AAAA-MM.csv      mesures brutes envoyées par la station
stations/<nom>/flags.csv             périodes écartées par un validateur
tools/                               scripts des Actions
```

Format standard d'une campagne (une ligne par mesure, heures en UTC) :

```
time_utc,lat,lon,depth_m,variable,value,unit,quality_flag,instrument_id
2026-07-14T08:40:00Z,46.488,6.63,12.5,temperature,21.84,°C,1,CTD-SLT-01
```

Drapeau qualité : **1** bon, **3** douteux, **4** mauvais.

## Utiliser les données

Les données validées sont publiées (avec le contrôle qualité des stations) à
`https://sailowtech.github.io/Observatory-data/` ; `index.json` liste tout. Exemples Python dans le
README du site. Licence propre à chaque jeu de données (CC BY 4.0 ou CC0 1.0), indiquée dans son
`campaign.json` ou `station.json`.

## Proposer des mesures

Page **Contribuer** du site : elle vérifie le fichier et ouvre le formulaire GitHub déjà rempli.
On peut aussi ouvrir directement le formulaire *Proposer des mesures* dans l'onglet Issues.

1. Le robot (`.github/workflows/contribution.yml`) lit le formulaire, vérifie le fichier avec les
   mêmes règles que le site et répond dans l'issue.
2. Si tout est bon, il ouvre une **pull request** qui ajoute `campaigns/<id>/`. Le contributeur est
   cité dans la pull request et comme co-auteur du commit.
3. Un **validateur** relit et clique sur *Merge*. L'issue se ferme, et la campagne apparaît sur le
   site environ une minute après.

En cas d'erreur, le contributeur modifie son issue : la vérification se relance.

## Valider

Les validateurs sont les membres de l'équipe GitHub qui ont le droit d'écriture sur ce dépôt.

- **Une contribution** : onglet *Pull requests*, lire le résumé des vérifications et les fichiers
  (*Files changed*), puis *Merge* ou un commentaire pour demander une correction.
- **Écarter une période d'une station** : depuis la fiche de la station sur le site,
  *Écarter une période*, qui ouvre `flags.csv` sur GitHub avec la ligne prête :

  ```
  t0,t1,variable,flag,reason
  2026-12-10T06:00:00Z,2026-12-10T14:00:00Z,humidity,4,capteur couvert de neige
  ```

  `variable` vide = toutes les grandeurs de la station. `flag` 1 rétablit des mesures.
- **Ajouter une station ou un instrument** : créer ou modifier `stations/<nom>/station.json` dans
  une pull request :

  ```json
  {
    "name": "Station météo EPFL",
    "kind": "fixed",
    "lat": 46.518, "lon": 6.566, "elevation_m": 375,
    "organization": "Sailowtech",
    "description": "Sur la rive, capteurs à 2 m du sol.",
    "license": "CC BY 4.0",
    "interval_s": 600,
    "deployments": [
      { "instrument": "Station météo Sailowtech v1", "serial_number": "MET-01", "calibration_date": "2026-09-20",
        "variables": ["air_temperature", "humidity", "air_pressure", "wind_speed"], "height_m": 2,
        "notes": "Installation initiale.", "started_at": "2026-10-15T00:00:00Z", "ended_at": null }
    ]
  }
  ```

  Pour le bateau : `"kind": "mobile"`, sans `lat`/`lon` ; la position vient de chaque mesure.
  Quand un capteur est changé ou réétalonné, on met `ended_at` à l'ancien et on ajoute le nouveau :
  chaque mesure reste liée à l'étalonnage valable à son heure.

Chaque pull request ouverte à la main est vérifiée par `.github/workflows/verify.yml` : elle ne
doit toucher qu'aux dossiers de données, et chaque fichier doit être lisible.

## Mise en route (une seule fois, par un administrateur)

1. **Dépôt public** (nécessaire pour Pages avec une organisation gratuite).
2. **Settings > Pages** : *Source* = **GitHub Actions**. Puis onglet *Actions* > *Publication* >
   *Run workflow* pour la première publication.
3. **Settings > Actions > General** : *Workflow permissions* = **Read and write permissions**, et
   cocher **Allow GitHub Actions to create and approve pull requests**. Si la case est grisée,
   l'activer d'abord au niveau de l'organisation (*Organization settings > Actions > General*).
4. **Labels** : créer `contribution` et `signalement` (onglet *Issues > Labels*).
5. **Équipe des validateurs** : *Organization > Teams > New team* « validateurs », puis dans ce
   dépôt *Settings > Collaborators and teams* : rôle **Write**. Les validateurs n'ont pas besoin
   de droits sur le dépôt du site.
6. **Protéger `main`** : *Settings > Rules > Rulesets > New branch ruleset*, cible `main` :
   - *Require a pull request before merging*, **1 approbation** (et *Dismiss stale approvals*) ;
   - *Require status checks to pass* : ajouter `verification` ;
   - *Block force pushes* ;
   - *Bypass list* : **Deploy keys** (pour que les stations envoient sans pull request) et les
     administrateurs du dépôt (pour modifier les outils).
7. **Stations** : une clé de déploiement par appareil, avec écriture (voir le README du site).
8. Optionnel : relier le dépôt à [Zenodo](https://zenodo.org) (*GitHub* dans les réglages Zenodo)
   pour obtenir un DOI à chaque version publiée (*Releases*).

Si le site est ailleurs que `Sailowtech/Observatory`, définir la variable de dépôt `SITE_REPO`
(*Settings > Secrets and variables > Actions > Variables*).

## En local

Avec Node 20 et le dépôt du site cloné à côté (`../Observatory`) :

```
node tools/build.mjs                 # prépare _site/ comme la publication
node tools/verify.mjs origin/main    # vérifie la branche courante comme une pull request
```
