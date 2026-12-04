"""FR-14: public data import (ALIMS PDF agendas, ClinicalTrials.gov) and name matching."""

from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.importers import alims, ctgov
from app.importers.alims import parse_entry, parse_pdf, split_institutions
from app.importers.normalize import is_generic_site, match_clinic, match_indication, match_institution, match_phase
from app.models import Employer, InstitutionAlias, Site, Study, StudySite

ALIMS_FILES = alims.default_files()
CTGOV_FILES = ctgov.default_files()


# ------------------------------------------------------------------ matching (unit)
@pytest.mark.parametrize("text,expected", [
    ("UNIVERZITETSKI KLINIČKI CENTAR SRBIJE", "Univerzitetski klinički centar Srbije"),
    ("Clinical Center of Serbia", "Univerzitetski klinički centar Srbije"),
    ("University Clinical Centre of Kragujevac", "Univerzitetski klinički centar Kragujevac"),
    ("Clinical Center Nis", "Univerzitetski klinički centar Niš"),
    ("Clin. Centre Vojvodina, Clin. endocr., diab. and met. dis.", "Univerzitetski klinički centar Vojvodine"),
    ('KLINIČKO-BOLNIČKI CENTAR "DR DRAGIŠA MIŠOVIĆ- DEDINjE"', "Kliničko-bolnički centar „Dr Dragiša Mišović – Dedinje“"),
    ('INSTITUT ZA KARDIOVASKULARNE BOLESTI "DEDINjE"', "Institut za kardiovaskularne bolesti „Dedinje“"),
    ("Military Medical Academy", "Vojnomedicinska akademija"),
    ("Institute for Pulmonary Diseases of Vojvodina", "Institut za plućne bolesti Vojvodine"),
    ("General Hospital Uzice", "Zdravstveni centar Užice"),
    ("OPŠTA BOLNICA SREMSKA MITROVICA", "Opšta bolnica Sremska Mitrovica"),
    ('General Hospital "Djordje Joanovic"', "Opšta bolnica „Đorđe Joanović“ Zrenjanin"),
])
def test_match_institution(text, expected):
    assert match_institution(text).name == expected


def test_match_institution_by_city():
    assert match_institution("University Clinical Center", "Niš").name == "Univerzitetski klinički centar Niš"
    assert match_institution("Institute of Cardiovascular Diseases", "Sremska Kamenica").name == "Institut za kardiovaskularne bolesti Vojvodine"
    assert match_institution("Some Private Practice") is None


def test_generic_sites_are_skipped():
    for name in ("Research Site", "Novartis Investigative Site", "Novo Nordisk Investigational Site", "", "Site RS38102", "Local Institution - 889"):
        assert is_generic_site(name), name
    assert not is_generic_site("Clinical Center of Serbia")


@pytest.mark.parametrize("text,expected", [
    ("Klinika za pulmologiju", "Klinika za pulmologiju"),
    ("Klinika za internu medicinu, Služba pulmologije sa pneumoftiziologijom", "Klinika za pulmologiju"),
    ("Klinika za kardiovaskularne bolesti Odeljenje za lečenje hroničnih srčanih bolesnika", "Klinika za kardiologiju"),
    ("Internal Diseases Clinic, Endocrinology department", "Klinika za endokrinologiju, dijabetes i bolesti metabolizma"),
    ("Clinic for Oncology", "Klinika za onkologiju"),
])
def test_match_clinic(text, expected):
    assert match_clinic(text) == expected


def test_phase_and_indication():
    assert match_phase("studija faze 3 za procenu") == ("III", "III")
    assert match_phase("Otvorena, randomizovana studija faze 2/3 telisotuzumab") == ("III", "II/III")
    assert match_phase("studija 2. faze sa paralelnim grupama")[0] == "II"
    assert match_phase("Phase IV observational")[0] == "IV"
    assert match_indication("kod pacijenata sa umerenom do teškom hroničnom opstruktivnom bolešću pluća (HOBP)") == "J44"
    assert match_indication("odraslih sa shizofrenijom") == "F20"
    assert match_indication("Non-Small Cell Lung Cancer") == "C34"
    assert match_indication("Type 2 Diabetes Mellitus") == "E11"
    assert match_indication("nešto potpuno nepoznato") is None


