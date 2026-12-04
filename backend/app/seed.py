"""Seed: python -m app.seed [--reset] [--random-seed N]

--reset   drops EVERYTHING (old TalentBook demo data included), runs migrations, then loads:
          1. MKB-10 + therapeutic areas  2. (iteration 2: public data ALIMS / ClinicalTrials.gov)
          3. organizations and users     4. demo data per CRO
Without --reset the seed runs only on an empty database (used by the Docker container on start).

Iteration 1 demo data is a small placeholder: shared institutions/sites + ~15 fictional people per CRO.
Iteration 2 replaces it with the full FR-12 set built on real sites from public data.
Every fictional row has data_source = 'DEMO'. Passwords come from SEED_PASSWORD (env); when it is
missing a random password is generated and printed once.
"""

import argparse
import random
import secrets
import sys
from datetime import date, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text

from .auth import hash_password
from .catalogs import ensure_default_areas, reassign_areas
from .db import SessionLocal, engine, settings
from .importers import mkb10
from .models import (
    AppUser,
    Employer,
    Employment,
    Indication,
    Organization,
    Person,
    PersonIndication,
    PersonSkill,
    Qualification,
    Site,
    SiteIndication,
    SiteStaff,
    Skill,
)

BACKEND = Path(__file__).resolve().parents[1]
SAMPLE_MKB = BACKEND / "tests" / "fixtures" / "mkb10_sample.csv"
DEMO = "DEMO"

ORGS = [("Demo CRO Alfa", "alfa"), ("Demo CRO Beta", "beta"), ("Demo CRO Gama", "gama")]

# Shared institutions and sites (placeholder until the ALIMS import in iteration 2)
INSTITUTIONS = [
    ("Univerzitetski klinički centar Srbije", "Beograd", True, ["UKC Srbije", "Klinički centar Srbije"], [
        ("Klinika za pulmologiju", ["J44", "J45", "J84.1", "C34"], ["spirometar", "EKG", "centrifuga sa hlađenjem", "-80°C zamrzivač"]),
        ("Klinika za kardiologiju", ["I50", "I48", "I21", "I10"], ["EKG", "ehokardiografija", "centrifuga sa hlađenjem"]),
        ("Klinika za endokrinologiju, dijabetes i bolesti metabolizma", ["E11", "E10", "E66"], ["centrifuga sa hlađenjem", "-20°C zamrzivač"]),
        ("Klinika za neurologiju", ["G35", "G40", "G20", "G30"], ["MR", "EEG", "-80°C zamrzivač"]),
    ]),
    ("Institut za onkologiju i radiologiju Srbije", "Beograd", True, ["IORS"], [
        ("Klinika za medikalnu onkologiju", ["C50", "C18", "C34", "C61"], ["infuzioni kabinet", "apoteka za ispitivani lek", "-80°C zamrzivač", "CT"]),
    ]),
    ("Univerzitetski klinički centar Vojvodine", "Novi Sad", True, ["UKC Vojvodine", "Klinički centar Vojvodine"], [
        ("Klinika za nefrologiju i kliničku imunologiju", ["N18", "M32"], ["centrifuga sa hlađenjem", "-20°C zamrzivač"]),
        ("Klinika za neurologiju", ["G35", "G40"], ["MR", "EEG"]),
    ]),
    ("Institut za plućne bolesti Vojvodine", "Sremska Kamenica", True, ["IPBV"], [
        ("Klinika za pulmološku onkologiju", ["C34", "J44"], ["spirometar", "CT", "-80°C zamrzivač", "infuzioni kabinet"]),
    ]),
    ("Univerzitetski klinički centar Niš", "Niš", True, ["UKC Niš", "Klinički centar Niš"], [
        ("Klinika za kardiologiju", ["I50", "I21", "I48"], ["EKG", "ehokardiografija"]),
        ("Klinika za gastroenterologiju i hepatologiju", ["K50", "K51", "K74"], ["endoskopija", "centrifuga sa hlađenjem"]),
    ]),
    ("Univerzitetski klinički centar Kragujevac", "Kragujevac", True, ["UKC Kragujevac"], [
        ("Klinika za psihijatriju", ["F20", "F32", "F33"], []),
        ("Klinika za reumatologiju", ["M05", "M45", "M81"], ["infuzioni kabinet", "centrifuga sa hlađenjem"]),
    ]),
]

