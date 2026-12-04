"""FR-02 sites, FR-03 staff, FR-04 qualifications/availability, and the old TalentBook features."""

from datetime import timedelta

from sqlalchemy import update

from app.db import SessionLocal
from app.models import Person
from tests.conftest import TODAY, make_person, make_site


# ------------------------------------------------------------------ FR-02
def test_site_creates_institution_by_name(client, A):
    s = make_site(client, A, employer_name="KBC Test", name="Klinika za pulmologiju",
                  equipment=["-80°C zamrzivač", "EKG", "EKG"], ec_turnaround_days=30)
    assert s["employer"]["kind"] == "HEALTHCARE_INSTITUTION"
    assert s["equipment"] == ["-80°C zamrzivač", "EKG"]
    again = make_site(client, A, employer_name="kbc test", name="Klinika za kardiologiju")
    assert again["employer"]["id"] == s["employer"]["id"]  # existing institution reused (case-insensitive)


def test_site_requires_healthcare_institution(client, A):
    emp = client.post("/api/employers", json={"name": "Softverska firma", "kind": "COMPANY"}, headers=A).json()
    r = client.post("/api/sites", json={"employer_id": emp["id"], "name": "Odeljenje"}, headers=A)
    assert r.status_code == 422


def test_site_indications_replace_list(client, A):
    s = make_site(client, A, employer_name="KBC Ind", name="Pulmo")
    r = client.put(f"/api/sites/{s['id']}/indications",
                   json=[{"code": "C34", "patients_per_year": 120, "source": "VERIFIED"}, {"code": "J45", "patients_per_year": 40}],
                   headers=A).json()
    assert [(i["indication"]["code"], i["patients_per_year"], i["source"]) for i in r["indications"]] == [
        ("C34", 120, "VERIFIED"), ("J45", 40, "SELF_REPORTED")]
    r = client.put(f"/api/sites/{s['id']}/indications", json=[{"code": "J45", "patients_per_year": 50}], headers=A).json()
    assert [(i["indication"]["code"], i["patients_per_year"]) for i in r["indications"]] == [("J45", 50)]
    assert client.put(f"/api/sites/{s['id']}/indications", json=[{"code": "Z99.999"}], headers=A).status_code == 422


def test_site_profile_has_staff_by_role_and_missing_roles(client, A):
    s = make_site(client, A, employer_name="KBC Profil", name="Kardio")
    pi = make_person(client, A, first_name="Pi", last_name="Jedan")
    crc1 = make_person(client, A, first_name="Crc", last_name="Jedan")
    crc2 = make_person(client, A, first_name="Crc", last_name="Dva")
    for pid, role, backup in ((pi["id"], "PI", False), (crc1["id"], "CRC", False), (crc2["id"], "CRC", True)):
        client.post(f"/api/sites/{s['id']}/staff", json={"person_id": pid, "role": role, "start_date": "2022-03-01", "is_backup": backup}, headers=A)
    prof = client.get(f"/api/sites/{s['id']}", headers=A).json()
    assert [x["role"] for x in prof["staff_current"]] == ["PI", "CRC", "CRC"]
    assert prof["missing_roles"] == ["SUB_I", "STUDY_NURSE", "PHARMACIST"]
    crc = [x for x in prof["staff_current"] if x["role"] == "CRC"]
    assert all(x["has_backup"] for x in crc)
    assert not prof["staff_current"][0]["has_backup"]
    assert prof["staff_current"][0]["tenure_months"] > 0
    assert prof["employer"]["name"] == "KBC Profil"


# ------------------------------------------------------------------ FR-03
def test_staff_role_must_be_from_list(client, A):
    s = make_site(client, A, employer_name="KBC Role", name="X")
    p = make_person(client, A)
    r = client.post(f"/api/sites/{s['id']}/staff", json={"person_id": p["id"], "role": "CRA", "start_date": "2024-01-01"}, headers=A)
    assert r.status_code == 422
    r = client.post(f"/api/sites/{s['id']}/staff", json={"person_id": p["id"], "role": "PI", "start_date": "2024-01-01", "end_date": "2023-01-01"}, headers=A)
    assert r.status_code == 422


def test_person_in_several_sites_and_closing_keeps_history(client, A):
    s1 = make_site(client, A, employer_name="KBC Hist", name="Jedan")
    s2 = make_site(client, A, employer_name="KBC Hist", name="Dva")
    p = make_person(client, A, first_name="Više", last_name="Centara")
    client.post(f"/api/sites/{s1['id']}/staff", json={"person_id": p["id"], "role": "PI", "start_date": "2019-01-01"}, headers=A)
    prof = client.post(f"/api/sites/{s2['id']}/staff", json={"person_id": p["id"], "role": "SUB_I", "start_date": "2021-06-01"}, headers=A).json()
    staff_id = prof["staff_current"][0]["id"]
    person = client.get(f"/api/people/{p['id']}", headers=A).json()
    assert {r["role"] for r in person["site_roles"] if r["end_date"] is None} == {"PI", "SUB_I"}  # two active affiliations

    # close the SUB_I affiliation: history stays
    r = client.put(f"/api/site-staff/{staff_id}", json={"role": "SUB_I", "start_date": "2021-06-01", "end_date": "2024-05-31"}, headers=A).json()
    assert r["staff_current"] == [] and r["staff_past"][0]["end_date"] == "2024-05-31"
    person = client.get(f"/api/people/{p['id']}", headers=A).json()
    assert [(x["site"]["name"], x["role"], x["end_date"]) for x in person["site_roles"]] == [
        ("Jedan", "PI", None), ("Dva", "SUB_I", "2024-05-31")]  # chronological, current first


