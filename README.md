# TalentBook

A small proof-of-concept people directory, a stripped-down LinkedIn: profiles, work history, education and skills, with **search by skills**.

**Stack:** PostgreSQL 16 · FastAPI + SQLAlchemy 2 · React 19 + TypeScript + Material UI (Vite)

## Run it

Requires [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/lazarzlatic/talentbook-mvp.git
cd talentbook-mvp
docker compose up --build
```

- App: http://localhost:8080
- API docs (Swagger): http://localhost:8000/docs

When the database is empty, the API seeds 60 demo people, 14 employers, 8 schools and ~60 skills.

### Local dev (without Docker for app code)

```bash
docker compose up -d db

cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m app.seed            # --reset to wipe and reseed
uvicorn app.main:app --reload # http://localhost:8000

cd ../frontend
npm install
npm run dev                   # http://localhost:5173 (proxies /api to :8000)
```

## Data model

```
person ─┬─< employment >── employer      (title, start_date, end_date NULL = current)
        ├─< education  >── school        (degree, field, start/end year)
        └─< person_skill >── skill       (level 1–5, years)
```

- Employer, school and skill names are unique case-insensitively (`lower(name)` index). The API reuses an existing one or creates it on the fly, so forms accept free text.
- **Total experience** is computed in Postgres with `range_agg` over employment date ranges. Overlapping jobs are merged, so two parallel jobs don't count twice.

## Search

`GET /api/people`

| param | meaning |
|---|---|
| `skills` (repeatable) | skill names, case-insensitive |
| `mode` | `all` (has every skill) or `any` |
| `min_level` | 1–5, applied to the matched skills |
| `q` | keyword in name, headline, summary, job titles |
| `employer_id`, `current_only` | ever worked at / currently works at |
| `school_id` | studied at |
| `min_years` | minimum total experience |
| `location` | substring match |
| `limit`, `offset` | paging |

Ranking: 10 points per matched skill + the sum of matched levels + a small bonus for experience.

Example: `/api/people?skills=Python&skills=Docker&mode=all&min_level=3&min_years=5`

## Other endpoints

- `POST/GET/PUT/DELETE /api/people[/{id}]`
- `POST /api/people/{id}/employments`, `PUT/DELETE /api/employments/{id}`
- `POST /api/people/{id}/educations`, `PUT/DELETE /api/educations/{id}`
- `PUT /api/people/{id}/skills` replaces the whole skill set
- `GET/POST /api/employers`, `GET/PUT /api/employers/{id}` (with everyone who worked there and their tenure)
- `GET/POST /api/schools`, `GET/POST /api/skills` (with people counts)

## Next steps beyond the PoC

- Alembic migrations instead of `create_all`
- Auth (profile ownership, admin role)
- Skill synonyms/aliases ("JS" = "JavaScript") and a skill taxonomy
- `pg_trgm` / full-text index once data grows
- CV import (PDF → structured profile with an LLM)