PROCEDURES = ["PK uzorkovanje", "Infuzije", "Spirometrija", "EKG snimanje", "Rad sa biološkim uzorcima (IATA)", "Slepi dizajn"]
SYSTEMS = ["Medidata Rave", "Oracle InForm", "Veeva Vault CDMS", "IRT / IWRS", "ePRO"]
SPECIALTY = {
    "pulmolog": "Pneumoftiziologija", "kardiolog": "Interna medicina – kardiologija", "endokrinolog": "Interna medicina – endokrinologija",
    "neurolog": "Neurologija", "onkolog": "Interna medicina – onkologija", "nefrolog": "Interna medicina – nefrologija",
    "gastro": "Interna medicina – gastroenterologija", "psihijatar": "Psihijatrija", "reumatolog": "Interna medicina – reumatologija",
}
SITE_SPECIALTY = {
    "pulmolog": "pulmolog", "pulmološku": "pulmolog", "kardiolog": "kardiolog", "endokrinolog": "endokrinolog",
    "neurolog": "neurolog", "onkolog": "onkolog", "nefrolog": "nefrolog", "gastroenterolog": "gastro",
    "psihijatr": "psihijatar", "reumatolog": "reumatolog",
}
FIRST_M = ["Marko", "Nikola", "Stefan", "Luka", "Nemanja", "Aleksandar", "Filip", "Uroš", "Vuk", "Dušan", "Petar", "Miloš", "Đorđe", "Ognjen", "Vladimir", "Dragan", "Zoran", "Milan"]
FIRST_F = ["Jelena", "Ana", "Milica", "Ivana", "Teodora", "Jovana", "Marija", "Katarina", "Sara", "Tamara", "Mina", "Nina", "Anja", "Maja", "Snežana", "Gordana", "Vesna", "Dragana"]
LAST = ["Petrović", "Jovanović", "Nikolić", "Marković", "Đorđević", "Stojanović", "Ilić", "Stanković", "Pavlović", "Milošević",
        "Kostić", "Popović", "Simić", "Lukić", "Todorović", "Savić", "Ristić", "Mitrović", "Vasić", "Lazić", "Obradović", "Radović"]


# ------------------------------------------------------------------ steps
def reset_database() -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


def is_legacy_schema() -> bool:
    """Database created by the old TalentBook (create_all, no Alembic). Its demo data is discarded by design."""
    with engine.connect() as conn:
        tables = set(conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars())
    return "person" in tables and "alembic_version" not in tables


def migrate() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")


def load_mkb10(db) -> str:
    files = mkb10.default_files()
    used_sample = not files
    run = mkb10.import_files(db, files or [SAMPLE_MKB])
    ensure_default_areas(db)
    reassign_areas(db)
    note = f"MKB-10: {run.created} codes from {run.source_file}"
    if used_sample:
        note += "  (WARNING: real MKB-10 file not found in backend/data/public/mkb10/, loaded the small test sample)"
    return note


def create_orgs_and_users(db, password: str) -> list[tuple[Organization, str]]:
    db.add(AppUser(email="admin@talentbook.local", full_name="Administrator aplikacije", role="APP_ADMIN",
                   password_hash=hash_password(password)))
    out = []
    for name, slug in ORGS:
        org = Organization(name=name, kind="CRO", country="Srbija")
        db.add(org)
        db.flush()
        for i in (1, 2):
            db.add(AppUser(email=f"{slug}.admin{i}@talentbook.local", full_name=f"{name.split()[-1]} administrator {i}",
                           role="CRO_ADMIN", organization_id=org.id, password_hash=hash_password(password)))
        out.append((org, slug))
    db.flush()
    return out


