# Sailowtech Observatory data

The measurements published on the [Sailowtech Observatory](https://sailowtech.github.io/Observatory/):
campaigns (CTD profiles, tracks, lab samples, plankton) and continuous stations (weather, CO2), on Lake Geneva.

Every campaign on the `main` branch has been checked automatically and reviewed by a validator;
station measurements arrive automatically and go through quality control at publication.
Every change stays in the history: who proposed it, who validated it, and when.
How the repository is protected is described in [Security and permissions](#security-and-permissions).

## Content

```
settings.json                        our EcoTaxa project and the licences offered in the forms
variables.json                       catalogue: French and English names (label_en when it differs), unit, plausible range,
                                     largest jump; for plankton, the group and the EcoTaxa class numbers (ecotaxa)
zones.json                           known areas (a position outside them triggers a warning)
sites.json                           regularly monitored sites (name, centre, radius in m): the site groups the measurements (CTD profiles, samples, plankton) taken within their radius
sectors.json                         parts of a lake (name, zone, polygon): they only group the measurements on the wide map;
                                     polygons must not overlap
                                     (in both files, `label` places the label on the water; in zones.json, `group` gathers
                                     several lakes under one label, such as Suisse, on the widest map;
                                     `name_en` and `group_en` are the English names)
campaigns/<id>/campaign.json         information: instrument, calibration, licence, checks
                                     (kind sample: samples analysed in a laboratory, with analytes = compounds looked for,
                                      samples = sheet of each sample; instrument_id = the sample's identifier;
                                      kind plankton: the same, for plankton imaged with the PlanktoScope and sorted on EcoTaxa,
                                      values = % of each taxon among the organisms checked by a person;
                                      ecotaxa = project, samples it takes, position fixes: see "Plankton from EcoTaxa")
campaigns/<id>/data.csv              measurements in the standard format
campaigns/<id>/original.csv          the file as it was submitted
campaigns/<id>/route.csv             optional: the boat's route (leg,time_utc,lat,lon,source = gps or reconstruit)
stations/<name>/station.json         position, instruments and their calibrations
stations/<name>/data/YYYY-MM.csv     raw measurements sent by the station
stations/<name>/flags.csv            periods set aside by a validator
tools/                               scripts of the Actions
tools/import/plankton.py             rebuilds the plankton campaigns from EcoTaxa (Python 3, no account needed)
.github/workflows/                   contribution bot, check of pull requests, publication
.github/CODEOWNERS                   files that only administrators may approve changes to
```

Standard format of a campaign (one row per measurement, times in UTC):

```
time_utc,lat,lon,depth_m,variable,value,unit,quality_flag,instrument_id
2026-07-14T08:40:00Z,46.488,6.63,12.5,temperature,21.84,°C,1,CTD-SLT-01
```

Quality flag: **1** good, **3** doubtful, **4** bad.

Each list is written once, here; the site and the scripts read it. The GitHub forms cannot: they repeat the
EcoTaxa project number and the licences of `settings.json`. `tools/lists.mjs` compares them, and stops the
publication if one was forgotten.

## Using the data

Validated data are published (with the stations' quality control) at
`https://sailowtech.github.io/Observatory-data/`; `index.json` lists everything. Python examples are in
the site's README. Each dataset has its own licence (CC BY 4.0 or CC0 1.0), given in its
`campaign.json` or `station.json`.

## Submitting measurements

The site's **Contribute** page checks the file and opens the GitHub form already filled in.
The *Proposer des mesures* form can also be opened directly from the Issues tab.

1. The bot (`.github/workflows/contribution.yml`) reads the form, checks the file with the
   same rules as the site and replies in the issue.
2. If everything is fine, it opens a **pull request** that adds `campaigns/<id>/`. The contributor is
   credited in the pull request and as co-author of the commit.
3. A **validator** reviews it and clicks *Merge*. The issue closes, and the campaign appears on the
   site about a minute later.

If there is an error, the contributor edits their issue: the check runs again.

**Plankton** sorted on EcoTaxa goes through its own form, *Proposer une campagne de plancton*
(Issues tab > *New issue*): the outing's name, the EcoTaxa project and sample names, a description.
The bot (`proposition-plancton.yml`) reads the samples on EcoTaxa and replies with a table (date,
position on a map, images, share checked), then opens a pull request in the same way. See
[Plankton from EcoTaxa](#plankton-from-ecotaxa).

The GitHub forms and the bot's messages are in French, the association's working language.

## Validating

Validators are the members of the `validateurs` GitHub team, which has write access to this repository.
They review and merge data; changes to the tools need an administrator (see below).

- **A contribution**: *Pull requests* tab, read the summary of the checks and the files
  (*Files changed*), then *Merge*, or a comment to ask for a fix.
- **Setting aside a period of a station**: from the station's page on the site,
  *Set a period aside*, which opens `flags.csv` on GitHub with the line ready:

  ```
  t0,t1,variable,flag,reason
  2026-12-10T06:00:00Z,2026-12-10T14:00:00Z,humidity,4,sensor covered in snow
  ```

  Empty `variable` = all the station's quantities. `flag` 1 restores measurements.
- **Naming the people behind a campaign**: add `"authors": ["Sanchez Jaquet, K."]` to its `campaign.json` (optional,
  written as in a citation). They come before the organisation in the text of the *Cite* button.
- **Adding a station or an instrument**: create or edit `stations/<name>/station.json` in
  a pull request:

  ```json
  {
    "name": "Station météo EPFL",
    "kind": "fixed",
    "lat": 46.518, "lon": 6.566, "elevation_m": 375,
    "organization": "Sailowtech",
    "description": "On the shore, sensors 2 m above the ground.",
    "license": "CC BY 4.0",
    "interval_s": 600,
    "deployments": [
      { "instrument": "Station météo Sailowtech v1", "serial_number": "MET-01", "calibration_date": "2026-09-20",
        "variables": ["air_temperature", "humidity", "air_pressure", "wind_speed"], "height_m": 2,
        "notes": "First installation.", "started_at": "2026-10-15T00:00:00Z", "ended_at": null }
    ]
  }
  ```

  For the boat: `"kind": "mobile"`, without `lat`/`lon`; the position comes from each measurement.
  When a sensor is replaced or recalibrated, set `ended_at` on the old one and add the new one:
  each measurement stays linked to the calibration valid at its time.

Each pull request opened by hand is checked by `.github/workflows/verify.yml`: it must
only touch the data folders, and every file must be readable.

## Security and permissions

The data are only worth something if nobody can change them silently. The protection rests on
GitHub's own mechanisms, set up once (see [Setup](#setup-once-by-an-administrator)).

### Who can do what

| | Data (`campaigns/`, `stations/`) | Tools, catalogue, README | Repository settings |
|---|---|---|---|
| Anyone (contributor) | proposes through the form (an issue) | no | no |
| Contribution bot | opens a pull request adding only `campaigns/<id>/` | no | no |
| Validator (`validateurs`, Write) | approves and merges once the check is green | can propose; an administrator must approve | no |
| Station (deploy key) | pushes its measurements directly to `main` | no (its script only writes its own folder) | no |
| Administrator (`observatory-admins`) | everything, without review if needed | everything | everything |

### The layers

1. **Protected `main`** (ruleset on the default branch). Nobody writes to `main` directly, except the
   bypass list. A change goes through a pull request that needs:
   - **1 approval** from someone other than its author (GitHub never lets you approve your own
     pull request);
   - the **`verification`** status check in green, accepted only when reported by **GitHub Actions**
     (a status posted by another tool does not count);
   - an approval from **`observatory-admins`** if it touches a file listed in `.github/CODEOWNERS`.

   Bypass list: the **`observatory-admins`** team (to push tools directly) and **Deploy keys**
   (stations push every hour without a pull request). Organisation and repository admin roles are
   not in it: who can bypass is decided by the team's membership.
2. **History ruleset**, separate, with an **empty bypass list**: *Block force pushes* and
   *Restrict deletions* on `main`. Nobody, administrators included, can rewrite or delete the
   history without first disabling this rule on purpose (which is recorded in the organisation's
   audit log).
3. **The check** (`tools/verify.mjs`, run by `verify.yml` on every pull request). It refuses any file
   outside the data folders (tools, workflows, catalogue, README) and checks that every data file is
   readable: format, dates, units against the catalogue, positions in a known area. A broken
   `campaign.json` would otherwise make the whole publication fail.
4. **Code owners** (`.github/CODEOWNERS`). `.github/`, `tools/`, `settings.json`, `variables.json`, `zones.json`,
   `sites.json`, `sectors.json`, `README.md`, `.gitignore` and `LICENSE` belong to `observatory-admins`. Without it, a validator
   could change a script *and* the check in the same pull request (the check runs the version of
   `verify.mjs` contained in the pull request), and a second validator could approve it. With it, an
   administrator must approve. The data folders have no owner: validators handle them alone.
   CODEOWNERS only names people, teams or e-mails, not roles: that is why the team exists.
5. **The bots** (`contribution.yml`; `proposition-plancton.yml` for plankton proposals and
   `plankton.yml` for the daily plankton import, which only write plankton campaigns and open a pull
   request the same way; the issue's content is read by `tools/import/plankton.py` from the event file).
   **Contribution bot.** Its token (`GITHUB_TOKEN`) is created for each run
   and expires with it, is valid for this repository only, and cannot edit workflows. The bot only
   adds `campaigns/<id>/` on its own branch and opens a pull request; it reports the `verification`
   status itself, because a pull request opened with `GITHUB_TOKEN` does not trigger `verify.yml`.
   The issue's content is read from the event file by `tools/contribution.mjs`, never inserted into a
   shell command. Opening pull requests requires *Allow GitHub Actions to create and approve pull
   requests* (the bot never approves: a validator does).
6. **Stations.** One deploy key per device, with write access, limited to this repository. A lost
   device: delete its key, nothing else is affected. Their measurements are not reviewed before
   publication: quality control flags them at publication (bad: outside the plausible range;
   doubtful: sudden jump or stuck value), and a validator sets a faulty period aside in `flags.csv`.
7. **Publication** (`publish.yml`) only reads `main`, so only what went through the steps above, and
   its token can only read the repository and deploy Pages.
8. **History.** Every change is a commit: any earlier version of a file can be recovered, and a
   mistake is undone by reverting the commit.

### What remains to keep in mind

- **Administrators can do everything** (they are in the bypass list, and organisation owners can
  edit the rules). Keep the `observatory-admins` team small and turn on two-factor authentication
  on those accounts.
- **The site repository is trusted.** The three workflows download `js/csv.js` from the `main`
  branch of `Sailowtech/Observatory` (`SITE_REPO`) and run it: whoever can push there can change the
  checks, and code in that file runs with the workflow's token. As long as only administrators
  write to the site repository, this adds no risk. If others get write access, protect its `main`
  the same way (pull request, approval, `js/csv.js` owned by `observatory-admins`).
- **Backups.** The history is on GitHub only. Linking the repository to Zenodo (setup step 9) keeps a
  copy of each release outside GitHub, with a DOI.

## Setup (once, by an administrator)

1. **Public repository** (needed for Pages with a free organisation).
2. **Settings > Pages**: *Source* = **GitHub Actions**. Then *Actions* tab > *Publication* >
   *Run workflow* for the first publication.
3. **Actions permissions**, first at the organisation level (*Organization settings > Actions >
   General*), then in this repository (*Settings > Actions > General*):
   - *Actions permissions*: allow all actions, or at least those created by GitHub (the workflows
     only use `actions/*`);
   - *Workflow permissions* = **Read and write permissions**, and tick **Allow GitHub Actions to
     create and approve pull requests**. The box stays greyed out in the repository until it is
     ticked for the organisation.
4. **Labels**: create `contribution`, `plancton` and `signalement` (*Issues > Labels* tab).
5. **Teams** (*Organization > Teams > New team*, visibility *Visible*), then in this repository
   *Settings > Collaborators and teams*:
   - `validateurs`: **Write** role. Validators need no rights on the site repository.
   - `observatory-admins`: **Admin** role (at least **Write**, otherwise GitHub ignores it in
     CODEOWNERS). Its members approve tool changes and can bypass the protection.
6. **Protect `main`**: *Settings > Rules > Rulesets > New branch ruleset*, *Enforcement status* =
   **Active**, target: *Include default branch*:
   - *Require a pull request before merging*: **1 approval**, *Dismiss stale approvals*, and
     **Require review from Code Owners**;
   - *Require status checks to pass*: add `verification`, source **GitHub Actions**. GitHub only
     offers checks it has seen in the last 7 days: open one pull request first (it may fail, it only
     needs to run), then add the check and close the pull request;
   - *Block force pushes*;
   - *Bypass list*: the **`observatory-admins`** team (mode *Always*) and **Deploy keys**. Nothing else.
7. **History rule**: a second branch ruleset on the default branch with only **Restrict deletions**
   and **Block force pushes**, and an **empty** bypass list.
8. **Stations**: one deploy key per device, with **Allow write access** (*Settings > Deploy keys*;
   see the site's README for the device side). If *Add deploy key* is greyed out, deploy keys are
   disabled in the organisation's settings.
9. Optional: link the repository to [Zenodo](https://zenodo.org) (*GitHub* in the Zenodo settings)
   to archive each release outside GitHub and get a DOI for it (*Releases*).

To check the code owners after a change to the file or the teams, open `.github/CODEOWNERS` on
GitHub: errors (unknown team, team without access) are shown above the file.

If the site is somewhere other than `Sailowtech/Observatory`, set the repository variable `SITE_REPO`
(*Settings > Secrets and variables > Actions > Variables*).

## Rebuilding a campaign from its source

A campaign whose `campaign.json` has a `converter` field was built by that script, from a public source
(its *Reproduce* tab on the site gives the link).

```
python tools/import/plankton.py                 # rewrites every plankton campaign from EcoTaxa
python tools/import/plankton.py --out /tmp/pk   # writes elsewhere, to compare first
```

### Plankton from EcoTaxa

Only the images whose class was **checked by a person** on EcoTaxa are counted; the computer's
predictions are not published. Each plankton campaign describes its own samples in the `ecotaxa`
block of its `campaign.json`, written by people and editable by validators in a pull request:

```json
"ecotaxa": {
  "project": 16120,
  "samples": ["Lake_Bret_*"],
  "label": "Bret",
  "names": { "Lake_Bret_1": "Bret 25-1", "Lake_Bret_2": "Bret 25-2" },
  "fixes": { "Bret 25-2": { "lat": 46.517, "lon": 6.774, "note": "position on EcoTaxa wrong, taken from the field sheet" } },
  "no_volume": ["Bret 25-1"]
}
```

- `samples`: names of the samples on EcoTaxa; `Name*` takes all those starting with `Name`.
- `names`: the name shown for each sample: lake, year, number within that year (`Bret 25-1`). The next outing of the
  year on the same lake carries on the numbering. The EcoTaxa name stays in the sample panel.
- `label`: for samples missing from `names`, shown before the end of their EcoTaxa name.
- `fixes`: by shown name, corrected positions (`lat`, `lon`, `note`), what EcoTaxa lacks (`volume_filtered_l`, `volume_concentrated_ml`, `net_opening_mm`), or `sorting` (`{ "fr": "…", "en": "…" }`), an optional reason
  added to the site's *Sorting in progress* warning. That warning is automatic: it shows while more than 5 % of a sample's images
  are still waiting for a person on EcoTaxa (`images_to_check`), and goes away by itself; `no_volume`: filtered volumes from EcoTaxa set aside.
- `date`: the real day of the outing (`YYYY-MM-DD`), when the one on EcoTaxa is wrong; the times are kept.

The site's *Concentration* view needs three volumes per sample: `volume_filtered_l` (water through the net), `volume_concentrated_ml` (what the whole
catch was brought to, dilution included) and `volume_imaged_ml` (summed over the EcoTaxa acquisitions). Estimated organisms per litre = checked organisms
÷ share of the images already checked × concentrated ÷ imaged ÷ filtered. Without one of them the sample is shown as "?".

Next to that block, `net_mesh_um` is the mesh of the net in µm (`null` if unknown). The site shows it in a small bubble on each ring of the map: two outings
made with different nets do not catch the same organisms.

The script only rewrites the samples, taxa and `data.csv`; the name, description, licence and this
block stay as written.

**A new outing**: anyone proposes it with the form *Proposer une campagne de plancton*. The EcoTaxa
project must be visible to all visitors. The bot (`.github/workflows/proposition-plancton.yml`, in
`tools/import/plankton.py --issue`) refuses a project it cannot read, names that match no sample,
samples already published in another campaign, or samples with no checked organism yet; otherwise it
writes `campaigns/<date>-<name>-plancton/` and opens a pull request. The **validator** checks that
the outing took place (date, place, who was there), that these samples are its own on EcoTaxa, and
that the positions are plausible (each one has a map link); fixes go in `ecotaxa.fixes`.

**Every day** (`.github/workflows/plankton.yml`, 4:00 UTC, or *Actions* > *Import plancton* >
*Run workflow*), the script reruns for all published plankton campaigns. If more images have been
checked on EcoTaxa, it opens or updates the pull request `import/plancton`, with a summary and the
result of `tools/verify.mjs`, which a validator merges. When nothing changed, it does nothing. Samples
of the Sailowtech_Lake project that belong to no campaign are listed once each in an issue
*Nouveaux échantillons EcoTaxa à rattacher*, pointing to the form, as soon as at least one of their
images has been checked by a person (before that, they could not be proposed anyway); closing it without proposing them,
for test samples for instance, stops the reminders. Once samples are published, the daily run
crosses them out in that issue, and closes it when none are left (`tools/orphan-issue.mjs`).

**What needs an administrator**: a class EcoTaxa uses that the Observatory does not know yet (the
proposal and the daily run stop and say so). Add a line for it in
`variables.json` (copy a neighbouring species), or its number to the `ecotaxa` list of an existing line;
nothing else to change. A class that is not an organism goes in `NOT_COUNTED` in the script. A
new lake also needs its area in `zones.json`; until then, the check warns that the position is
outside the known areas.

## Locally

With Node 20 and the site repository cloned next to it (`../Observatory`):

```
node tools/build.mjs                 # prepares _site/ like the publication does
node tools/verify.mjs origin/main    # checks the current branch like a pull request
```

## Licence

Two different licences apply in this repository:

- **The data** (`campaigns/`, `stations/`): each dataset has its own licence, given in its
  `campaign.json` or `station.json` (`license` field), mostly **CC BY 4.0** (free reuse, citing the
  source) or **CC0 1.0**. The catalogue files (`settings.json`, `variables.json`, `zones.json`, `sites.json`, `sectors.json`) are
  under CC BY 4.0.
- **The code** (`tools/`, `.github/`): [MIT licence](LICENSE).

GitHub shows "MIT" for the whole repository because it only reads the `LICENSE` file: for the data,
the licence of each dataset applies.
