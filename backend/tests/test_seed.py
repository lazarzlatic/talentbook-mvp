"""FR-12: `python -m app.seed --reset` on its own database (runs the real seed twice in a subprocess: ~40 s)."""

import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from sqlalchemy.engine import make_url

from tests.conftest import TEST_URL

BACKEND = Path(__file__).resolve().parents[1]
SEED_URL = TEST_URL.rsplit("/", 1)[0] + "/talent_seedtest"


def _conn(dbname: str):
    u = make_url(SEED_URL)
    return psycopg.connect(host=u.host, port=u.port or 5432, user=u.username, password=u.password, dbname=dbname, autocommit=True)


def _seed(random_seed: int = 42) -> str:
    env = {**os.environ, "DATABASE_URL": SEED_URL, "SEED_PASSWORD": "seed-test-password"}
    r = subprocess.run([sys.executable, "-m", "app.seed", "--reset", "--random-seed", str(random_seed)],
                       cwd=BACKEND, env=env, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    return r.stdout


@pytest.fixture(scope="module")
def seeded():
    with _conn("postgres") as c:
        c.execute("DROP DATABASE IF EXISTS talent_seedtest WITH (FORCE)")
        c.execute("CREATE DATABASE talent_seedtest")
    out = _seed()
    with _conn("talent_seedtest") as c:
        yield c, out


def q(c, sql, *args):
    return c.execute(sql, args).fetchall()


def test_orgs_users_and_order(seeded):
    c, out = seeded
    assert [r[0] for r in q(c, "SELECT name FROM organization ORDER BY name")] == ["Demo CRO Alfa", "Demo CRO Beta", "Demo CRO Gama"]
    roles = dict(q(c, "SELECT role, count(*) FROM app_user GROUP BY role"))
    assert roles == {"APP_ADMIN": 1, "CRO_ADMIN": 6}
    assert out.index("MKB-10") < out.index("ALIMS") < out.index("ClinicalTrials.gov") < out.index("Demo CRO Alfa")


def test_volume_per_cro(seeded):
    c, _ = seeded
    for org_id, people, studies in q(c, """
            SELECT o.id, (SELECT count(*) FROM person p WHERE p.organization_id = o.id),
                   (SELECT count(*) FROM study s WHERE s.organization_id = o.id) FROM organization o"""):
        assert 60 <= people <= 110, people
        assert studies == 20
        roles = {r[0] for r in q(c, "SELECT DISTINCT role FROM site_staff WHERE organization_id = %s", org_id)}
        assert roles == {"PI", "SUB_I", "CRC", "STUDY_NURSE", "PHARMACIST"}
        assert q(c, "SELECT count(*) FROM rating WHERE organization_id = %s", org_id)[0][0] > 0
        assert q(c, "SELECT count(*) FROM compliance_flag WHERE organization_id = %s", org_id)[0][0] >= 2
        # FR-12: one shortlist per CRO, with sites, made by the real search
        assert q(c, "SELECT count(*) FROM shortlist WHERE organization_id = %s", org_id)[0][0] == 1
        assert q(c, "SELECT count(*) FROM shortlist_item WHERE organization_id = %s", org_id)[0][0] >= 2


def test_demo_rows_are_marked_and_on_real_sites(seeded):
    c, _ = seeded
    for table in ("person", "site_staff", "study", "study_site", "study_role", "rating", "compliance_flag", "qualification", "shortlist", "shortlist_item"):
        assert q(c, f"SELECT count(*) FROM {table} WHERE organization_id IS NOT NULL AND data_source <> 'DEMO'")[0][0] == 0, table
    # staff sits on shared (public) sites, i.e. real institutions from ALIMS / ClinicalTrials.gov
    public_staff = q(c, """SELECT count(*) FROM site_staff ss JOIN site s ON s.id = ss.site_id
                           WHERE s.organization_id IS NULL AND s.data_source LIKE 'PUBLIC_%%'""")[0][0]
    assert public_staff > 150
    # public rows have no metrics and no ratings
    assert q(c, "SELECT count(*) FROM study_site WHERE organization_id IS NULL AND randomized IS NOT NULL")[0][0] == 0


def test_same_real_site_at_several_cros(seeded):
    c, _ = seeded
    shared = q(c, """SELECT site_id FROM site_staff GROUP BY site_id HAVING count(DISTINCT organization_id) >= 2""")
    assert len(shared) >= 4
    site = shared[0][0]
    people = q(c, "SELECT organization_id, array_agg(person_id) FROM site_staff WHERE site_id = %s GROUP BY 1", site)
    assert len(people) >= 2 and not (set(people[0][1]) & set(people[1][1]))


def test_edge_cases_present(seeded):
    c, _ = seeded
    # site with a team but no study history at that CRO
    assert q(c, """SELECT count(*) FROM site_staff ss WHERE ss.organization_id IS NOT NULL AND NOT EXISTS (
                     SELECT 1 FROM study_site x WHERE x.site_id = ss.site_id AND x.organization_id = ss.organization_id)""")[0][0] > 0
    assert q(c, "SELECT count(*) FROM qualification WHERE type = 'GCP' AND expires_on < current_date")[0][0] > 0  # expired GCP
    assert q(c, "SELECT count(*) FROM compliance_flag WHERE resolved_on IS NULL")[0][0] > 0  # active finding
    assert q(c, "SELECT count(*) FROM person WHERE availability_status = 'NOT_AVAILABLE'")[0][0] > 0  # PI not taking studies
    no_crc = q(c, """SELECT count(*) FROM (SELECT site_id, organization_id FROM site_staff GROUP BY 1, 2
                     HAVING count(*) FILTER (WHERE role = 'CRC' AND end_date IS NULL) = 0) x""")[0][0]
    assert no_crc > 0  # site without a CRC
    assert q(c, "SELECT count(*) FROM study WHERE is_confidential")[0][0] > 0


def test_same_random_seed_same_data(seeded):
    c, _ = seeded
    sql = "SELECT md5(string_agg(first_name || last_name || coalesce(title, '') || organization_id, ',' ORDER BY id)) FROM person"
    first = q(c, sql)[0][0]
    _seed(42)
    assert q(c, sql)[0][0] == first