def create_shared_sites(db) -> list[Site]:
    sites = []
    for inst_name, city, is_public, aliases, clinics in INSTITUTIONS:
        emp = Employer(name=inst_name, kind="HEALTHCARE_INSTITUTION", city=city, country="Srbija", is_public=is_public,
                       data_source=DEMO, organization_id=None)
        db.add(emp)
        db.flush()
        from .models import InstitutionAlias

        for a in aliases:
            db.add(InstitutionAlias(employer_id=emp.id, alias=a, data_source=DEMO))
        for clinic, codes, equipment in clinics:
            site = Site(employer=emp, name=clinic, city=city, country="Srbija", equipment=equipment,
                        ec_turnaround_days=None, contract_turnaround_days=None, data_source=DEMO, organization_id=None)
            site.demo_codes = codes  # transient helper
            db.add(site)
            sites.append(site)
    db.flush()
    return sites


class DemoBuilder:
    def __init__(self, db, rnd: random.Random, skills: dict[str, Skill], inds: dict[str, Indication]):
        self.db, self.rnd, self.skills, self.inds = db, rnd, skills, inds
        self.today = date.today()
        self.used_names: set[str] = set()

    def _name(self) -> tuple[str, str, bool]:
        while True:
            female = self.rnd.random() < 0.55
            first = self.rnd.choice(FIRST_F if female else FIRST_M)
            last = self.rnd.choice(LAST)
            if f"{first} {last}" not in self.used_names:
                self.used_names.add(f"{first} {last}")
                return first, last, female

    def _specialty_key(self, site: Site) -> str:
        low = site.name.lower()
        return next((v for k, v in SITE_SPECIALTY.items() if k in low), "kardiolog")

    def person(self, org: Organization, site: Site, role: str, **kw) -> Person:
        first, last, _ = self._name()
        doctor = role in ("PI", "SUB_I")
        spec_key = self._specialty_key(site)
        title = {"PI": self.rnd.choice(["prof. dr", "prim. dr", "dr"]), "SUB_I": "dr"}.get(role)
        avail_days = kw.get("availability_age", self.rnd.randint(5, 80))
        p = Person(
            organization_id=org.id, data_source=DEMO, first_name=first, last_name=last, title=title,
            specialty=SPECIALTY[spec_key] if doctor else None,
            headline={"PI": "Glavni istraživač", "SUB_I": "Istraživač", "CRC": "Koordinator studija",
                      "STUDY_NURSE": "Studijska sestra", "PHARMACIST": "Farmaceut"}[role] + f", {site.employer.name}",
            email=f"{first}.{last}.{org.id}".lower().translate(str.maketrans("čćšžđ", "ccszd")) + "@demo.example",
            location=site.city, languages=["sr", "en"] if self.rnd.random() < 0.8 else ["sr"],
            availability_status=kw.get("availability", self.rnd.choice(["AVAILABLE", "AVAILABLE", "LIMITED"])),
            max_new_studies=self.rnd.randint(1, 4), availability_updated_at=self.today - timedelta(days=avail_days),
            consent_basis="LEGITIMATE_INTEREST",
        )
        if p.availability_status == "NOT_AVAILABLE":
            p.max_new_studies = 0
        self.db.add(p)
        self.db.flush()

        # employment at the institution (old TalentBook model) and site affiliation (new model)
        start = self.today - timedelta(days=self.rnd.randint(400, 5000))
        self.db.add(Employment(person_id=p.id, employer_id=site.employer_id, start_date=start,
                               title={"PI": "Lekar specijalista", "SUB_I": "Lekar specijalista", "CRC": "Koordinator studija",
                                      "STUDY_NURSE": "Medicinska sestra", "PHARMACIST": "Farmaceut"}[role]))
        aff_start = max(start, self.today - timedelta(days=self.rnd.randint(200, 3000)))
        self.db.add(SiteStaff(site_id=site.id, person_id=p.id, role=role, start_date=aff_start,
                              end_date=kw.get("left_on"), research_fte=round(self.rnd.choice([0.2, 0.3, 0.5, 0.8, 1.0]), 1),
                              is_backup=kw.get("backup", False), organization_id=org.id, data_source=DEMO))

        # qualifications: GCP (valid / expiring / expired) + license for doctors
        gcp = kw.get("gcp", "valid")
        if gcp != "none":
            expires = {"valid": self.today + timedelta(days=self.rnd.randint(120, 900)),
                       "expiring": self.today + timedelta(days=self.rnd.randint(10, 50)),
                       "expired": self.today - timedelta(days=self.rnd.randint(20, 400))}[gcp]
            self.db.add(Qualification(person_id=p.id, type="GCP", name="ICH GCP E6(R3)", issued_on=expires - timedelta(days=3 * 365),
                                      expires_on=expires, issuer="TransCelerate (priznat sertifikat)", organization_id=org.id, data_source=DEMO))
        if doctor:
            self.db.add(Qualification(person_id=p.id, type="LICENSE", name="Licenca Lekarske komore Srbije",
                                      issued_on=self.today - timedelta(days=self.rnd.randint(800, 4000)),
                                      expires_on=self.today + timedelta(days=self.rnd.randint(300, 2000)),
                                      issuer="Lekarska komora Srbije", organization_id=org.id, data_source=DEMO))
        if role == "STUDY_NURSE" and self.rnd.random() < 0.7:
            self.db.add(Qualification(person_id=p.id, type="IATA", name="IATA kategorija B – transport uzoraka",
                                      issued_on=self.today - timedelta(days=300), expires_on=self.today + timedelta(days=430),
                                      issuer="IATA", organization_id=org.id, data_source=DEMO))

        # experience by indication (doctors) and skills
        if doctor:
            for code in self.rnd.sample(site.demo_codes, k=min(len(site.demo_codes), self.rnd.randint(1, 3))):
                if code in self.inds:
                    self.db.add(PersonIndication(person_id=p.id, indication_id=self.inds[code].id, years=self.rnd.randint(2, 20),
                                                 organization_id=org.id, data_source=DEMO))
        pool = {"PI": PROCEDURES[:2] + SYSTEMS[:2], "SUB_I": PROCEDURES[:3] + SYSTEMS[:2], "CRC": SYSTEMS,
                "STUDY_NURSE": PROCEDURES, "PHARMACIST": ["IRT / IWRS", "Slepi dizajn"]}[role]
        for name in self.rnd.sample(pool, k=min(len(pool), self.rnd.randint(2, 4))):
            self.db.add(PersonSkill(person_id=p.id, skill_id=self.skills[name].id, level=self.rnd.randint(2, 5),
                                    years=self.rnd.randint(1, 10)))
        return p

    def site_numbers(self, org: Organization, site: Site) -> None:
        for code in site.demo_codes:
            if code in self.inds:
                self.db.add(SiteIndication(site_id=site.id, indication_id=self.inds[code].id, organization_id=org.id,
                                           patients_per_year=self.rnd.choice([20, 40, 60, 80, 120, 200, 350]),
                                           source=self.rnd.choice(["SELF_REPORTED", "SELF_REPORTED", "VERIFIED"]), data_source=DEMO))

    def team(self, org: Organization, site: Site, *, crc=True, pi_kw=None, extra_crc_left=False) -> None:
        self.site_numbers(org, site)
        self.person(org, site, "PI", **(pi_kw or {}))
        self.person(org, site, "SUB_I")
        if crc:
            self.person(org, site, "CRC")
        if extra_crc_left:  # former coordinator: history stays, affiliation closed
            self.person(org, site, "CRC", left_on=self.today - timedelta(days=self.rnd.randint(30, 300)))
        if self.rnd.random() < 0.7:
            self.person(org, site, "STUDY_NURSE")
        if self.rnd.random() < 0.4:
            self.person(org, site, "PHARMACIST")