# ------------------------------------------------------------------ FR-04
def test_gcp_valid_expiring_expired(client, A):
    p = make_person(client, A)
    url = f"/api/people/{p['id']}/qualifications"
    prof = client.get(f"/api/people/{p['id']}", headers=A).json()
    assert prof["gcp_valid"] is False  # no GCP

    prof = client.post(url, json={"type": "GCP", "issued_on": "2020-01-01", "expires_on": str(TODAY - timedelta(days=1))}, headers=A).json()
    assert prof["gcp_valid"] is False and prof["qualifications"][0]["status"] == "EXPIRED"

    prof = client.post(url, json={"type": "GCP", "expires_on": str(TODAY)}, headers=A).json()
    assert prof["gcp_valid"] is True and prof["gcp_expiring"] is True  # expires today -> still valid, but expiring

    prof = client.post(url, json={"type": "GCP", "expires_on": str(TODAY + timedelta(days=400))}, headers=A).json()
    assert prof["gcp_valid"] is True and prof["gcp_expiring"] is False
    statuses = {q["expires_on"]: q["status"] for q in prof["qualifications"]}
    assert statuses[str(TODAY + timedelta(days=400))] == "VALID"
    assert statuses[str(TODAY)] == "EXPIRING"


def test_qualification_expiring_within_60_days_warns(client, A):
    p = make_person(client, A)
    prof = client.post(f"/api/people/{p['id']}/qualifications",
                       json={"type": "IATA", "expires_on": str(TODAY + timedelta(days=60))}, headers=A).json()
    assert prof["qualifications"][0]["status"] == "EXPIRING"
    q_id = prof["qualifications"][0]["id"]
    prof = client.put(f"/api/people/{p['id']}/qualifications/{q_id}",
                      json={"type": "IATA", "expires_on": str(TODAY + timedelta(days=61))}, headers=A).json()
    assert prof["qualifications"][0]["status"] == "VALID"
    prof = client.request("DELETE", f"/api/people/{p['id']}/qualifications/{q_id}", headers=A).json()
    assert prof["qualifications"] == []
    # GCP without expiry date does not count as valid
    prof = client.post(f"/api/people/{p['id']}/qualifications", json={"type": "GCP"}, headers=A).json()
    assert prof["gcp_valid"] is False and prof["qualifications"][0]["status"] == "NO_EXPIRY"


def test_availability_confirmed_and_stale(client, A):
    p = make_person(client, A)
    assert client.get(f"/api/people/{p['id']}", headers=A).json()["availability"]["unconfirmed"] is True
    prof = client.put(f"/api/people/{p['id']}/availability", json={"availability_status": "LIMITED", "max_new_studies": 1}, headers=A).json()
    assert prof["availability"] == {"status": "LIMITED", "max_new_studies": 1, "updated_at": str(TODAY), "unconfirmed": False}
    for days, unconfirmed in ((90, False), (91, True)):
        with SessionLocal() as db:
            db.execute(update(Person).where(Person.id == p["id"]).values(availability_updated_at=TODAY - timedelta(days=days)))
            db.commit()
        assert client.get(f"/api/people/{p['id']}", headers=A).json()["availability"]["unconfirmed"] is unconfirmed
    assert client.put(f"/api/people/{p['id']}/availability", json={"availability_status": "MAYBE"}, headers=A).status_code == 422


def test_person_indications(client, A):
    p = make_person(client, A, title="prim. dr", specialty="Pneumoftiziologija", languages=["EN", "sr", "en"])
    assert p["languages"] == ["en", "sr"]
    prof = client.put(f"/api/people/{p['id']}/indications", json=[{"code": "C34", "years": 12}, {"code": "J44", "years": 3}], headers=A).json()
    assert [(i["indication"]["code"], i["years"]) for i in prof["indications"]] == [("C34", 12), ("J44", 3)]
    assert prof["indications"][0]["indication"]["therapeutic_area"]["name"] == "Onkologija"
    r = client.put(f"/api/people/{p['id']}/indications", json=[{"code": "nije-sifra"}], headers=A)
    assert r.status_code == 422


# ------------------------------------------------------------------ old TalentBook features keep working
def test_skill_search_and_profile_crud(client, A):
    p = make_person(client, A, first_name="Stara", last_name="Funkcija")
    client.put(f"/api/people/{p['id']}/skills", json=[{"name": "Medidata Rave", "level": 5}, {"name": "PK uzorkovanje", "level": 3}], headers=A)
    r = client.get("/api/people", params={"skills": ["medidata rave", "PK uzorkovanje"], "mode": "all", "min_level": 3}, headers=A).json()
    assert p["id"] in {x["id"] for x in r["items"]}
    r = client.get("/api/people", params={"skills": ["Medidata Rave"], "min_level": 5, "q": "Stara"}, headers=A).json()
    assert [x["id"] for x in r["items"]] == [p["id"]]
    prof = client.post(f"/api/people/{p['id']}/educations", json={"school_name": "Medicinski fakultet, Beograd", "degree": "MD"}, headers=A).json()
    assert prof["educations"][0]["school"]["name"] == "Medicinski fakultet, Beograd"
    assert client.request("DELETE", f"/api/people/{p['id']}", headers=A).status_code == 204
    assert client.get(f"/api/people/{p['id']}", headers=A).status_code == 404
