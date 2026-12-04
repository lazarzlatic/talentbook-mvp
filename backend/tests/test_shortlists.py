"""FR-10 shortlists + CSV export, NFR-06 person export and delete."""

import csv
import io
from datetime import timedelta

import pytest

from tests.conftest import TODAY, make_person, make_site
from tests.test_search import pi_site

CITY = "Uzigrad"


@pytest.fixture(scope="module")
def sl_world(client, A):
    w = {"one": pi_site(client, A, "UziJedan"), "two": pi_site(client, A, "UziDva", crc=False)}
    client.put(f"/api/sites/{w['one']['site']['id']}/indications", json=[{"code": "G35", "patients_per_year": 120}], headers=A)
    for k in ("one", "two"):
        client.put(f"/api/sites/{w[k]['site']['id']}", json={"employer_id": w[k]["site"]["employer"]["id"], "name": w[k]["site"]["name"],
                                                          "city": CITY, "country": "Srbija"}, headers=A)
    w["other"] = make_site(client, A, employer_name="Bolnica bez tima", name="Bez tima", city=CITY)
    w["g35"] = client.get("/api/indications", params={"q": "G35"}, headers=A).json()[0]["id"]
    w["profile"] = {"indication_id": w["g35"], "city": CITY, "phase": "III", "required_roles": ["PI", "CRC"]}
    return w


def test_shortlist_flow_and_csv(client, A, sl_world):
    w = sl_world
    r = client.post("/api/shortlists", json={"name": "MS faza III", "note": "za sponzora", "search_profile": w["profile"]}, headers=A)
    assert r.status_code == 201, r.text
    sl = r.json()
    assert sl["search_profile"]["indication_id"] == w["g35"] and sl["search_profile"]["phase"] == "III"
    assert sl["indication"]["code"] == "G35" and sl["items"] == []

    url = f"/api/shortlists/{sl['id']}/items"
    d = client.post(url, json={"site_id": w["one"]["site"]["id"], "note": "prvi izbor"}, headers=A).json()
    d = client.post(url, json={"site_id": w["two"]["site"]["id"]}, headers=A).json()
    d = client.post(url, json={"site_id": w["other"]["id"]}, headers=A).json()
    assert [i["site"]["name"] for i in d["items"]] == ["UziJedan", "UziDva", "Bez tima"]
    one, two, other = d["items"]
    assert one["passes_filters"] and one["result"]["pi"]["id"] == w["one"]["pi"]["id"]
    assert two["result"]["missing_roles"] == ["CRC"]
    assert other["passes_filters"] is False and other["result"] is None
    assert client.post(url, json={"site_id": w["one"]["site"]["id"]}, headers=A).status_code == 409

    lists = client.get("/api/shortlists", headers=A).json()
    assert next(x for x in lists if x["id"] == sl["id"])["item_count"] == 3

    r = client.get(f"/api/shortlists/{sl['id']}/export.csv", headers=A)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.startswith("﻿")
    rows = list(csv.reader(io.StringIO(r.text.lstrip("﻿")), delimiter=";"))
    assert rows[0] == ["Centar", "Ustanova", "Grad", "PI", "CRC", "Skor", "Pacijenata godišnje (indikacija)", "Aktivne studije PI-ja",
                       "GCP PI-ja", "Prolazi filtere", "Napomena"]
    first = dict(zip(rows[0], rows[1]))
    assert first["Centar"] == "UziJedan" and first["Grad"] == CITY and "UziJedan" in first["PI"] and "UziJedan" in first["CRC"]
    assert first["Pacijenata godišnje (indikacija)"] == "120" and first["GCP PI-ja"] == "važi" and first["Prolazi filtere"] == "da"
    assert "," in first["Skor"] and first["Napomena"] == "prvi izbor"
    assert dict(zip(rows[0], rows[3]))["Prolazi filtere"] == "ne"

    # note, remove, rename
    d = client.put(f"/api/shortlist-items/{other['id']}", json={"note": "nema tim"}, headers=A).json()
    assert d["items"][2]["note"] == "nema tim"
    d = client.request("DELETE", f"/api/shortlist-items/{other['id']}", headers=A).json()
    assert len(d["items"]) == 2
    assert client.put(f"/api/shortlists/{sl['id']}", json={"name": "Novo ime", "note": None}, headers=A).json()["name"] == "Novo ime"


def test_snapshot_when_site_stops_passing(client, A, sl_world):
    w = sl_world
    sl = client.post("/api/shortlists", json={"name": "Snimak", "search_profile": w["profile"]}, headers=A).json()
    site = pi_site(client, A, "UziSnimak")
    client.put(f"/api/sites/{site['site']['id']}", json={"employer_id": site["site"]["employer"]["id"], "name": "UziSnimak", "city": CITY}, headers=A)
    d = client.post(f"/api/shortlists/{sl['id']}/items", json={"site_id": site["site"]["id"]}, headers=A).json()
    assert d["items"][0]["passes_filters"]
    # PI stops taking studies -> live search drops the site, the stored snapshot is shown and marked
    client.put(f"/api/people/{site['pi']['id']}/availability", json={"availability_status": "NOT_AVAILABLE"}, headers=A)
    item = client.get(f"/api/shortlists/{sl['id']}", headers=A).json()["items"][0]
    assert item["passes_filters"] is False and item["from_snapshot"] is True and item["result"]["site"]["name"] == "UziSnimak"
    csv_text = client.get(f"/api/shortlists/{sl['id']}/export.csv", headers=A).text
    assert "ne (podaci iz snimka)" in csv_text


