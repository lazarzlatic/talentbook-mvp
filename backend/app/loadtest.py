"""NFR-02 load test: generate 10,000 people and 2,000 sites for one CRO, then time POST /api/search/sites.

Run it against a separate, throwaway database (it wipes it):

    DATABASE_URL=postgresql+psycopg://postgres:postgres@db:5432/talent_load python -m app.loadtest

Prints the timings as JSON. tests/test_load.py runs it and checks that every search answers in under 1 second.
"""

import json
import os
import random
import statistics
import sys
import time
from datetime import date, timedelta

from sqlalchemy import insert, select, text

from .auth import hash_password
from .catalogs import ensure_default_areas, reassign_areas
from .db import SessionLocal, engine
from .importers.mkb10 import import_files
from .models import (AppUser, Employer, Indication, Organization, Person, PersonIndication, Qualification, Rating, Site,
                     SiteIndication, SiteStaff, Study, StudyRole, StudySite)

PEOPLE, SITES = 10_000, 2_000
PASSWORD = "load-test-password"
CITIES = ["Beograd", "Novi Sad", "Niš", "Kragujevac", "Subotica", "Kraljevo", "Čačak", "Zrenjanin"]
EQUIPMENT = ["-80°C zamrzivač", "centrifuga", "EKG", "spirometar", "infuziona pumpa"]


def generate(seed: int = 1) -> dict:
    from .seed import SAMPLE_MKB, migrate

    rnd = random.Random(seed)
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    migrate()
    today = date.today()
    with SessionLocal() as db:
        import_files(db, [SAMPLE_MKB])
        ensure_default_areas(db)
        reassign_areas(db)
        org = Organization(name="Load CRO")
        db.add(org)
        db.flush()
        db.add(AppUser(email="load@test.local", full_name="Load", role="CRO_ADMIN", organization_id=org.id,
                       password_hash=hash_password(PASSWORD)))
        codes = [i.id for i in db.scalars(select(Indication).where(Indication.therapeutic_area_id.is_not(None)))]
        o = dict(organization_id=org.id, data_source="DEMO")

        employers = [dict(id=i, name=f"Ustanova {i}", kind="HEALTHCARE_INSTITUTION", city=rnd.choice(CITIES), country="Srbija", **o)
                     for i in range(1, 201)]
        sites = [dict(id=i, employer_id=rnd.randint(1, 200), name=f"Klinika {i}", city=rnd.choice(CITIES), country="Srbija",
                      equipment=rnd.sample(EQUIPMENT, k=rnd.randint(1, 4)), **o) for i in range(1, SITES + 1)]
        people, staff, quals, pinds = [], [], [], []
        roles = ["PI", "SUB_I", "CRC", "STUDY_NURSE", "PHARMACIST"]
        pid = 0
        site_pis: dict[int, list[int]] = {}
        for s in sites:
            for role in roles:  # 5 people per site -> 10,000
                pid += 1
                people.append(dict(id=pid, first_name=f"Ime{pid}", last_name=f"Prezime{pid}", languages=["sr", "en"],
                                   availability_status=rnd.choice(["AVAILABLE", "AVAILABLE", "LIMITED", "NOT_AVAILABLE"]),
                                   availability_updated_at=today - timedelta(days=rnd.randint(0, 200)), **o))
                staff.append(dict(id=pid, site_id=s["id"], person_id=pid, role=role, research_fte=0.5,
                                  start_date=today - timedelta(days=rnd.randint(30, 4000)), **o))
                quals.append(dict(id=pid, person_id=pid, type="GCP", expires_on=today + timedelta(days=rnd.randint(-100, 900)), **o))
                if role in ("PI", "SUB_I"):
                    for k, iid in enumerate(rnd.sample(codes, k=3)):
                        pinds.append(dict(id=len(pinds) + 1, person_id=pid, indication_id=iid, years=rnd.randint(1, 20), **o))
                if role == "PI":
                    site_pis[s["id"]] = [pid]
        sinds = [dict(id=n + 1, site_id=s["id"], indication_id=iid, patients_per_year=rnd.randint(5, 500), **o)
                 for n, (s, iid) in enumerate((s, iid) for s in sites for iid in rnd.sample(codes, k=4))]
        studies = [dict(id=i, title=f"Studija {i}", phase=rnd.choice(["II", "III"]), indication_id=rnd.choice(codes), **o)
                   for i in range(1, 1501)]
        ss, sroles, ratings = [], [], []
        for st in studies:
            for site_id in rnd.sample(range(1, SITES + 1), k=4):
                sel = today - timedelta(days=rnd.randint(200, 2000))
                act = sel + timedelta(days=rnd.randint(60, 300))
                target = rnd.randint(5, 30)
                n = len(ss) + 1
                ss.append(dict(id=n, study_id=st["id"], site_id=site_id, status=rnd.choice(["CLOSED", "ENROLLING", "FOLLOW_UP"]),
                               selected_on=sel, activated_on=act, first_patient_on=act + timedelta(days=rnd.randint(5, 100)),
                               target_enrollment=target, screened=target + 5, randomized=rnd.randint(0, target), discontinued=0,
                               major_deviations=rnd.randint(0, 2), avg_query_response_days=rnd.uniform(1, 15), **o))
                sroles.append(dict(id=n, study_site_id=n, person_id=site_pis[site_id][0], role="PI", **o))
                ratings.append(dict(id=n, study_site_id=n, dimension="COMMUNICATION", score=rnd.randint(1, 5), **o))
        for model, rows in ((Employer, employers), (Site, sites), (Person, people), (SiteStaff, staff), (Qualification, quals),
                            (PersonIndication, pinds), (SiteIndication, sinds), (Study, studies), (StudySite, ss),
                            (StudyRole, sroles), (Rating, ratings)):
            for i in range(0, len(rows), 5000):
                db.execute(insert(model), rows[i:i + 5000])
            db.execute(text(f"SELECT setval(pg_get_serial_sequence('{model.__tablename__}', 'id'), "
                            f"(SELECT max(id) FROM {model.__tablename__}))"))
        db.commit()
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text("ANALYZE"))  # what autovacuum does in a running database after a bulk load
    with SessionLocal() as db:
        return {"people": len(people), "sites": len(sites), "study_sites": len(ss), "indications": codes}