def create_demo(db, orgs: list[tuple[Organization, str]], shared: list[Site], rnd: random.Random) -> list[str]:
    skills = {}
    for name in PROCEDURES + SYSTEMS:
        sk = Skill(name=name, category="procedure" if name in PROCEDURES else "system")
        db.add(sk)
        skills[name] = sk
    db.flush()
    inds = {i.code: i for i in db.scalars(select(Indication))}
    b = DemoBuilder(db, rnd, skills, inds)
    by_name = {(x.employer.name, x.name): x for x in shared}
    pulmo_ukc = by_name[("Univerzitetski klinički centar Srbije", "Klinika za pulmologiju")]
    notes = []

    for org, slug in orgs:
        others = [x for x in shared if x is not pulmo_ukc]
        chosen = [pulmo_ukc] + rnd.sample(others, k=4)  # same real site at every CRO, different staff
        for i, site in enumerate(chosen):
            if slug == "alfa" and i == 0:
                b.team(org, site, pi_kw={"availability": "NOT_AVAILABLE"}, extra_crc_left=True)  # PI not taking studies
            elif slug == "alfa" and i == 1:
                b.team(org, site, crc=False, pi_kw={"gcp": "expired"})  # no CRC, expired GCP
            elif slug == "beta" and i == 1:
                b.team(org, site, pi_kw={"gcp": "expiring", "availability_age": 140})  # GCP expiring, availability stale
            else:
                b.team(org, site)
        # one site entered by the CRO itself (owned, not shared)
        own_emp = Employer(name=f"Opšta bolnica {['Subotica', 'Čačak', 'Valjevo'][orgs.index((org, slug))]}",
                           kind="HEALTHCARE_INSTITUTION", city=["Subotica", "Čačak", "Valjevo"][orgs.index((org, slug))],
                           country="Srbija", is_public=True, organization_id=org.id, data_source=DEMO)
        own = Site(employer=own_emp, name="Interno odeljenje", city=own_emp.city, country="Srbija", equipment=["EKG"],
                   organization_id=org.id, data_source=DEMO)
        own.demo_codes = ["I10", "E11"]
        db.add(own)
        db.flush()
        b.site_numbers(org, own)  # site without history and without staff
        notes.append(f"{org.name}: {len(chosen)} shared sites with teams + own site '{own_emp.name} / {own.name}' (no staff)")
    db.flush()
    return notes