def test_shortlist_tenancy_and_validation(client, A, B, sl_world):
    w = sl_world
    sl = client.post("/api/shortlists", json={"name": "Tajno", "search_profile": w["profile"]}, headers=A).json()
    assert client.get(f"/api/shortlists/{sl['id']}", headers=B).status_code == 404
    assert client.get(f"/api/shortlists/{sl['id']}/export.csv", headers=B).status_code == 404
    assert sl["id"] not in {x["id"] for x in client.get("/api/shortlists", headers=B).json()}
    assert client.post(f"/api/shortlists/{sl['id']}/items", json={"site_id": w["one"]["site"]["id"]}, headers=B).status_code == 404
    assert client.request("DELETE", f"/api/shortlists/{sl['id']}", headers=B).status_code == 404
    # B cannot put A's site on its own list
    slb = client.post("/api/shortlists", json={"name": "B lista", "search_profile": w["profile"]}, headers=B).json()
    assert client.post(f"/api/shortlists/{slb['id']}/items", json={"site_id": w["one"]["site"]["id"]}, headers=B).status_code == 404
    assert client.post("/api/shortlists", json={"name": "x", "search_profile": {"indication_id": 99999999}}, headers=A).status_code == 422
    assert client.post("/api/shortlists", json={"name": "", "search_profile": w["profile"]}, headers=A).status_code == 422
    assert client.request("DELETE", f"/api/shortlists/{sl['id']}", headers=A).status_code == 204
    assert client.get(f"/api/shortlists/{sl['id']}", headers=A).status_code == 404


# ------------------------------------------------------------------ NFR-06
def test_person_export_and_delete(client, A, B):
    site = make_site(client, A, employer_name="GDPR bolnica", name="GDPR klinika")
    p = make_person(client, A, first_name="Brisana", last_name="Osoba", email="brisana@example.com")
    pid = p["id"]
    client.post(f"/api/people/{pid}/employments", json={"employer_name": "GDPR bolnica", "title": "Lekar", "start_date": "2015-01-01"}, headers=A)
    client.put(f"/api/people/{pid}/skills", json=[{"name": "Medidata Rave", "level": 4}], headers=A)
    client.post(f"/api/people/{pid}/qualifications", json={"type": "GCP", "expires_on": str(TODAY + timedelta(days=100))}, headers=A)
    client.put(f"/api/people/{pid}/indications", json=[{"code": "G35", "years": 5}], headers=A)
    client.post(f"/api/sites/{site['id']}/staff", json={"person_id": pid, "role": "PI", "start_date": "2020-01-01"}, headers=A)
    study = client.post("/api/studies", json={"title": "GDPR studija", "phase": "II", "indication_code": "G35"}, headers=A).json()
    ss = client.post(f"/api/studies/{study['id']}/sites", json={"site_id": site["id"], "status": "ENROLLING", "target_enrollment": 10,
                                                              "randomized": 4}, headers=A).json()
    client.post(f"/api/study-sites/{ss['id']}/roles", json={"person_id": pid, "role": "PI"}, headers=A)
    client.post(f"/api/study-sites/{ss['id']}/ratings", json={"person_id": pid, "dimension": "COMMUNICATION", "score": 4}, headers=A)
    client.post("/api/compliance-flags", json={"person_id": pid, "type": "AUDIT_FINDING", "found_on": str(TODAY)}, headers=A)

    r = client.get(f"/api/people/{pid}/export", headers=A)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["person"]["email"] == "brisana@example.com"
    for key in ("employments", "skills", "qualifications", "indications", "site_roles", "study_roles", "ratings", "compliance_flags"):
        assert len(data[key]) == 1, key
    assert data["skills"][0]["skill"] == "Medidata Rave"
    assert client.get(f"/api/people/{pid}/export", headers=B).status_code == 404
    assert client.request("DELETE", f"/api/people/{pid}", headers=B).status_code == 404

    assert client.request("DELETE", f"/api/people/{pid}", headers=A).status_code == 204
    assert client.get(f"/api/people/{pid}", headers=A).status_code == 404
    # related rows are gone, the site-level metrics stay (aggregate, no person)
    detail = client.get(f"/api/study-sites/{ss['id']}", headers=A).json()
    assert detail["randomized"] == 4 and detail["roles"] == []
    assert all(r["person_id"] != pid for r in client.get(f"/api/sites/{site['id']}/ratings", headers=A).json()["items"])
    assert all(f.get("person_id") != pid for f in client.get("/api/compliance-flags", headers=A).json())
    assert client.get(f"/api/sites/{site['id']}", headers=A).json()["staff_current"] == []
