"""FR-08 "Nađi tim" API: hard filters, ranking, breakdown, badges, missing roles, tenancy; FR-09 people filters."""

from datetime import timedelta

import pytest

from tests.conftest import TODAY, make_person, make_site

CITY = "Pretragagrad"
FREEZER = "-80°C zamrzivač"


def gcp(client, h, pid, days=400):
    client.post(f"/api/people/{pid}/qualifications", json={"type": "GCP", "expires_on": str(TODAY + timedelta(days=days))}, headers=h)


def staff(client, h, site_id, pid, role, start="2020-01-01", **kw):
    r = client.post(f"/api/sites/{site_id}/staff", json={"person_id": pid, "role": role, "start_date": start, **kw}, headers=h)
    assert r.status_code in (200, 201), r.text


def pi_site(client, h, name, *, indication="G35", gcp_days=400, availability="AVAILABLE", equipment=(), crc=True):
    site = make_site(client, h, employer_name=f"Bolnica {name}", name=name, city=CITY, equipment=list(equipment))
    pi = make_person(client, h, first_name="PI", last_name=name, specialty="Neurologija", languages=["en"])
    if gcp_days is not None:
        gcp(client, h, pi["id"], gcp_days)
    if indication:
        client.put(f"/api/people/{pi['id']}/indications", json=[{"code": indication, "years": 10}], headers=h)
    if availability:
        client.put(f"/api/people/{pi['id']}/availability", json={"availability_status": availability}, headers=h)
    staff(client, h, site["id"], pi["id"], "PI", research_fte=0.5)
    crc_p = None
    if crc:
        crc_p = make_person(client, h, first_name="CRC", last_name=name)
        gcp(client, h, crc_p["id"])
        staff(client, h, site["id"], crc_p["id"], "CRC", start="2021-01-01")
    return {"site": site, "pi": pi, "crc": crc_p}


@pytest.fixture(scope="module")
def world(client, A):
    w = {}
    w["best"] = pi_site(client, A, "Najbolji", equipment=[FREEZER, "centrifuga"])
    client.put(f"/api/sites/{w['best']['site']['id']}/indications", json=[{"code": "G35", "patients_per_year": 300}], headers=A)
    study = client.post("/api/studies", json={"title": "MS studija", "phase": "III", "indication_code": "G35"}, headers=A).json()
    ss = client.post(f"/api/studies/{study['id']}/sites", json={
        "site_id": w["best"]["site"]["id"], "status": "CLOSED", "feasibility_sent_on": "2022-01-01", "feasibility_returned_on": "2022-01-06",
        "selected_on": "2022-02-01", "activated_on": "2022-05-01", "first_patient_on": "2022-05-20", "last_patient_on": "2023-01-10",
        "closed_on": "2024-01-10", "target_enrollment": 10, "screened": 14, "randomized": 11, "discontinued": 1,
        "major_deviations": 0, "avg_query_response_days": 3}, headers=A).json()
    client.post(f"/api/study-sites/{ss['id']}/roles", json={"person_id": w["best"]["pi"]["id"], "role": "PI"}, headers=A)
    for dim, score in (("COMMUNICATION", 5), ("COMMUNICATION", 4), ("COMMUNICATION", 5)):
        client.post(f"/api/study-sites/{ss['id']}/ratings", json={"dimension": dim, "score": score}, headers=A)
    w["new"] = pi_site(client, A, "Nov", indication="G20", crc=False)  # area experience only, no CRC, no history
    w["no_gcp"] = pi_site(client, A, "BezGCP", gcp_days=-5)
    w["debarred"] = pi_site(client, A, "Zabrana")
    client.post("/api/compliance-flags", json={"person_id": w["debarred"]["pi"]["id"], "type": "DEBARMENT", "severity": "CRITICAL",
                                               "found_on": str(TODAY - timedelta(days=3))}, headers=A)
    w["busy"] = pi_site(client, A, "Zauzet", availability="NOT_AVAILABLE")
    w["other_area"] = pi_site(client, A, "Pulmo", indication="J44")
    w["no_pi"] = {"site": make_site(client, A, employer_name="Bolnica bez PI", name="BezPI", city=CITY)}
    # an active audit finding on the new site is a badge, not an exclusion
    client.post("/api/compliance-flags", json={"site_id": w["new"]["site"]["id"], "type": "AUDIT_FINDING", "severity": "MINOR",
                                               "found_on": str(TODAY)}, headers=A)
    w["g35"] = client.get("/api/indications", params={"q": "G35"}, headers=A).json()[0]["id"]
    return w


