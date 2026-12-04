"""NFR-09 / FR-13: a user of CRO A never gets rows of CRO B, for every list and detail endpoint.

Fixture `world` creates, through the API, one full set of rows per CRO plus shared rows (APP_ADMIN).
"""

import pytest

from tests.conftest import make_person, make_site

TENANT_ITEMS = ("person", "site", "employer", "staff", "qualification")


@pytest.fixture(scope="module")
def world(client, A, B, ADMIN):
    def build(h, tag):
        person = make_person(client, h, first_name=f"Ana{tag}", last_name=f"Tajna{tag}", email=f"ana@{tag}.test")
        site = make_site(client, h, employer_name=f"Privatna bolnica {tag}", name="Interno")
        prof = client.post(f"/api/sites/{site['id']}/staff",
                           json={"person_id": person["id"], "role": "PI", "start_date": "2024-01-01"}, headers=h).json()
        staff_id = prof["staff_current"][0]["id"]
        p = client.post(f"/api/people/{person['id']}/qualifications",
                        json={"type": "GCP", "expires_on": "2099-01-01"}, headers=h).json()
        client.put(f"/api/people/{person['id']}/skills", json=[{"name": f"Tajna veština {tag}", "level": 4}], headers=h)
        client.post(f"/api/people/{person['id']}/employments",
                    json={"employer_name": f"Privatna bolnica {tag}", "title": "Lekar", "start_date": "2020-01-01"}, headers=h)
        return {"person": person["id"], "site": site["id"], "employer": site["employer"]["id"], "staff": staff_id,
                "qualification": p["qualifications"][0]["id"], "employment": p["employments"][0]["id"] if p["employments"] else None}

    shared_site = make_site(client, ADMIN, employer_name="Zajednički KC", name="Klinika za kardiologiju")
    return {"A": build(A, "a"), "B": build(B, "b"), "shared_site": shared_site["id"], "shared_employer": shared_site["employer"]["id"]}


# ------------------------------------------------------------------ lists
def test_lists_hide_other_cro(client, A, B, world):
    for headers, mine, other in ((A, "A", "B"), (B, "B", "A")):
        people = client.get("/api/people", params={"limit": 100}, headers=headers).json()["items"]
        ids = {p["id"] for p in people}
        assert world[mine]["person"] in ids and world[other]["person"] not in ids

        sites = {s["id"] for s in client.get("/api/sites", headers=headers).json()}
        assert world[mine]["site"] in sites and world[other]["site"] not in sites
        assert world["shared_site"] in sites  # shared rows are visible to everyone

        employers = {e["id"] for e in client.get("/api/employers", headers=headers).json()}
        assert world[mine]["employer"] in employers and world[other]["employer"] not in employers
        assert world["shared_employer"] in employers


def test_search_by_other_cro_skill_finds_nothing(client, A, world):
    r = client.get("/api/people", params={"skills": ["Tajna veština b"]}, headers=A).json()
    assert r["total"] == 0
    # skill counts only count visible people
    counts = {s["name"]: s["people_count"] for s in client.get("/api/skills", headers=A).json()}
    assert counts.get("Tajna veština b", 0) == 0 and counts["Tajna veština a"] == 1


# ------------------------------------------------------------------ details: other CRO's row -> 404 (not 403)
def test_details_of_other_cro_are_404(client, A, world):
    b = world["B"]
    assert client.get(f"/api/people/{b['person']}", headers=A).status_code == 404
    assert client.get(f"/api/sites/{b['site']}", headers=A).status_code == 404
    assert client.get(f"/api/employers/{b['employer']}", headers=A).status_code == 404


def test_writes_to_other_cro_rows_are_404(client, A, world):
    b = world["B"]
    person_body = {"first_name": "X", "last_name": "Y"}
    calls = [
        ("put", f"/api/people/{b['person']}", person_body),
        ("delete", f"/api/people/{b['person']}", None),
        ("put", f"/api/people/{b['person']}/availability", {"availability_status": "AVAILABLE"}),
        ("put", f"/api/people/{b['person']}/indications", []),
        ("put", f"/api/people/{b['person']}/skills", []),
        ("post", f"/api/people/{b['person']}/qualifications", {"type": "GCP"}),
        ("put", f"/api/people/{b['person']}/qualifications/{b['qualification']}", {"type": "GCP"}),
        ("delete", f"/api/people/{b['person']}/qualifications/{b['qualification']}", None),
        ("post", f"/api/people/{b['person']}/employments", {"employer_name": "Z", "title": "T", "start_date": "2020-01-01"}),
        ("put", f"/api/sites/{b['site']}", {"employer_id": b["employer"], "name": "Hack"}),
        ("put", f"/api/sites/{b['site']}/indications", []),
        ("post", f"/api/sites/{b['site']}/staff", {"person_id": world["A"]["person"], "role": "CRC", "start_date": "2024-01-01"}),
        ("put", f"/api/site-staff/{b['staff']}", {"role": "PI", "start_date": "2024-01-01", "end_date": "2024-02-01"}),
        ("delete", f"/api/site-staff/{b['staff']}", None),
        ("put", f"/api/employers/{b['employer']}", {"name": "Hack"}),
    ]
    if b["employment"]:
        calls.append(("put", f"/api/employments/{b['employment']}", {"employer_name": "Z", "title": "T", "start_date": "2020-01-01"}))
        calls.append(("delete", f"/api/employments/{b['employment']}", None))
    for method, url, body in calls:
        kwargs = {"headers": A}
        if body is not None:
            kwargs["json"] = body
        r = client.request(method.upper(), url, **kwargs)
        assert r.status_code == 404, (method, url, r.status_code, r.text)


