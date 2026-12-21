# Sailowtech Observatory data

The measurements published on the [Sailowtech Observatory](https://sailowtech.github.io/Observatory/):
campaigns (CTD profiles, tracks, lab samples, plankton) and continuous stations (weather, CO2), on Lake Geneva.

Everything on the `main` branch has been checked automatically and reviewed by a validator.
Every addition stays in the history: who proposed it, who validated it, and when.

## Content

```
variables.json                       catalogue: name, unit, plausible range, largest jump
zones.json                           known areas (a position outside them triggers a warning)
sites.json                           regularly monitored sites (name, centre, radius in m): the site groups the measurements taken within their radius
campaigns/<id>/campaign.json         information: instrument, calibration, licence, checks
                                     (kind sample: samples analysed in a laboratory, with analytes = compounds looked for,
                                      samples = sheet of each sample; instrument_id = the sample's identifier;
                                      kind plankton: the same, for plankton imaged with the PlanktoScope and sorted on EcoTaxa,
                                      values = % of each taxon among the organisms checked by a person, ecotaxa = project link)
campaigns/<id>/data.csv              measurements in the standard format
campaigns/<id>/original.csv          the file as it was submitted
campaigns/<id>/route.csv             optional: the boat's route (leg,time_utc,lat,lon,source = gps or reconstruit)
stations/<name>/station.json         position, instruments and their calibrations
stations/<name>/data/YYYY-MM.csv     raw measurements sent by the station
stations/<name>/flags.csv            periods set aside by a validator
tools/                               scripts of the Actions
tools/import/plankton.py             rebuilds the plankton campaigns from EcoTaxa (Python 3, no account needed)
```

Standard format of a campaign (one row per measurement, times in UTC):

```
time_utc,lat,lon,depth_m,variable,value,unit,quality_flag,instrument_id
2026-07-14T08:40:00Z,46.488,6.63,12.5,temperature,21.84,°C,1,CTD-SLT-01
```

Quality flag: **1** good, **3** doubtful, **4** bad.

The quantity labels in `variables.json` are in French, the site shows their English names
(`js/i18n.js` in the site repository).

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

The GitHub forms and the bot's messages are in French, the association's working language.

## Validating

Validators are the members of the GitHub team with write access to this repository.

- **A contribution**: *Pull requests* tab, read the summary of the checks and the files
  (*Files changed*), then *Merge*, or a comment to ask for a fix.
- **Setting aside a period of a station**: from the station's page on the site,
  *Set a period aside*, which opens `flags.csv` on GitHub with the line ready:

  ```
  t0,t1,variable,flag,reason
  2026-12-10T06:00:00Z,2026-12-10T14:00:00Z,humidity,4,sensor covered in snow
  ```

  Empty `variable` = all the station's quantities. `flag` 1 restores measurements.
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

## Setup (once, by an administrator)

1. **Public repository** (needed for Pages with a free organisation).
2. **Settings > Pages**: *Source* = **GitHub Actions**. Then *Actions* tab > *Publication* >
   *Run workflow* for the first publication.
3. **Settings > Actions > General**: *Workflow permissions* = **Read and write permissions**, and
   tick **Allow GitHub Actions to create and approve pull requests**. If the box is greyed out,
   enable it first at the organisation level (*Organization settings > Actions > General*).
4. **Labels**: create `contribution` and `signalement` (*Issues > Labels* tab).
5. **Validators team**: *Organization > Teams > New team* "validateurs", then in this
   repository *Settings > Collaborators and teams*: **Write** role. Validators do not need
   rights on the site repository.
6. **Protect `main`**: *Settings > Rules > Rulesets > New branch ruleset*, target `main`:
   - *Require a pull request before merging*, **1 approval** (and *Dismiss stale approvals*);
   - *Require status checks to pass*: add `verification`;
   - *Block force pushes*;
   - *Bypass list*: **Deploy keys** (so that stations can push without a pull request) and the
     repository administrators (to edit the tools).
7. **Stations**: one deploy key per device, with write access (see the site's README).
8. Optional: link the repository to [Zenodo](https://zenodo.org) (*GitHub* in the Zenodo settings)
   to get a DOI for each published version (*Releases*).

If the site is somewhere other than `Sailowtech/Observatory`, set the repository variable `SITE_REPO`
(*Settings > Secrets and variables > Actions > Variables*).

## Rebuilding a campaign from its source

A campaign whose `campaign.json` has a `converter` field was built by that script, from a public source
(its *Reproduce* tab on the site gives the link). The plankton campaigns come from the EcoTaxa project
Sailowtech_Lake: only the images whose class was checked by a person are counted.

```
python tools/import/plankton.py                 # rewrites campaigns/<id>/ for each plankton campaign
python tools/import/plankton.py --out /tmp/pk   # writes elsewhere, to compare first
```

Rerun it when more images have been checked on EcoTaxa, then open a pull request with the result.
New plankton outings are added to the `CAMPAIGNS` list at the top of the script.

## Locally

With Node 20 and the site repository cloned next to it (`../Observatory`):

```
node tools/build.mjs                 # prepares _site/ like the publication does
node tools/verify.mjs origin/main    # checks the current branch like a pull request
```
