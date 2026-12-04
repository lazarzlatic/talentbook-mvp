# TalentBook

A tool CROs use to find a PI and a team at clinical-trial sites in Serbia (PoC).
Requirements: `CRO/04-pretraga-osoblja-zahtevi.md` in the "Talent Book" project.

**Stack:** PostgreSQL 16 · FastAPI + SQLAlchemy 2 + Alembic · React 19 + TypeScript + Material UI (Vite) · Docker Compose

| Iteration | Contents | Status |
|---|---|---|
| 1. Foundation | Alembic, login and per-CRO visibility (FR-13), MKB-10 and therapeutic areas (FR-01), sites (FR-02), staff (FR-03), qualifications and availability (FR-04) | ✅ |
| 2. Data | public data import (FR-14), studies (FR-05), ratings (FR-06), compliance (FR-07), demo data (FR-12) | ✅ |
| 3. Search | "Find a team" (FR-08), search by role (FR-09), screens (FR-11) | ✅ |
| 4. Wrap-up | shortlist and CSV (FR-10), NFR-02, NFR-06 | ✅ |

## Running it

Requires [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/lazarzlatic/talentbook-mvp.git
cd talentbook-mvp
cp .env.example .env        # optional: set SEED_PASSWORD and JWT_SECRET
docker compose up --build
```

- App: http://localhost:8080
- API docs (Swagger): http://localhost:8000/docs

On first start (empty database) the api container runs the migrations and loads the MKB-10, the public data (ALIMS, ClinicalTrials.gov), the organizations, the users and the demo data. That takes about 20 seconds.

**Coming from iteration 1?** The database is not refilled automatically. After `git pull` and `docker compose up --build`, run `docker compose exec api python -m app.seed --reset` once. If the database still holds the **old** TalentBook (before Alembic), that data is deleted and the database is rebuilt. Afterwards the data stays between restarts.

### Accounts

| Email | Role |
|---|---|
| `admin@talentbook.local` | APP_ADMIN (sees everything; picks an organization in the header) |
| `alfa.admin1@talentbook.local`, `alfa.admin2@talentbook.local` | CRO_ADMIN, Demo CRO Alfa |
| `beta.admin1@talentbook.local`, `beta.admin2@talentbook.local` | CRO_ADMIN, Demo CRO Beta |
| `gama.admin1@talentbook.local`, `gama.admin2@talentbook.local` | CRO_ADMIN, Demo CRO Gama |

The password is `SEED_PASSWORD` from `.env`. If it is not set, the seed generates one and prints it in the api log once (`docker compose logs api | grep password`).

### Useful commands

```bash
docker compose exec api python -m app.seed --reset         # delete everything and load fresh data
docker compose exec api python -m app.seed --reset --random-seed 7
docker compose exec api python -m app.importers.mkb10      # re-run the MKB-10 import only
docker compose exec api python -m app.importers.alims      # ALIMS agendas (PDF)
docker compose exec api python -m app.importers.ctgov      # ClinicalTrials.gov (Serbia)
docker compose exec api pytest -q                          # tests (separate talent_test database, ~1.5 min)
docker compose exec -e SKIP_LOAD_TEST=1 api pytest -q      # same, without the 10k/2k load test
docker compose down -v                                     # stop and delete the database
```

### Browser smoke test (NFR-08)

Checks the main screens in Chromium at 1280 px and 360 px (no horizontal scroll, no console errors), runs "Nađi tim", the score breakdown, a shortlist with CSV export and the search by role. Needs the app running and Node.js on your computer:

```bash
cd frontend
npm install
npx playwright install chromium          # once
E2E_PASSWORD=<SEED_PASSWORD> npm run e2e  # screenshots in frontend/e2e/out/
```

It creates one shortlist named "E2E …" at Demo CRO Alfa each time it runs.

### Local development without Docker for the code

```bash
docker compose up -d db
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python -m app.seed --reset && uvicorn app.main:app --reload     # :8000
pytest -q
cd ../frontend && npm install && npm run dev                      # :5173, /api goes to :8000
```

## Data visibility (FR-13)

- `organization_id = NULL` means a **shared** row (catalogs, public data). Everyone sees it; only APP_ADMIN changes it.
- Otherwise the row belongs to one CRO. Only users of that CRO and APP_ADMIN see it.
- Filtering is in **one place**: `backend/app/tenancy.py` (an SQLAlchemy `do_orm_execute` event adds the condition to every query). Endpoints do not filter by hand.
- Another CRO's row → **404**. Changing a shared row as CRO_ADMIN → **403**. On a new row, `organization_id` comes from the user, not from the request.
- One real site can be shared, while each CRO keeps its own team and its own patient numbers for it.
- Unique names (institution, a person's email) are unique per owner, so another CRO's row never surfaces as a 409.
- Skills and schools are a shared catalog: any user can add a new entry, only APP_ADMIN changes existing ones.
- `tests/test_tenancy.py` (NFR-09) checks every list and detail endpoint.

## Data model

```
organization ─< app_user (APP_ADMIN | CRO_ADMIN)
therapeutic_area ─< indication (MKB-10: code, Serbian name, chapter, parent code)
employer (kind = HEALTHCARE_INSTITUTION) ─< site ─< site_indication (patients/year, by CRO) >─ indication
                                         └─< institution_alias
person ─< site_staff (PI | SUB_I | CRC | STUDY_NURSE | PHARMACIST, from–to, FTE, backup) >─ site
       ─< qualification (GCP | LICENSE | IATA | OTHER, expiry)
       ─< person_indication (years of experience) >─ indication
       ─< employment / education / person_skill (from the old TalentBook)
study (public or CRO) ─< study_site (status, milestones, aggregate numbers) >─ site
                      study_site ─< study_role >─ person
                      study_site ─< rating (dimension, 1–5, replaces_id)
                      study_site ─< study_site_revision (audit trail)
compliance_flag → site or person
import_run (trail of every import)
```

Every row with data has `organization_id`, `data_source` (`PUBLIC_ALIMS`, `PUBLIC_CTGOV`, `PUBLIC_MKB10`, `CRO`, `DEMO`), `source_ref`, `created_by`, `created_at` and `updated_at`. Enums are `VARCHAR` + `CHECK`. The migrations are in `backend/alembic/versions/`.

Derived values (computed, never entered):

- `gcp_valid`: there is a GCP with `expires_on` ≥ today.
- `EXPIRING`: the qualification expires within 60 days.
- `unconfirmed`: availability is older than 90 days.
- `tenure_months`, `has_backup` and `missing_roles` on a site.

## MKB-10

Source: Institut za javno zdravlje Srbije „Dr Milan Jovanović Batut“, [data.gov.rs](https://data.gov.rs/sr/datasets/medjunarodna-klasifikatsija-bolesti-mkb-10/), Serbian Open Data License. The snapshot is in `backend/data/public/mkb10/` (downloaded 4. 12. 2026).

- All 14,291 codes are imported, both three- and four-character.
- The "izbačene Dg" sheet (removed codes) is skipped.
- The "errata 2017" sheet is applied. Struck-out text is removed and underlined text is kept, read from the cell formatting.
- Each code gets its therapeutic area from the area's MKB ranges.
- Search works by code (`C34`) or by name, with or without diacritics (`pluća` / `pluca`). It takes about 25 ms.

## Public data (FR-14)

Snapshots are in `backend/data/public/` (see the README there). The build environment cannot reach the sources, so the importers read files.

| Source | What gets imported | Result |
|---|---|---|
| ALIMS, Clinical Trials Committee agendas (4 sessions, May 2025 – Feb 2026) | request number, title, protocol, sponsor, CRO (applicant), institutions and clinics, phase from the title | 41 studies; site on the study with status `START_UP`, shown as "Request submitted to ALIMS" |
| ClinicalTrials.gov, all studies with a location in Serbia | NCT, title, phases, conditions, lead sponsor, status, dates, locations in Serbia | 1,884 studies, about 3,500 sites on studies |

- Shared rows (`organization_id = NULL`) with `data_source` and `source_ref`. No metrics and no ratings.
- **Investigator names are not imported.** The ALIMS "Izmene i dopune" section (amendments, with names) is skipped.
- **Institutions:** the curated list in `app/importers/normalize.py` matches Serbian and English names ("Clinical Center of Serbia" = "Univerzitetski klinički centar Srbije"). New variants are recorded in `institution_alias`.
  - Anonymous locations ("Research Site", "Novartis Investigative Site") are skipped.
  - Unrecognized hospitals become new institutions and are listed in the import log (Admin page).
- **Clinics:** these are standardized ("Klinika za pulmologiju"), so the same clinic from both sources is a single site.
- **Indications:** mapped to MKB-10 with a dictionary of Serbian and English keywords.
  - About 82% of studies get one automatically.
  - The rest wait for manual mapping on the Admin page (APP_ADMIN).
- **Status of the site on a study (ClinicalTrials.gov):**
  - from the overall study status: RECRUITING → `ENROLLING`, ACTIVE_NOT_RECRUITING → `FOLLOW_UP`, COMPLETED/TERMINATED → `CLOSED`
  - the public source has no site-level data.
- Re-importing creates no duplicates (keys: ALIMS request number, NCT, MKB code).

## Studies, ratings, compliance (FR-05 – FR-07)

- **Site on a study** (`study_site`):
  - status, milestones and aggregate numbers, never patient-level data;
  - milestones must be chronological, and a forbidden status change (e.g. `CLOSED` → `ENROLLING`) returns 422;
  - a site may skip forward through the life cycle but never go back; `HALTED` can resume or close.
- **Derived values in the API:** `enrollment_ratio`, `retention_rate`, `deviation_rate`, `days_to_activation`, `days_to_first_patient`, `feasibility_response_days`.
- **Audit trail (NFR-04):** every change of a site on a study is stored in `study_site_revision` (who, when, old and new values), at `GET /api/study-sites/{id}/revisions`.
- **Confidential study:** someone who did not enter it sees only the area, phase and year. Search by title does not reveal it.
- **Ratings:**
  - 1–5 per dimension, always tied to a site on a study, `created_by` is mandatory, comment up to 280 characters;
  - the average is shown only from 3 ratings up;
  - a rating is never changed or deleted: a correction (`replaces_id`) is a new row that replaces the old one in the average;
  - public records have no ratings.
- **Compliance:** an active `DEBARMENT` marks the person as excluded (`debarred`), which removes the person from the FR-08 search. Other findings are a badge.

## Find a team (FR-08, FR-11)

Page **"Nađi tim"** (start page), API `POST /api/search/sites`. Try it with alfa.admin1 and `C34` or `C50`. Each demo CRO has only 14 sites, so most indications return 0–7 sites; oncology (C-codes) returns the most.

- **Input:** indication (required, MKB-10), phase, city, country, patients per site, required roles (default PI + CRC), required equipment, team skills, PI language, weights.
- **Hard filters**, a site is left out when:
  - it has no active PI;
  - the PI has no experience in the indication or its therapeutic area (from a study role or a declared indication);
  - the PI has no valid GCP, or has an active `DEBARMENT`;
  - the PI takes no new studies (`NOT_AVAILABLE`);
  - it lacks any of the required equipment.
  The response says how many sites each filter removed.
- **Score 0–100** in `app/scoring.py`: pure functions, no database, unit tests in `tests/test_scoring.py` (100% coverage: `pytest tests/test_scoring.py --cov=app.scoring`).

  | Part | Default weight | Based on |
  |---|---|---|
  | Patients | 30 | patients per year for the indication (other indications of the area count 30%), log scale against 10× the patients needed |
  | PI experience | 20 | PI studies in the indication, area and phase, declared years, public studies at the site |
  | Performance | 20 | enrollment vs. plan, retention, major deviations (own CRO history; same indication counts double) |
  | Capacity and stability | 10 | PI active studies, competing studies, availability, research FTE, CRC tenure, backups |
  | Fast start | 10 | days to activation, to first patient, feasibility response time |
  | Cooperation | 10 | rating averages (3+ ratings), query response time |

  A part without data is not zero: it is left out, the other weights are scaled up, and the result lists it in `missing_parts`. The weights can be changed per search (slider panel).
- **Result card:** site, institution, PI (specialty, studies in indication/area, active studies), team by role with tenure and backups, score (click for the breakdown), badges: GCP valid/expiring, missing role, compliance finding, competing studies, new site, availability, language, skills.
- A site with several PIs is shown with the PI that gives the best score.
- `GET /api/search/options` lists the equipment values for the form.

## Search by role (FR-09)

Page **"Ljudi"**, `GET /api/people` with the old filters plus `role`, `city` (city of the site), `therapeutic_area_id`, `indication_id`, `gcp_valid`, `available_only`, `min_tenure_months`. Each result shows the current site and role, areas, GCP status and availability.

## Shortlist and CSV (FR-10)

- On a result card, **"Uži izbor"** puts the site on an existing shortlist or on a new one. A new shortlist stores the search profile.
- Page **"Uži izbor"**: the lists of your CRO; each list shows its profile, the sites with notes, **"Izvezi CSV"** and **"Ponovi pretragu"** (opens "Nađi tim" with the saved profile and runs it).
- The sites on a list are shown with the current search result. A site that no longer passes the hard filters is marked, and the snapshot from the moment it was added is shown.
- API: `GET/POST /api/shortlists`, `GET/PUT/DELETE /api/shortlists/{id}`, `POST /api/shortlists/{id}/items`, `PUT/DELETE /api/shortlist-items/{id}`, `GET /api/shortlists/{id}/export.csv`.
- CSV columns: site, institution, city, PI, CRC, score, patients per year for the indication, PI active studies, PI GCP status, passes filters, note. UTF-8 with BOM and `;` as separator, so Excel with Serbian settings opens it directly.
- The seed makes one shortlist per CRO by running the real search.

## Performance (NFR-02)

`tests/test_load.py` creates a separate database (`talent_loadtest`) with 10,000 people and 2,000 sites for one CRO, plus 1,500 studies and 6,000 sites on studies, and runs 16 searches. Every search must answer in under 1 second. Measured here: 0.23–0.38 s per search, with 340–870 ranked sites. Run only this test (prints the timings):

```bash
docker compose exec api pytest tests/test_load.py -q -s
```

The search loads data with a fixed number of queries (column selects, one array parameter per query), whatever the number of sites.

## Personal data (NFR-06)

- `GET /api/people/{id}/export`: everything about one person as JSON (profile, career, education, skills, qualifications, indications, site and study roles, ratings of the person, compliance findings). The download icon on the person's profile.
- `DELETE /api/people/{id}` deletes the person and all those rows. The site-level metrics of a study (enrollment, deviations…) stay: they are aggregate and name no one.

## Demo data (FR-12)

- `python -m app.seed --reset` loads three fictional CROs.
- Each CRO gets:
  - 14 real sites from public data (4 of them shared by all three CROs, with different staff and history);
  - about 80 fictional people in five roles;
  - 20 studies with milestones, numbers, roles and ratings;
  - compliance findings;
  - one site of its own entered by the CRO;
  - one shortlist made by the real search.
- **Edge cases:**
  - a site without history;
  - an expired and an expiring GCP;
  - an active audit finding and an active debarment;
  - a site without a CRC;
  - a PI who takes no new studies;
  - unconfirmed availability;
  - confidential studies.
- Sponsors and drug codes are fictional ("Nordvale Therapeutics", "KSB-832"), so no real company gets invented results.
- Everything fictional has `data_source = DEMO` and the "DEMO" badge.
- The same `--random-seed` gives the same data.