def search(client, h, world, **kw):
    r = client.post("/api/search/sites", json={"indication_id": world["g35"], "city": CITY, **kw}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_hard_filters(client, A, world):
    res = search(client, A, world)
    names = [x["site"]["name"] for x in res["items"]]
    assert names == ["Najbolji", "Nov"]
    excluded = {x["code"]: x["count"] for x in res["excluded"]}
    assert excluded == {"no_pi": 1, "no_experience": 1, "no_gcp": 1, "debarred": 1, "not_available": 1}


def test_result_card_contents(client, A, world):
    best, new = search(client, A, world)["items"]
    assert best["employer"]["name"] == "Bolnica Najbolji" and best["pi"]["id"] == world["best"]["pi"]["id"]
    assert best["pi"]["studies_in_indication"] == 1 and best["patients_per_year"] == 300
    assert [m["role"] for m in best["team"]] == ["PI", "CRC"] and best["team"][1]["tenure_months"] > 12
    assert best["missing_parts"] == [] and best["missing_roles"] == []
    assert {p["key"] for p in best["parts"]} == {"patients", "experience", "performance", "capacity", "startup", "cooperation"}
    assert sum(p["points"] for p in best["parts"]) == pytest.approx(best["score"], abs=0.5)
    codes = {b["code"] for b in best["badges"]}
    assert "GCP_VALID" in codes and "NEW_SITE" not in codes

    # new site: no CRC -> stays in results with "nedostaje uloga", missing parts flagged, compliance badge
    assert new["missing_roles"] == ["CRC"]
    labels = {b["label"] for b in new["badges"]}
    assert "Nedostaje uloga: CRC" in labels and "Nov centar" in labels and "Nalaz usklađenosti" in labels
    assert set(new["missing_parts"]) >= {"performance", "startup", "cooperation", "patients"}
    assert all(p["points"] is None for p in new["parts"] if not p["has_data"])
    assert 0 < new["score"] <= 100


def test_equipment_is_hard_filter(client, A, world):
    res = search(client, A, world, required_equipment=[FREEZER.upper()])
    assert [x["site"]["name"] for x in res["items"]] == ["Najbolji"]
    assert {x["code"]: x["count"] for x in res["excluded"]}["equipment"] >= 6


def test_required_roles_and_soft_badges(client, A, world):
    res = search(client, A, world, required_roles=["PI", "CRC", "PHARMACIST"], languages=["de"], required_skills=["Medidata Rave"])
    best = res["items"][0]
    assert best["missing_roles"] == ["PHARMACIST"]
    codes = {b["code"] for b in best["badges"]}
    assert {"MISSING_ROLE", "LANGUAGE", "SKILL"} <= codes


def test_weights_change_order_and_echo(client, A, world):
    res = search(client, A, world, weights={"patients": 0, "performance": 0, "startup": 0, "cooperation": 0, "experience": 0, "capacity": 100})
    assert res["weights"]["capacity"] == 100 and res["weights"]["patients"] == 0
    by = {x["site"]["name"]: x for x in res["items"]}
    assert by["Najbolji"]["score"] > by["Nov"]["score"]  # CRC + backup-free capacity differs
    weights_used = {p["key"]: p["weight"] for p in by["Najbolji"]["parts"]}
    assert weights_used["capacity"] == 100


def test_pagination(client, A, world):
    res = search(client, A, world, limit=1, offset=1)
    assert res["total"] == 2 and [x["site"]["name"] for x in res["items"]] == ["Nov"]


def test_tenancy_other_cro_sees_nothing(client, B, world):
    res = search(client, B, world)
    assert res["total"] == 0 and res["items"] == []


def test_admin_sees_with_org_filter(client, ADMIN, world, org_ids):
    r = client.post("/api/search/sites", params={"organization_id": org_ids["CRO A"]},
                    json={"indication_id": world["g35"], "city": CITY}, headers=ADMIN).json()
    assert r["total"] == 2
    r = client.post("/api/search/sites", params={"organization_id": org_ids["CRO B"]},
                    json={"indication_id": world["g35"], "city": CITY}, headers=ADMIN).json()
    assert r["total"] == 0


def test_validation_and_options(client, A, world):
    assert client.post("/api/search/sites", json={"city": CITY}, headers=A).status_code == 422
    assert client.post("/api/search/sites", json={"indication_id": 99999999}, headers=A).status_code == 422
    assert client.post("/api/search/sites", json={"indication_id": world["g35"], "required_roles": ["CRA"]}, headers=A).status_code == 422
    assert client.post("/api/search/sites", json={"indication_id": world["g35"]}).status_code == 401
    opts = client.get("/api/search/options", headers=A).json()
    assert FREEZER in opts["equipment"] and opts["weights"]["patients"] == 30
    assert FREEZER not in client.get("/api/search/options", headers=client_b_headers(client)).json()["equipment"]


def client_b_headers(client):
    from tests.conftest import auth
    return auth(client, "b1@test.local")


# ------------------------------------------------------------------ FR-09 people search by role
def test_people_role_filters(client, A, B, world):
    base = {"city": CITY, "limit": 100}
    crcs = client.get("/api/people", params={**base, "role": "CRC"}, headers=A).json()
    names = {x["last_name"] for x in crcs["items"]}
    assert "Najbolji" in names and "Nov" not in names
    item = next(x for x in crcs["items"] if x["last_name"] == "Najbolji")
    assert item["current_roles"][0]["role"] == "CRC" and item["current_roles"][0]["city"] == CITY
    assert item["gcp_valid"] is True and item["current_roles"][0]["tenure_months"] > 12

    pis = client.get("/api/people", params={**base, "role": "PI"}, headers=A).json()["items"]
    assert len(pis) == 6
    assert {x["last_name"] for x in client.get("/api/people", params={**base, "role": "PI", "gcp_valid": True}, headers=A).json()["items"]} \
        == {"Najbolji", "Nov", "Zabrana", "Zauzet", "Pulmo"}
    assert [x["last_name"] for x in client.get("/api/people", params={**base, "role": "PI", "gcp_valid": False}, headers=A).json()["items"]] == ["BezGCP"]
    avail = {x["last_name"] for x in client.get("/api/people", params={**base, "role": "PI", "available_only": True}, headers=A).json()["items"]}
    assert "Zauzet" not in avail and "Najbolji" in avail

    g35 = client.get("/api/people", params={**base, "indication_id": world["g35"]}, headers=A).json()["items"]
    assert {x["last_name"] for x in g35} == {"Najbolji", "BezGCP", "Zabrana", "Zauzet"}
    area_id = client.get("/api/indications", params={"q": "G35"}, headers=A).json()[0]["therapeutic_area"]["id"]
    by_area = client.get("/api/people", params={**base, "therapeutic_area_id": area_id}, headers=A).json()["items"]
    assert "Nov" in {x["last_name"] for x in by_area} and "Pulmo" not in {x["last_name"] for x in by_area}
    assert by_area[0]["areas"]

    assert client.get("/api/people", params={**base, "role": "CRC", "min_tenure_months": 1200}, headers=A).json()["total"] == 0
    # old filters still combine with the new ones; other CRO sees nothing
    assert client.get("/api/people", params={**base, "role": "PI", "q": "Najbolji"}, headers=A).json()["total"] == 1
    assert client.get("/api/people", params={**base, "role": "PI"}, headers=B).json()["total"] == 0