def test_cannot_add_other_cro_person_to_own_site(client, A, world):
    r = client.post(f"/api/sites/{world['A']['site']}/staff",
                    json={"person_id": world["B"]["person"], "role": "CRC", "start_date": "2024-01-01"}, headers=A)
    assert r.status_code == 404


# ------------------------------------------------------------------ shared rows: read yes, change 403
def test_cro_cannot_change_shared_rows(client, A, world):
    assert client.get(f"/api/sites/{world['shared_site']}", headers=A).status_code == 200
    r = client.put(f"/api/sites/{world['shared_site']}", json={"employer_id": world["shared_employer"], "name": "Hack"}, headers=A)
    assert r.status_code == 403
    assert client.put(f"/api/employers/{world['shared_employer']}", json={"name": "Hack"}, headers=A).status_code == 403
    assert client.post("/api/therapeutic-areas", json={"name": "Hack", "mkb_ranges": []}, headers=A).status_code == 403


def test_shared_site_shows_each_cro_only_its_own_staff_and_numbers(client, A, B, world):
    sid = world["shared_site"]
    pa = make_person(client, A, first_name="Pera", last_name="AlfaPI")
    pb = make_person(client, B, first_name="Mika", last_name="BetaPI")
    client.post(f"/api/sites/{sid}/staff", json={"person_id": pa["id"], "role": "PI", "start_date": "2023-01-01"}, headers=A)
    client.post(f"/api/sites/{sid}/staff", json={"person_id": pb["id"], "role": "PI", "start_date": "2023-01-01"}, headers=B)
    client.put(f"/api/sites/{sid}/indications", json=[{"code": "I50", "patients_per_year": 100}], headers=A)
    client.put(f"/api/sites/{sid}/indications", json=[{"code": "I50", "patients_per_year": 7}], headers=B)

    a_view = client.get(f"/api/sites/{sid}", headers=A).json()
    assert [s["person"]["id"] for s in a_view["staff_current"]] == [pa["id"]]
    assert [i["patients_per_year"] for i in a_view["indications"]] == [100]
    b_view = client.get(f"/api/sites/{sid}", headers=B).json()
    assert [s["person"]["id"] for s in b_view["staff_current"]] == [pb["id"]]
    assert [i["patients_per_year"] for i in b_view["indications"]] == [7]


# ------------------------------------------------------------------ ownership of new rows
def test_new_row_gets_own_org_and_request_value_is_ignored(client, A, world, org_ids):
    p = make_person(client, A, first_name="Novi", last_name="Red", organization_id=org_ids["CRO B"])
    assert p["organization_id"] == org_ids["CRO A"]
    assert p["data_source"] == "CRO"
    s = make_site(client, A, employer_name="Nova ustanova A", organization_id=None)
    assert s["organization_id"] == org_ids["CRO A"]
    assert s["employer"]["id"] and client.get(f"/api/employers/{s['employer']['id']}", headers=A).json()["organization_id"] == org_ids["CRO A"]


def test_same_name_in_two_cros_does_not_conflict(client, A, B):
    """Unique names are per owner: CRO B must not get a 409 that would reveal CRO A's row."""
    assert client.post("/api/employers", json={"name": "Ista Klinika"}, headers=A).status_code == 201
    assert client.post("/api/employers", json={"name": "Ista Klinika"}, headers=B).status_code == 201
    make_person(client, A, email="isti@mail.test")
    make_person(client, B, email="isti@mail.test")


def test_colleague_in_same_cro_sees_rows(client, A2, world):
    assert client.get(f"/api/people/{world['A']['person']}", headers=A2).status_code == 200


# ------------------------------------------------------------------ APP_ADMIN
def test_admin_sees_everything_and_can_filter(client, ADMIN, world, org_ids):
    ids = {p["id"] for p in client.get("/api/people", params={"limit": 100}, headers=ADMIN).json()["items"]}
    assert {world["A"]["person"], world["B"]["person"]} <= ids
    only_a = client.get("/api/sites", params={"organization_id": org_ids["CRO A"]}, headers=ADMIN).json()
    only_a_ids = {s["id"] for s in only_a}
    assert world["A"]["site"] in only_a_ids and world["B"]["site"] not in only_a_ids and world["shared_site"] in only_a_ids
    assert client.get(f"/api/sites/{world['B']['site']}", params={"organization_id": org_ids["CRO A"]}, headers=ADMIN).status_code == 404


def test_admin_can_change_owner(client, ADMIN, A, B, org_ids):
    p = make_person(client, A, first_name="Seli", last_name="Se")
    body = {"first_name": "Seli", "last_name": "Se", "organization_id": org_ids["CRO B"]}
    assert client.put(f"/api/people/{p['id']}", json=body, headers=ADMIN).json()["organization_id"] == org_ids["CRO B"]
    assert client.get(f"/api/people/{p['id']}", headers=A).status_code == 404
    assert client.get(f"/api/people/{p['id']}", headers=B).status_code == 200


def test_admin_creates_shared_rows_by_default(client, ADMIN):
    s = make_site(client, ADMIN, employer_name="Još jedan KC")
    assert s["organization_id"] is None


def test_organization_param_is_ignored_for_cro_admin(client, A, world, org_ids):
    r = client.get(f"/api/people/{world['B']['person']}", params={"organization_id": org_ids["CRO B"]}, headers=A)
    assert r.status_code == 404
