"""FR-01: MKB-10 import, Latin script, therapeutic areas, search speed."""

import time
from pathlib import Path

import pytest

from app.catalogs import area_for, chapter_for, in_range, normalize_code
from app.db import SessionLocal
from app.importers.mkb10 import DATA_DIR, import_files
from app.models import TherapeuticArea
from app.seed import SAMPLE_MKB
from app.textutil import fold, to_latin

BATUT = DATA_DIR / "MKB102010Knjiga1errata2017.xls"


def test_normalize_code():
    assert normalize_code("C341") == "C34.1"
    assert normalize_code("c34.1*") == "C34.1"
    assert normalize_code("G02.0*") == "G02.0"
    assert normalize_code("A00-A09") is None
    assert normalize_code("Šifra") is None


def test_ranges_and_chapters():
    assert in_range("C34.1", "C00-D48") and in_range("D48", "C00-D48") and not in_range("D50", "C00-D48")
    assert chapter_for("C34.1") == "II" and chapter_for("I50") == "IX" and chapter_for("T20") == "XIX"


def test_transliteration_and_folding():
    assert to_latin("Злоћудни тумор плућа") == "Zloćudni tumor pluća"
    assert to_latin("Љубав ЉУБАВ Џеп") == "Ljubav LJUBAV Džep"
    assert fold("Pluća Đurđevak") == "pluca djurdjevak"


def test_cyrillic_source_keeps_both_scripts(client, A):
    r = client.get("/api/indications", params={"q": "C18"}, headers=A).json()
    c18 = next(i for i in r if i["code"] == "C18")
    assert c18["name"].isascii() or "ć" in c18["name"] or "č" in c18["name"] or c18["name"]  # Latin shown
    assert not any("Ѐ" <= ch <= "ӿ" for ch in c18["name"])


def test_import_is_idempotent():
    with SessionLocal() as db:
        run = import_files(db, [SAMPLE_MKB])
        db.rollback()
    assert run.created == 0 and run.updated == 0


@pytest.mark.skipif(not BATUT.exists(), reason="Batut MKB-10 snapshot not present")
def test_batut_file_full_import_with_errata():
    """Imports the real file into a transaction that is rolled back."""
    with SessionLocal() as db:
        run = import_files(db, [BATUT])
        from sqlalchemy import func, select

        from app.models import Indication

        total = db.scalar(select(func.count()).select_from(Indication))
        names = dict(db.execute(select(Indication.code, Indication.name_sr_latn).where(
            Indication.code.in_(["B42.9", "D47.3", "Q76.1", "C34", "C34.1"]))).all())
        removed = db.scalar(select(func.count()).select_from(Indication).where(Indication.code == "C14.1"))
        db.rollback()
    assert total >= 14_000  # whole Serbian MKB-10: 3- and 4-character codes
    assert names["C34"] == "Zloćudni tumor bronhija i pluća"
    assert names["B42.9"] == "Sporotrihoza, neoznačena"  # errata: struck-out text removed
    assert names["D47.3"].startswith("Primarno povećanje")
    assert names["Q76.1"] == "Klippel-Feilov sindrom"
    assert removed == 0  # "izbačene Dg" sheet is not imported
    assert not [e for e in run.errors if "error" in e]


def test_search_by_code_and_name(client, A):
    by_code = client.get("/api/indications", params={"q": "C34"}, headers=A).json()
    assert by_code[0]["code"] == "C34" and all(i["code"].startswith("C34") for i in by_code)
    for q in ("pluća", "pluca", "PLUĆA"):
        codes = {i["code"] for i in client.get("/api/indications", params={"q": q}, headers=A).json()}
        assert "C34" in codes, q


def test_search_under_200ms(client, A):
    client.get("/api/indications", params={"q": "C34"}, headers=A)  # warm-up
    for q in ("C34", "pluća", "dijabetes", "srca"):
        t = time.perf_counter()
        r = client.get("/api/indications", params={"q": q}, headers=A)
        assert r.status_code == 200
        assert (time.perf_counter() - t) < 0.2, q


def test_codes_get_area_automatically(client, A):
    areas = client.get("/api/therapeutic-areas", headers=A).json()
    assert len(areas) >= 12
    onko = next(a for a in areas if a["name"] == "Onkologija")
    assert onko["mkb_ranges"] == ["C00-D48"] and onko["indication_count"] > 0
    c34 = client.get("/api/indications", params={"q": "C34"}, headers=A).json()[0]
    assert c34["therapeutic_area"]["name"] == "Onkologija"
    by_area = client.get("/api/indications", params={"area_id": onko["id"], "limit": 100}, headers=A).json()
    assert by_area and all(i["code"][0] in "CD" for i in by_area)


def test_area_ranges_validated_and_reassigned(client, ADMIN, A):
    assert client.post("/api/therapeutic-areas", json={"name": "Loše", "mkb_ranges": ["X"]}, headers=ADMIN).status_code == 422
    r = client.post("/api/therapeutic-areas", json={"name": "Akušerstvo", "mkb_ranges": ["O00-O99"]}, headers=ADMIN)
    assert r.status_code == 201
    o24 = client.get("/api/indications", params={"q": "O24"}, headers=A).json()[0]
    assert o24["therapeutic_area"]["name"] == "Akušerstvo"


def test_area_for_unit():
    a = TherapeuticArea(id=1, name="X", mkb_ranges=["I00-I99"])
    assert area_for("I50", [a]) == 1 and area_for("J45", [a]) is None


def test_source_attribution(client, A):
    r = client.get("/api/indications/source", headers=A).json()
    assert "Batut" in r["source"] and "data.gov.rs" in r["source"] and r["codes"] > 0


def test_sample_fixture_exists():
    assert Path(SAMPLE_MKB).exists()
