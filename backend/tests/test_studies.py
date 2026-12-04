"""FR-05 studies, FR-06 ratings, FR-07 compliance (+ tenancy for the new endpoints, NFR-04 audit trail)."""

from datetime import date, timedelta

import pytest

from app.studies import allowed_transition, derived_metrics
from tests.conftest import TODAY, make_person, make_site


def make_study(client, h, **kw):
    r = client.post("/api/studies", json={"title": kw.pop("title", "Test studija faze 3"), "phase": "III", "indication_code": "J44", **kw}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def add_site(client, h, study_id, site_id, **kw):
    r = client.post(f"/api/studies/{study_id}/sites", json={"site_id": site_id, **kw}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture(scope="module")
def setup(client, A, B):
    site = make_site(client, A, employer_name="Studijska bolnica A", name="Klinika za pulmologiju")
    pi = make_person(client, A, first_name="Pera", last_name="Pi")
    crc = make_person(client, A, first_name="Cica", last_name="Crc")
    study = make_study(client, A)
    ss = add_site(client, A, study["id"], site["id"], status="ENROLLING", selected_on="2025-01-10", activated_on="2025-04-01",
                  first_patient_on="2025-04-20", target_enrollment=10, screened=12, randomized=8, screen_failed=4,
                  discontinued=2, major_deviations=1, feasibility_sent_on="2024-11-01", feasibility_returned_on="2024-11-11")
    client.post(f"/api/study-sites/{ss['id']}/roles", json={"person_id": pi["id"], "role": "PI", "start_date": "2025-01-10"}, headers=A)
    client.post(f"/api/study-sites/{ss['id']}/roles", json={"person_id": crc["id"], "role": "CRC"}, headers=A)
    return {"site": site, "pi": pi, "crc": crc, "study": study, "ss": ss}


# ------------------------------------------------------------------ unit
def test_transitions():
    assert allowed_transition("IDENTIFIED", "SELECTED")  # skipping forward is fine
    assert allowed_transition("ENROLLING", "HALTED") and allowed_transition("HALTED", "ENROLLING")
    assert not allowed_transition("CLOSED", "ENROLLING")
    assert not allowed_transition("ENROLLING", "START_UP")
    assert not allowed_transition("NOT_SELECTED", "SELECTED")
    assert not allowed_transition("ENROLLING", "NOT_SELECTED")


def test_derived_unit():
    class SS:
        randomized, target_enrollment, discontinued, major_deviations = 8, 10, 2, 1
        selected_on, activated_on, first_patient_on = date(2025, 1, 10), date(2025, 4, 1), date(2025, 4, 20)
        feasibility_sent_on, feasibility_returned_on = date(2024, 11, 1), date(2024, 11, 11)

    d = derived_metrics(SS)
    assert d == {"enrollment_ratio": 0.8, "retention_rate": 0.75, "deviation_rate": 0.125, "days_to_activation": 81,
                 "days_to_first_patient": 19, "feasibility_response_days": 10}


# ------------------------------------------------------------------ FR-05
def test_study_site_derived_values_in_api(client, A, setup):
    r = client.get(f"/api/study-sites/{setup['ss']['id']}", headers=A).json()
    assert r["derived"]["enrollment_ratio"] == 0.8 and r["derived"]["days_to_activation"] == 81
    assert {x["role"] for x in r["roles"]} == {"PI", "CRC"}
    assert r["study"]["indication"]["code"] == "J44" and r["study"]["therapeutic_area"]["name"] == "Pulmologija"


def test_milestones_must_be_chronological(client, A, setup):
    r = client.post(f"/api/studies/{setup['study']['id']}/sites",
                    json={"site_id": setup["site"]["id"], "selected_on": "2025-05-01", "activated_on": "2025-04-01"}, headers=A)
    assert r.status_code == 422 and "activated_on" in r.json()["detail"]
    body = {"status": "ENROLLING", "selected_on": "2025-01-10", "activated_on": "2025-04-01", "first_patient_on": "2025-03-01"}
    assert client.put(f"/api/study-sites/{setup['ss']['id']}", json=body, headers=A).status_code == 422
    body = {"status": "ENROLLING", "screened": 3, "randomized": 5}
    assert client.put(f"/api/study-sites/{setup['ss']['id']}", json=body, headers=A).status_code == 422


def test_status_transition_and_audit_trail(client, A, setup):
    other = make_site(client, A, employer_name="Studijska bolnica A", name="Klinika za kardiologiju")
    ss = add_site(client, A, setup["study"]["id"], other["id"], status="ENROLLING", selected_on="2025-01-01")
    url = f"/api/study-sites/{ss['id']}"
    closed = {"status": "CLOSED", "selected_on": "2025-01-01", "closed_on": "2025-12-01", "randomized": 5}
    assert client.put(url, json=closed, headers=A).json()["status"] == "CLOSED"
    r = client.put(url, json={**closed, "status": "ENROLLING"}, headers=A)
    assert r.status_code == 422 and "not allowed" in r.json()["detail"]
    # NFR-04: the change keeps old values, who and when
    revs = client.get(f"{url}/revisions", headers=A).json()
    assert revs[-1]["old"]["status"] == "ENROLLING" and revs[-1]["new"]["status"] == "CLOSED"
    assert revs[-1]["old"]["randomized"] is None and revs[-1]["new"]["randomized"] == 5 and revs[-1]["created_by"]


def test_confidential_study_is_masked_for_others(client, A, A2, B, setup):
    st = make_study(client, A, title="Tajna studija XYZ-123", sponsor_name="Tajni sponzor", is_confidential=True,
                    start_date="2024-03-01")
    own = client.get(f"/api/studies/{st['id']}", headers=A).json()
    assert own["title"] == "Tajna studija XYZ-123" and own["masked"] is False
    colleague = client.get(f"/api/studies/{st['id']}", headers=A2).json()
    assert colleague["masked"] is True and colleague["title"] == "Poverljiva studija"
    assert colleague["sponsor_name"] is None and colleague["indication"] is None and colleague["protocol_code"] is None
    assert colleague["phase"] == "III" and colleague["year"] == 2024 and colleague["therapeutic_area"]["name"] == "Pulmologija"
    # not even findable by its title
    found = client.get("/api/studies", params={"q": "XYZ-123"}, headers=A2).json()
    assert found["total"] == 0
    assert client.get(f"/api/studies/{st['id']}", headers=B).status_code == 404


def test_public_rows_cannot_be_changed_by_cro(client, ADMIN, A):
    site = make_site(client, ADMIN, employer_name="Javna bolnica", name="Klinika za neurologiju")
    st = client.post("/api/studies", json={"title": "Javna studija", "public_id": "NCT00000001"}, headers=ADMIN).json()
    ss = add_site(client, ADMIN, st["id"], site["id"], status="START_UP")
    assert client.get(f"/api/study-sites/{ss['id']}", headers=A).status_code == 200
    assert client.put(f"/api/study-sites/{ss['id']}", json={"status": "ACTIVATED"}, headers=A).status_code == 403
    assert client.put(f"/api/studies/{st['id']}", json={"title": "x"}, headers=A).status_code == 403
    # public records have no ratings
    r = client.post(f"/api/study-sites/{ss['id']}/ratings", json={"dimension": "COMMUNICATION", "score": 4}, headers=A)
    assert r.status_code == 422


def test_study_tenancy(client, B, setup):
    assert client.get(f"/api/studies/{setup['study']['id']}", headers=B).status_code == 404
    assert client.get(f"/api/study-sites/{setup['ss']['id']}", headers=B).status_code == 404
    assert client.put(f"/api/study-sites/{setup['ss']['id']}", json={"status": "ENROLLING"}, headers=B).status_code == 404
    assert client.post(f"/api/study-sites/{setup['ss']['id']}/ratings", json={"dimension": "COMMUNICATION", "score": 4}, headers=B).status_code == 404
    ids = {x["id"] for x in client.get("/api/studies", params={"limit": 200}, headers=B).json()["items"]}
    assert setup["study"]["id"] not in ids
    assert client.get(f"/api/sites/{setup['site']['id']}/ratings", headers=B).status_code == 404


def test_site_and_person_profile_show_studies(client, A, setup):
    site = client.get(f"/api/sites/{setup['site']['id']}", headers=A).json()
    assert setup["study"]["id"] in {x["study"]["id"] for x in site["studies"]}
    assert any(e["area"] == "Pulmologija" and e["own_studies"] >= 1 for e in site["experience"])
    pi = client.get(f"/api/people/{setup['pi']['id']}", headers=A).json()
    assert pi["studies"][0]["role"] == "PI" and pi["active_studies"] == 1


# ------------------------------------------------------------------ FR-06
def test_ratings_rules(client, A, A2, setup):
    url = f"/api/study-sites/{setup['ss']['id']}/ratings"
    assert client.post(url, json={"dimension": "COMMUNICATION", "score": 6}, headers=A).status_code == 422
    assert client.post(url, json={"dimension": "COMMUNICATION", "score": 4, "comment": "x" * 281}, headers=A).status_code == 422
    stranger = make_person(client, A, first_name="Bez", last_name="Uloge")
    assert client.post(url, json={"person_id": stranger["id"], "dimension": "COMMUNICATION", "score": 4}, headers=A).status_code == 422

    pi = setup["pi"]["id"]
    first = client.post(url, json={"person_id": pi, "dimension": "TIMELINESS", "score": 2}, headers=A).json()
    assert first["created_by"] is not None
    client.post(url, json={"person_id": pi, "dimension": "TIMELINESS", "score": 4}, headers=A2)
    s = {d["dimension"]: d for d in client.get(f"/api/people/{pi}/ratings", headers=A).json()["summary"]}
    assert s["TIMELINESS"] == {"dimension": "TIMELINESS", "average": None, "count": 2}  # < 3 ratings: no average
    client.post(url, json={"person_id": pi, "dimension": "TIMELINESS", "score": 3}, headers=A)
    s = {d["dimension"]: d for d in client.get(f"/api/people/{pi}/ratings", headers=A).json()["summary"]}
    assert s["TIMELINESS"]["average"] == 3.0 and s["TIMELINESS"]["count"] == 3

    # correction: new row replaces the old one in the average; the old row stays
    fix = client.post(url, json={"person_id": pi, "dimension": "TIMELINESS", "score": 5, "replaces_id": first["id"]}, headers=A)
    assert fix.status_code == 201
    body = client.get(f"/api/people/{pi}/ratings", headers=A).json()
    s = {d["dimension"]: d for d in body["summary"]}
    assert s["TIMELINESS"]["average"] == 4.0 and s["TIMELINESS"]["count"] == 3
    old = next(x for x in body["items"] if x["id"] == first["id"])
    assert old["replaced"] is True and old["score"] == 2
    # a rating is never changed or deleted
    assert client.request("DELETE", f"{url}/{first['id']}", headers=A).status_code in (404, 405)
    assert client.post(url, json={"person_id": pi, "dimension": "TIMELINESS", "score": 1, "replaces_id": first["id"]}, headers=A).status_code == 422


def test_site_rating_summary(client, A, setup):
    url = f"/api/study-sites/{setup['ss']['id']}/ratings"
    for score in (5, 4, 3):
        client.post(url, json={"dimension": "DATA_QUALITY", "score": score}, headers=A)
    s = {d["dimension"]: d for d in client.get(f"/api/sites/{setup['site']['id']}/ratings", headers=A).json()["summary"]}
    assert s["DATA_QUALITY"]["average"] == 4.0
    prof = client.get(f"/api/sites/{setup['site']['id']}", headers=A).json()
    assert {d["dimension"]: d["average"] for d in prof["ratings"]}["DATA_QUALITY"] == 4.0


# ------------------------------------------------------------------ FR-07
def test_compliance_flags(client, A, B, setup):
    p = make_person(client, A, first_name="Zabranjen", last_name="Istrazivac")
    r = client.post("/api/compliance-flags", json={"person_id": p["id"], "type": "DEBARMENT", "severity": "CRITICAL",
                                                    "found_on": str(TODAY - timedelta(days=10))}, headers=A)
    assert r.status_code == 201 and r.json()["active"] is True
    prof = client.get(f"/api/people/{p['id']}", headers=A).json()
    assert prof["debarred"] is True and prof["compliance"][0]["type"] == "DEBARMENT"
    # resolved -> no longer excluding
    body = {"person_id": p["id"], "type": "DEBARMENT", "severity": "CRITICAL", "found_on": str(TODAY - timedelta(days=10)),
            "resolved_on": str(TODAY - timedelta(days=1))}
    assert client.put(f"/api/compliance-flags/{r.json()['id']}", json=body, headers=A).json()["active"] is False
    assert client.get(f"/api/people/{p['id']}", headers=A).json()["debarred"] is False

    # other findings are shown as a badge and do not exclude
    f = client.post("/api/compliance-flags", json={"site_id": setup["site"]["id"], "type": "AUDIT_FINDING", "severity": "MAJOR",
                                                    "found_on": str(TODAY)}, headers=A).json()
    site = client.get(f"/api/sites/{setup['site']['id']}", headers=A).json()
    assert site["compliance"][0]["id"] == f["id"] and site["compliance"][0]["active"]
    assert client.post("/api/compliance-flags", json={"type": "OTHER", "found_on": str(TODAY)}, headers=A).status_code == 422
    # tenancy
    assert client.put(f"/api/compliance-flags/{f['id']}", json={"site_id": setup["site"]["id"], "type": "OTHER", "found_on": str(TODAY)}, headers=B).status_code == 404
    assert f["id"] not in {x["id"] for x in client.get("/api/compliance-flags", headers=B).json()}


def test_unmapped_studies_admin_mapping(client, ADMIN, A):
    st = client.post("/api/studies", json={"title": "Studija bez indikacije", "public_id": "NCT00000002"}, headers=ADMIN).json()
    rows = client.get("/api/admin/unmapped-studies", params={"limit": 500}, headers=ADMIN).json()
    assert st["id"] in {x["id"] for x in rows}
    assert client.get("/api/admin/unmapped-studies", headers=A).status_code == 403
    mapped = client.put(f"/api/studies/{st['id']}/indication", json={"code": "G35"}, headers=ADMIN).json()
    assert mapped["indication"]["code"] == "G35"