def measure(indications: list[int], runs: int = 2) -> dict:
    from fastapi.testclient import TestClient

    from .main import app

    client = TestClient(app)
    token = client.post("/api/auth/login", json={"email": "load@test.local", "password": PASSWORD}).json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    client.post("/api/search/sites", json={"indication_id": indications[0]}, headers=h)  # warm-up
    times, totals = [], []
    for iid in indications:
        for _ in range(runs):
            t = time.perf_counter()
            r = client.post("/api/search/sites", json={"indication_id": iid, "phase": "III", "required_roles": ["PI", "CRC"]}, headers=h)
            times.append(time.perf_counter() - t)
            assert r.status_code == 200, r.text
            totals.append(r.json()["total"])
    return {"times_s": [round(x, 3) for x in times], "searches": len(times), "median_s": round(statistics.median(times), 3), "max_s": round(max(times), 3),
            "results_min": min(totals), "results_max": max(totals)}


def main() -> int:
    rnd = random.Random(2)
    t = time.perf_counter()
    info = generate()
    gen = round(time.perf_counter() - t, 1)
    sample = rnd.sample(info.pop("indications"), k=8)
    print(json.dumps({**info, "generate_s": gen, **measure(sample)}))
    return 0


if __name__ == "__main__":
    if "talent_load" not in os.environ.get("DATABASE_URL", "") and "--force" not in sys.argv:
        sys.exit("Refusing to run: DATABASE_URL must point to a throwaway database whose name contains 'talent_load'.")
    sys.exit(main())