def test_split_institution_cell():
    cell = ("UNIVERZITETSKI KLINIČKI CENTAR KRAGUJEVAC,\nZDRAVSTVENI CENTAR VRANjE, Sektor za internističke grane -\n"
            "Služba za internu medicinu - Odsek za kardiologiju sa koronarnom\njedinicom\nUniverzitetski klinički centar Srbije, "
            "Klinika za endokrinologiju,\ndijabetes i bolesti metabolizma")
    entries = split_institutions(cell)
    assert len(entries) == 3
    assert parse_entry(entries[2]) == ("Univerzitetski klinički centar Srbije", "Klinika za endokrinologiju, dijabetes i bolesti metabolizma")
    # an address is not a clinic
    assert parse_entry("VOJNOMEDICINSKA AKADEMIJA, Crnotravska 17, Beograd, Republika Srbija")[1] is None


# ------------------------------------------------------------------ ALIMS (real snapshot files)
@pytest.mark.skipif(not ALIMS_FILES, reason="ALIMS snapshots not present")
def test_alims_parse_and_import():
    rows = []
    for f in ALIMS_FILES:
        session_date, r = parse_pdf(f)
        assert session_date is not None
        rows += r
    new = [r for r in rows if "skip" not in r]
    assert len(new) == 41 and sum("skip" in r for r in rows) == 2  # amendments (515 039) skipped
    zenith = next(r for r in new if r["public_id"] == "004432605/2025")
    assert zenith["protocol"] == "ALN-AGT01-008" and zenith["sponsor"] == "Alnylam Pharmaceuticals Inc."
    assert zenith["cro"] == "PPD SERBIA DOO BEOGRAD (NOVI BEOGRAD)"

    with SessionLocal() as db:
        run = alims.import_files(db, ALIMS_FILES)
        assert run.created == 41
        st = db.scalar(select(Study).where(Study.public_id == "004432605/2025"))
        assert st.organization_id is None and st.data_source == "PUBLIC_ALIMS" and st.phase == "III"
        assert st.submitted_on.isoformat() == "2026-02-04"
        statuses = set(db.scalars(select(StudySite.status).where(StudySite.study_id == st.id)))
        assert statuses == {"START_UP"}
        assert db.scalar(select(func.count()).select_from(StudySite).where(StudySite.study_id == st.id)) >= 10
        # investigator names from the amendment section are never imported
        names = " ".join(db.scalars(select(Employer.name))) + " ".join(db.scalars(select(Site.name))) + " ".join(db.scalars(select(InstitutionAlias.alias)))
        for investigator in ("Svorcan", "Latinović", "Panić", "Jovanović Igor", "Petrović Stanko"):
            assert investigator not in names
        # re-import: no duplicates
        again = alims.import_files(db, ALIMS_FILES)
        assert again.created == 0
        assert db.scalar(select(func.count()).select_from(Study).where(Study.data_source == "PUBLIC_ALIMS")) == 41
        db.rollback()


@pytest.mark.skipif(not CTGOV_FILES, reason="ClinicalTrials.gov snapshot not present")
def test_ctgov_import():
    with SessionLocal() as db:
        run = ctgov.import_files(db, CTGOV_FILES)
        assert run.created > 1000
        st = db.scalar(select(Study).where(Study.data_source == "PUBLIC_CTGOV").limit(1))
        assert st.public_id.startswith("NCT") and st.organization_id is None
        assert st.source_ref.startswith("https://clinicaltrials.gov/study/")
        public_ss = db.scalars(select(StudySite).where(StudySite.data_source == "PUBLIC_CTGOV").limit(200)).all()
        assert all(x.randomized is None and x.target_enrollment is None for x in public_ss)  # public rows have no metrics
        ukc = db.scalar(select(Employer).where(Employer.name == "Univerzitetski klinički centar Srbije", Employer.organization_id.is_(None)))
        assert ukc is not None
        again = ctgov.import_files(db, CTGOV_FILES)
        assert again.created == 0
        db.rollback()


def test_snapshot_folders_documented():
    readme = Path(__file__).resolve().parents[1] / "data" / "public" / "README.md"
    assert readme.exists()