def seed(reset: bool, random_seed: int) -> int:
    if not reset and is_legacy_schema():
        print("Old TalentBook schema found (before Alembic): its demo data is deleted and the database is rebuilt.")
        reset = True
    if reset:
        reset_database()
    migrate()
    with SessionLocal() as db:
        if not reset and db.scalar(select(func.count()).select_from(AppUser)):
            print("Database already seeded – use --reset to wipe and reseed.")
            return 0
        password = settings.seed_password or secrets.token_urlsafe(9)
        rnd = random.Random(random_seed)
        lines = [load_mkb10(db)]
        orgs = create_orgs_and_users(db, password)
        shared = create_shared_sites(db)
        lines += create_demo(db, orgs, shared, rnd)
        db.commit()
        counts = {m.__tablename__: db.scalar(select(func.count()).select_from(m)) for m in (Person, Site, SiteStaff, Qualification)}
    print("\n".join(lines))
    print("Counts:", counts)
    print("\nAccounts (password from SEED_PASSWORD):" if settings.seed_password else
          f"\nAccounts (SEED_PASSWORD not set, generated password: {password} )")
    print("  admin@talentbook.local            APP_ADMIN")
    for _, slug in ORGS:
        print(f"  {slug}.admin1@talentbook.local / {slug}.admin2@talentbook.local   CRO_ADMIN ({slug})")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="drop all data and reseed")
    ap.add_argument("--random-seed", type=int, default=42)
    args = ap.parse_args(argv)
    return seed(args.reset, args.random_seed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
