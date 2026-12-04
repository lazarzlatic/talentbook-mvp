# TalentBook

A tool CROs use to find a PI and a team at clinical-trial sites in Serbia (PoC).
Requirements: `CRO/04-pretraga-osoblja-zahtevi.md` in the "Talent Book" project.

**Stack:** PostgreSQL 16 · FastAPI + SQLAlchemy 2 + Alembic · React 19 + TypeScript + Material UI (Vite) · Docker Compose

| Iteration | Contents | Status |
|---|---|---|
| 1. Foundation | Alembic, login and per-CRO visibility (FR-13), MKB-10 and therapeutic areas (FR-01), sites (FR-02), staff (FR-03), qualifications and availability (FR-04) | ✅ |
| 2. Data | public data import (FR-14), studies (FR-05), ratings (FR-06), compliance (FR-07), demo data (FR-12) | next |
| 3. Search | "Find a team" (FR-08), search by role (FR-09), screens (FR-11) | |
| 4. Wrap-up | shortlist and CSV (FR-10), NFR-02, NFR-06 | |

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

On first start (empty database) the api container runs the migrations and loads the MKB-10, the organizations, the users and the demo data. If the database still holds the **old** TalentBook (before Alembic), that data is deleted and the database is rebuilt. Afterwards the data stays between restarts.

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
docker compose exec api pytest -q                          # tests (separate talent_test database)
docker compose down -v                                     # stop and delete the database
```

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

## Data model (iteration 1)

```
organization ─< app_user (APP_ADMIN | CRO_ADMIN)
therapeutic_area ─< indication (MKB-10: code, Serbian name, chapter, parent code)
employer (kind = HEALTHCARE_INSTITUTION) ─< site ─< site_indication (patients/year, by CRO) >─ indication
                                         └─< institution_alias
person ─< site_staff (PI | SUB_I | CRC | STUDY_NURSE | PHARMACIST, from–to, FTE, backup) >─ site
       ─< qualification (GCP | LICENSE | IATA | OTHER, expiry)
       ─< person_indication (years of experience) >─ indication
       ─< employment / education / person_skill (from the old TalentBook)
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

## Demo data (temporary, iteration 1)

- 6 shared institutions with 13 sites.
- In each CRO: about 20 fictional people across 5 sites with teams, plus one site of its own with no team.
- The UKC Srbije pulmonology site appears at every CRO, with a different team each time.
- Edge cases:
  - Alfa: a PI who takes no new studies, a coordinator who left, a site without a CRC, an expired GCP.
  - Beta: a GCP about to expire, unconfirmed availability.

Everything fictional has `data_source = DEMO` and a "DEMO" badge in the UI. Iteration 2 replaces this set with the full FR-12 set, built on real sites from ALIMS and ClinicalTrials.gov.
