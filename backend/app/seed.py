"""Seed: python -m app.seed [--reset] [--random-seed N]

--reset   drops EVERYTHING (old TalentBook demo data included), runs migrations, then loads, in this order:
          1. MKB-10 + therapeutic areas (FR-01)
          2. public data: ALIMS agendas + ClinicalTrials.gov (FR-14), from backend/data/public/
          3. organizations and users (FR-13)
          4. demo data per CRO on real sites from step 2 (FR-12)
Without --reset the seed runs only on an empty database (used by the Docker container on start).

Every fictional row has data_source = 'DEMO' (people, teams, studies, metrics, ratings, findings).
Fictional sponsors and drug codes are used so that no real company or study gets invented results.
Passwords come from SEED_PASSWORD (env); when it is missing a random password is generated and printed once.
The same --random-seed gives the same data (on the same day: dates are relative to today).
"""

import argparse
import random
import secrets
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select, text

from .auth import hash_password
from .catalogs import ensure_default_areas, reassign_areas
from .db import SessionLocal, engine, settings
from .enums import RATING_DIMENSION
from .importers import alims, ctgov, mkb10
from .importers.normalize import NO_CLINIC
from .models import (
    Shortlist,
    ShortlistItem,
    AppUser,
    ComplianceFlag,
    Employer,
    Employment,
    Indication,
    Organization,
    Person,
    PersonIndication,
    PersonSkill,
    Qualification,
    Rating,
    Site,
    SiteIndication,
    SiteStaff,
    Skill,
    Study,
    StudyRole,
    StudySite,
)

BACKEND = Path(__file__).resolve().parents[1]
SAMPLE_MKB = BACKEND / "tests" / "fixtures" / "mkb10_sample.csv"
DEMO = "DEMO"

ORGS = [("Demo CRO Alfa", "alfa"), ("Demo CRO Beta", "beta"), ("Demo CRO Gama", "gama")]
OWN_SITE_TOWN = {"alfa": "Subotica", "beta": "Čačak", "gama": "Valjevo"}
PROCEDURES = ["PK uzorkovanje", "Infuzije", "Spirometrija", "EKG snimanje", "Rad sa biološkim uzorcima (IATA)", "Slepi dizajn"]
SYSTEMS = ["Medidata Rave", "Oracle InForm", "Veeva Vault CDMS", "IRT / IWRS", "ePRO"]
SPONSORS = ["Nordvale Therapeutics", "Kestrel Bio", "Halden Pharma", "Orsino Biologics", "Vireo Medicines", "Lumen Biotech", "Arcadia Life Sciences"]
FIRST_M = ["Marko", "Nikola", "Stefan", "Luka", "Nemanja", "Aleksandar", "Filip", "Uroš", "Vuk", "Dušan", "Petar", "Miloš", "Đorđe",
           "Ognjen", "Vladimir", "Dragan", "Zoran", "Milan", "Bojan", "Ivan", "Srđan", "Goran", "Dejan", "Branko"]
FIRST_F = ["Jelena", "Ana", "Milica", "Ivana", "Teodora", "Jovana", "Marija", "Katarina", "Sara", "Tamara", "Mina", "Nina", "Anja",
           "Maja", "Snežana", "Gordana", "Vesna", "Dragana", "Biljana", "Danijela", "Sanja", "Tijana", "Marina", "Branka"]
LAST = ["Petrović", "Jovanović", "Nikolić", "Marković", "Đorđević", "Stojanović", "Ilić", "Stanković", "Pavlović", "Milošević",
        "Kostić", "Popović", "Simić", "Lukić", "Todorović", "Savić", "Ristić", "Mitrović", "Vasić", "Lazić", "Obradović", "Radović",
        "Živković", "Tomić", "Janković", "Kovačević", "Zdravković", "Bogdanović", "Filipović", "Antić"]
# clinic keyword -> (specialty of the doctors, default MKB codes when the site has no public studies)
CLINIC_PROFILE = {
    "pulmolog": ("Pneumoftiziologija", ["J44", "J45", "J84.1", "C34"]),
    "kardiohirurg": ("Kardiohirurgija", ["I25", "I35.0"]),
    "kardiolog": ("Interna medicina – kardiologija", ["I50", "I48", "I21", "I10"]),
    "endokrin": ("Interna medicina – endokrinologija", ["E11", "E10", "E66"]),
    "neurolog": ("Neurologija", ["G35", "G40", "G20", "G70.0"]),
    "onkolog": ("Interna medicina – onkologija", ["C34", "C50", "C18", "C61"]),
    "hematolog": ("Interna medicina – hematologija", ["C90.0", "C91.1", "D46"]),
    "gastro": ("Interna medicina – gastroenterologija", ["K50", "K51", "K21"]),
    "nefrolog": ("Interna medicina – nefrologija", ["N18", "M32"]),
    "reumatolog": ("Interna medicina – reumatologija", ["M05", "M45", "M32", "M34"]),
    "psihijatr": ("Psihijatrija", ["F20", "F32", "F31"]),
    "dermat": ("Dermatovenerologija", ["L40", "L20"]),
    "infektiv": ("Infektologija", ["J18", "B18.2"]),
    "pedijatr": ("Pedijatrija", ["J45", "G40"]),
    "": ("Interna medicina", ["I10", "E11", "J44"]),
}
DIMENSIONS = list(RATING_DIMENSION)


# ------------------------------------------------------------------ infrastructure
def is_legacy_schema() -> bool:
    """Database created by the old TalentBook (create_all, no Alembic). Its demo data is discarded by design."""
    with engine.connect() as conn:
        tables = set(conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars())
    return "person" in tables and "alembic_version" not in tables


def reset_database() -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


def migrate() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")


def load_mkb10(db) -> str:
    files = mkb10.default_files()
    run = mkb10.import_files(db, files or [SAMPLE_MKB])
    ensure_default_areas(db)
    reassign_areas(db)
    note = f"MKB-10: {run.created} codes from {run.source_file}"
    if not files:
        note += "  (WARNING: real MKB-10 file not found in backend/data/public/mkb10/, loaded the small test sample)"
    return note


def load_public(db) -> list[str]:
    out = []
    for name, mod in (("ALIMS", alims), ("ClinicalTrials.gov", ctgov)):
        files = mod.default_files()
        if not files:
            out.append(f"{name}: no snapshot files, skipped")
            continue
        run = mod.import_files(db, files)
        out.append(f"{name}: {run.created} studies from {run.source_file}")
    return out


def create_orgs_and_users(db, password: str) -> list[tuple[Organization, str, list[AppUser]]]:
    db.add(AppUser(email="admin@talentbook.local", full_name="Administrator aplikacije", role="APP_ADMIN", password_hash=hash_password(password)))
    out = []
    for name, slug in ORGS:
        org = Organization(name=name, kind="CRO", country="Srbija")
        db.add(org)
        db.flush()
        users = []
        for i in (1, 2):
            u = AppUser(email=f"{slug}.admin{i}@talentbook.local", full_name=f"{name.split()[-1]} administrator {i}",
                        role="CRO_ADMIN", organization_id=org.id, password_hash=hash_password(password))
            db.add(u)
            users.append(u)
        db.flush()
        out.append((org, slug, users))
    return out


# ------------------------------------------------------------------ demo builder
class Demo:
    def __init__(self, db, rnd: random.Random):
        self.db, self.rnd, self.today = db, rnd, date.today()
        self.inds = {i.code: i for i in db.scalars(select(Indication).order_by(Indication.id))}
        self.skills = {}
        for name in PROCEDURES + SYSTEMS:
            sk = db.scalar(select(Skill).where(func.lower(Skill.name) == name.lower())) or Skill(
                name=name, category="procedure" if name in PROCEDURES else "system")
            db.add(sk)
            self.skills[name] = sk
        db.flush()
        self.used_names: set[str] = set()
        self.site_codes: dict[int, list[str]] = {}
        self.quality: dict[tuple[int, int], float] = {}  # (org, site) -> latent performance of the team

    # -------------------------------------------------- sites
    def candidate_sites(self) -> list[Site]:
        """Real sites from public data, most active first; named clinics preferred."""
        counts = dict(self.db.execute(
            select(StudySite.site_id, func.count()).where(StudySite.organization_id.is_(None)).group_by(StudySite.site_id)
        ).all())
        sites = self.db.scalars(select(Site).where(Site.organization_id.is_(None)).order_by(Site.id)).all()
        named = [x for x in sites if x.name != NO_CLINIC and counts.get(x.id, 0) >= 2]
        pool = named if len(named) >= 20 else sites
        return sorted(pool, key=lambda x: (-counts.get(x.id, 0), x.id))[:45]

    def profile(self, site: Site) -> tuple[str, list[str]]:
        low = site.name.lower()
        key = next((k for k in CLINIC_PROFILE if k and k in low), "")
        return CLINIC_PROFILE[key]

    def codes_for(self, site: Site) -> list[str]:
        if site.id not in self.site_codes:
            public = self.db.execute(
                select(Indication.code, func.count()).join(Study, Study.indication_id == Indication.id)
                .join(StudySite, StudySite.study_id == Study.id)
                .where(StudySite.site_id == site.id, StudySite.organization_id.is_(None))
                .group_by(Indication.code).order_by(func.count().desc(), Indication.code).limit(4)
            ).all()
            codes = [c for c, _ in public] or self.profile(site)[1]
            self.site_codes[site.id] = [c for c in codes if c in self.inds] or ["I10"]
        return self.site_codes[site.id]

    def expertise_for(self, site: Site) -> list[str]:
        """Indications the clinic's doctors work with: its public-study indications plus the usual ones for its specialty."""
        return list(dict.fromkeys(c for c in [*self.codes_for(site), *self.profile(site)[1]] if c in self.inds))

    # -------------------------------------------------- people
    def _name(self) -> tuple[str, str]:
        while True:
            first = self.rnd.choice(FIRST_F if self.rnd.random() < 0.55 else FIRST_M)
            last = self.rnd.choice(LAST)
            if f"{first} {last}" not in self.used_names:
                self.used_names.add(f"{first} {last}")
                return first, last

    def person(self, org, user, site: Site, role: str, *, availability=None, gcp="valid", left_on=None, backup=False,
               availability_age=None) -> Person:
        rnd, today = self.rnd, self.today
        first, last = self._name()
        doctor = role in ("PI", "SUB_I")
        p = Person(
            organization_id=org.id, data_source=DEMO, created_by=user.id, first_name=first, last_name=last,
            title={"PI": rnd.choice(["prof. dr", "prim. dr", "doc. dr", "dr"]), "SUB_I": "dr"}.get(role),
            specialty=self.profile(site)[0] if doctor else None,
            headline={"PI": "Glavni istraživač", "SUB_I": "Istraživač", "CRC": "Koordinator studija", "STUDY_NURSE": "Studijska sestra",
                      "PHARMACIST": "Farmaceut"}[role] + f", {site.employer.name}",
            email=f"{first}.{last}.{org.id}".lower().translate(str.maketrans("čćšžđ", "ccszd")) + "@demo.example",
            location=site.city, languages=["sr", "en"] if rnd.random() < 0.8 else ["sr"],
            availability_status=availability or rnd.choice(["AVAILABLE", "AVAILABLE", "LIMITED"]),
            max_new_studies=rnd.randint(1, 4),
            availability_updated_at=today - timedelta(days=availability_age if availability_age is not None else rnd.randint(3, 80)),
            consent_basis="LEGITIMATE_INTEREST",
        )
        if p.availability_status == "NOT_AVAILABLE":
            p.max_new_studies = 0
        self.db.add(p)
        self.db.flush()
        start = today - timedelta(days=rnd.randint(500, 6000))
        self.db.add(Employment(person_id=p.id, employer_id=site.employer_id, start_date=start, end_date=left_on,
                               title={"PI": "Lekar specijalista", "SUB_I": "Lekar specijalista", "CRC": "Koordinator studija",
                                      "STUDY_NURSE": "Medicinska sestra", "PHARMACIST": "Farmaceut"}[role]))
        aff_start = max(start, today - timedelta(days=rnd.randint(400, 4000)))
        if left_on and left_on < aff_start:
            aff_start = left_on - timedelta(days=200)
        self.db.add(SiteStaff(site_id=site.id, person_id=p.id, role=role, start_date=aff_start, end_date=left_on,
                              research_fte=rnd.choice([0.2, 0.3, 0.5, 0.8, 1.0]), is_backup=backup,
                              organization_id=org.id, data_source=DEMO, created_by=user.id))
        if gcp != "none":
            expires = {"valid": today + timedelta(days=rnd.randint(120, 900)), "expiring": today + timedelta(days=rnd.randint(10, 50)),
                       "expired": today - timedelta(days=rnd.randint(20, 400))}[gcp]
            self.db.add(Qualification(person_id=p.id, type="GCP", name="ICH GCP E6(R3)", issued_on=expires - timedelta(days=3 * 365),
                                      expires_on=expires, issuer="TransCelerate (priznat sertifikat)", organization_id=org.id,
                                      data_source=DEMO, created_by=user.id))
        if doctor:
            self.db.add(Qualification(person_id=p.id, type="LICENSE", name="Licenca Lekarske komore Srbije",
                                      issued_on=today - timedelta(days=rnd.randint(800, 4000)), expires_on=today + timedelta(days=rnd.randint(300, 2000)),
                                      issuer="Lekarska komora Srbije", organization_id=org.id, data_source=DEMO, created_by=user.id))
            codes = self.expertise_for(site)
            for code in rnd.sample(codes, k=min(len(codes), rnd.randint(2, 4))):
                self.db.add(PersonIndication(person_id=p.id, indication_id=self.inds[code].id, years=rnd.randint(2, 20),
                                             organization_id=org.id, data_source=DEMO, created_by=user.id))
        if role == "STUDY_NURSE" and rnd.random() < 0.7:
            self.db.add(Qualification(person_id=p.id, type="IATA", name="IATA kategorija B – transport uzoraka",
                                      issued_on=today - timedelta(days=300), expires_on=today + timedelta(days=430), issuer="IATA",
                                      organization_id=org.id, data_source=DEMO, created_by=user.id))
        pool = {"PI": PROCEDURES[:2] + SYSTEMS[:2], "SUB_I": PROCEDURES[:3] + SYSTEMS[:2], "CRC": SYSTEMS, "STUDY_NURSE": PROCEDURES,
                "PHARMACIST": ["IRT / IWRS", "Slepi dizajn"]}[role]
        for name in rnd.sample(pool, k=min(len(pool), rnd.randint(2, 4))):
            self.db.add(PersonSkill(person_id=p.id, skill_id=self.skills[name].id, level=rnd.randint(2, 5), years=rnd.randint(1, 10)))
        return p

    def team(self, org, user, site: Site, *, crc=True, pi_kw=None) -> dict[str, list[Person]]:
        rnd = self.rnd
        for code in self.expertise_for(site):
            self.db.add(SiteIndication(site_id=site.id, indication_id=self.inds[code].id, organization_id=org.id, data_source=DEMO,
                                       created_by=user.id, patients_per_year=rnd.choice([15, 30, 50, 80, 120, 200, 350]),
                                       source=rnd.choice(["SELF_REPORTED", "SELF_REPORTED", "VERIFIED"])))
        t: dict[str, list[Person]] = defaultdict(list)
        t["PI"].append(self.person(org, user, site, "PI", **(pi_kw or {})))
        if rnd.random() < 0.35:
            t["PI"].append(self.person(org, user, site, "PI", backup=True))
        for _ in range(rnd.choice([1, 1, 2])):
            t["SUB_I"].append(self.person(org, user, site, "SUB_I"))
        if crc:
            t["CRC"].append(self.person(org, user, site, "CRC"))
            if rnd.random() < 0.4:
                t["CRC"].append(self.person(org, user, site, "CRC", backup=True))
            if rnd.random() < 0.3:  # a coordinator who left: history stays (K7)
                self.person(org, user, site, "CRC", left_on=self.today - timedelta(days=rnd.randint(30, 400)))
        if rnd.random() < 0.7:
            t["STUDY_NURSE"].append(self.person(org, user, site, "STUDY_NURSE"))
        if rnd.random() < 0.45:
            t["PHARMACIST"].append(self.person(org, user, site, "PHARMACIST"))
        self.quality[(org.id, site.id)] = round(rnd.uniform(0.45, 1.35), 2)
        return t

    # -------------------------------------------------- studies
    def study(self, org, user, code: str, confidential: bool) -> Study:
        rnd = self.rnd
        phase = rnd.choice(["II", "III", "III", "IV", "I"])
        ind = self.inds[code]
        drug = f"{rnd.choice(['NVT', 'KSB', 'HLD', 'ORS', 'VRM', 'LBT', 'ARC'])}-{rnd.randint(100, 999)}"
        design = rnd.choice(["Randomizovana, dvostruko slepa, placebom kontrolisana", "Multicentrična, otvorena",
                             "Randomizovana, aktivno kontrolisana", "Multicentrična, dvostruko slepa"])
        st = Study(
            organization_id=org.id, data_source=DEMO, created_by=user.id, is_confidential=confidential,
            title=f"{design} studija faze {phase} leka {drug}: {ind.name_sr_latn} (demo)",
            protocol_code=f"{drug}-{rnd.randint(1, 3)}0{rnd.randint(1, 9)}", sponsor_name=rnd.choice(SPONSORS), cro_name=org.name,
            phase=phase, phase_label=phase, indication_id=ind.id, conditions=[ind.name_sr_latn],
        )
        self.db.add(st)
        self.db.flush()
        return st

    def study_site(self, org, users, st: Study, site: Site, team: dict, state: str, base: date) -> StudySite:
        """state: NOT_SELECTED | FEASIBILITY | START_UP | ENROLLING | CLOSED. Milestones are always chronological."""
        rnd, q = self.rnd, self.quality[(org.id, site.id)]
        d = base
        ss = StudySite(study_id=st.id, site_id=site.id, organization_id=org.id, data_source=DEMO, created_by=users[0].id, status="FEASIBILITY")
        ss.feasibility_sent_on = d
        if state == "FEASIBILITY" and rnd.random() < 0.5:  # questionnaire not answered yet
            self.db.add(ss)
            return ss
        ss.feasibility_returned_on = d = d + timedelta(days=max(1, int(rnd.gauss(12 / q, 4))))  # better sites answer faster (K8)
        if state in ("FEASIBILITY", "NOT_SELECTED"):
            ss.status = "NOT_SELECTED" if state == "NOT_SELECTED" else "QUALIFIED"
            self.db.add(ss)
            return ss
        ss.selected_on = d = d + timedelta(days=rnd.randint(14, 60))
        ss.target_enrollment = rnd.choice([4, 6, 8, 10, 12, 15, 20])
        ss.status = "START_UP"
        if state == "START_UP" or d >= self.today:
            self.db.add(ss)
            self._roles(org, users, ss, team, ss.selected_on, None)
            return ss
        activated = d + timedelta(days=max(30, int(rnd.gauss(150 / q, 40))))  # K4
        if activated >= self.today:
            self.db.add(ss)
            self._roles(org, users, ss, team, ss.selected_on, None)
            return ss
        ss.activated_on = d = activated
        ss.status = "ACTIVATED"
        first = d + timedelta(days=max(3, int(rnd.gauss(35 / q, 15))))
        if first < self.today:
            ss.first_patient_on = d = first
            months = max(1, (min(self.today, d + timedelta(days=540)) - d).days / 30)
            expected = ss.target_enrollment * min(1.0, months / 12)
            ss.randomized = max(0, round(expected * q * rnd.uniform(0.75, 1.15)))  # K3
            ss.screen_failed = round(ss.randomized * rnd.uniform(0.15, 0.6))
            ss.screened = ss.randomized + ss.screen_failed
            ss.discontinued = min(ss.randomized, round(ss.randomized * rnd.uniform(0, 0.25) / q))
            ss.major_deviations = max(0, round(rnd.gauss(2.5 / q, 1)))
            ss.avg_query_response_days = round(max(0.5, rnd.gauss(6 / q, 1.5)), 1)
            ss.status = "ENROLLING"
            last = d + timedelta(days=rnd.randint(200, 400))
            if state == "CLOSED" and last + timedelta(days=30) < self.today:
                ss.last_patient_on = last
                ss.closed_on = min(self.today, last + timedelta(days=rnd.randint(30, 120)))
                ss.status = "CLOSED"
        self.db.add(ss)
        self._roles(org, users, ss, team, ss.selected_on, ss.closed_on)
        if ss.randomized is not None:
            self._ratings(org, users, ss, team, q)
        return ss

    def _roles(self, org, users, ss, team, start, end) -> None:
        self.db.flush()
        for role in ("PI", "SUB_I", "CRC", "STUDY_NURSE"):
            for person in team.get(role, [])[:1]:
                self.db.add(StudyRole(study_site_id=ss.id, person_id=person.id, role=role, start_date=start, end_date=end,
                                      organization_id=org.id, data_source=DEMO, created_by=users[0].id))

    def _ratings(self, org, users, ss, team, q) -> None:
        rnd = self.rnd
        self.db.flush()
        pi = (team.get("PI") or [None])[0]
        for dim in rnd.sample(DIMENSIONS, k=rnd.randint(3, 6)):
            for target in (None, pi.id if pi else None):
                for _ in range(rnd.choice([1, 2, 3, 3, 4])):
                    score = max(1, min(5, round(rnd.gauss(2.2 + 1.8 * q, 0.7))))
                    self.db.add(Rating(study_site_id=ss.id, person_id=target, dimension=dim, score=score,
                                       comment=rnd.choice([None, None, "Brz odgovor na upite.", "Kašnjenje sa unosom u EDC.",
                                                           "Dobra organizacija vizita.", "Potrebna podrška pri skriningu."]),
                                       organization_id=org.id, data_source=DEMO, created_by=rnd.choice(users).id))


def create_demo(db, orgs, rnd: random.Random) -> list[str]:
    demo = Demo(db, rnd)
    candidates = demo.candidate_sites()
    if not candidates:
        return ["Demo: no public sites available, skipped"]
    common = candidates[:4]  # the same real sites at every CRO, with different staff and history
    notes = []
    for org, slug, users in orgs:
        admin1 = users[0]
        chosen = common + rnd.sample(candidates[4:], k=min(len(candidates) - 4, 10))
        teams: dict[int, dict] = {}
        for i, site in enumerate(chosen):
            kw = {}
            if i == 0 and slug == "alfa":
                kw = dict(pi_kw={"availability": "NOT_AVAILABLE"})  # PI not taking new studies
            elif i == 1 and slug == "alfa":
                kw = dict(crc=False, pi_kw={"gcp": "expired"})  # site without CRC, expired GCP
            elif i == 1 and slug == "beta":
                kw = dict(pi_kw={"gcp": "expiring", "availability_age": 140})  # GCP expiring, availability not confirmed
            elif i == 2 and slug == "gama":
                kw = dict(crc=False)
            teams[site.id] = demo.team(org, admin1, site, **kw)
        no_history = chosen[-1]  # a site with a team but without any study history at this CRO

        active_sites = [x for x in chosen if x is not no_history]
        n_ss = 0
        for n in range(20):
            anchor = rnd.choice(active_sites)
            code = rnd.choice(demo.codes_for(anchor))
            st = demo.study(org, admin1, code, confidential=(n in (3, 11)))
            area = demo.inds[code].therapeutic_area_id
            same_area = [x for x in active_sites if x is not anchor and area in {demo.inds[c].therapeutic_area_id for c in demo.codes_for(x)}]
            others = rnd.sample(same_area, k=min(len(same_area), 3)) if same_area else rnd.sample(active_sites, k=2)
            pool = list(dict.fromkeys([anchor, *others]))
            base = demo.today - timedelta(days=rnd.randint(120, 1800))
            plan = rnd.choice(["CLOSED", "CLOSED", "ENROLLING", "ENROLLING", "START_UP", "FEASIBILITY"])
            st.submitted_on = base + timedelta(days=30)
            st.start_date = base + timedelta(days=60)
            for site in pool[: rnd.randint(2, 4)]:
                state = "NOT_SELECTED" if plan in ("CLOSED", "ENROLLING") and rnd.random() < 0.15 else plan
                demo.study_site(org, users, st, site, teams[site.id], state, base)
                n_ss += 1

        town = OWN_SITE_TOWN[slug]  # a site entered by the CRO itself: owned, no staff, no history
        emp = Employer(name=f"Opšta bolnica {town} – interni unos", kind="HEALTHCARE_INSTITUTION", city=town, country="Srbija",
                       is_public=True, organization_id=org.id, data_source=DEMO, created_by=admin1.id)
        db.add(Site(employer=emp, name="Interno odeljenje", city=town, country="Srbija", equipment=["EKG"],
                    organization_id=org.id, data_source=DEMO, created_by=admin1.id))

        db.add(ComplianceFlag(site_id=chosen[3].id, type="AUDIT_FINDING", severity="MAJOR", found_on=demo.today - timedelta(days=45),
                              note="Nalaz audita: nepotpuna evidencija leka (demo).", organization_id=org.id, data_source=DEMO, created_by=admin1.id))
        db.add(ComplianceFlag(site_id=chosen[6].id, type="INSPECTION_483", severity="MINOR", found_on=demo.today - timedelta(days=500),
                              resolved_on=demo.today - timedelta(days=380), note="Rešeno, CAPA zatvoren (demo).",
                              organization_id=org.id, data_source=DEMO, created_by=admin1.id))
        sub_i = (teams[chosen[5].id].get("SUB_I") or [None])[0]
        if sub_i is not None:
            db.add(ComplianceFlag(person_id=sub_i.id, type="DEBARMENT", severity="CRITICAL", found_on=demo.today - timedelta(days=90),
                                  note="Na listi zabrana (demo): isključuje osobu iz pretrage.", organization_id=org.id,
                                  data_source=DEMO, created_by=admin1.id))
        db.flush()
        people = db.scalar(select(func.count()).select_from(Person).where(Person.organization_id == org.id))
        notes.append(f"{org.name}: {len(chosen)} real sites, {people} people, 20 studies, {n_ss} sites on studies; "
                     f"site without history: {no_history.employer.name} / {no_history.name}")
    return notes


SHORTLIST_CODES = ["C34", "C50", "C18", "C61", "I50", "E11", "G35", "J44"]


def create_shortlists(db, orgs) -> list[str]:
    """FR-12: one shortlist per CRO, made by running the real search (FR-08) as that CRO's first admin."""
    from .schemas import SiteSearchIn
    from .search import search_sites
    from .tenancy import Principal, set_principal

    notes = []
    inds = {i.code: i for i in db.scalars(select(Indication).where(Indication.code.in_(SHORTLIST_CODES)))}
    for org, slug, users in orgs:
        admin = users[0]
        set_principal(db, Principal(user_id=admin.id, role="CRO_ADMIN", organization_id=org.id))
        try:
            best = None
            for code in SHORTLIST_CODES:  # first indication with at least 2 matching sites at this CRO
                if code not in inds:
                    continue
                q = SiteSearchIn(indication_id=inds[code].id, phase="III", patients_needed=10, limit=200)
                res = search_sites(db, q)
                if res["total"] >= 2:
                    best = (code, q, res)
                    break
            if best is None:
                continue
            code, q, res = best
            sl = Shortlist(name=f"{code} faza III – predlog centara", note="Demo uži izbor napravljen pretragom „Nađi tim” (demo).",
                           indication_id=q.indication_id, search_profile=q.model_dump(mode="json"),
                           organization_id=org.id, data_source=DEMO, created_by=admin.id)
            db.add(sl)
            db.flush()
            for pos, item in enumerate(res["items"][:3], start=1):
                db.add(ShortlistItem(shortlist_id=sl.id, site_id=item["site"]["id"], position=pos, snapshot=item,
                                     note="Najviši skor" if pos == 1 else None, organization_id=org.id, data_source=DEMO,
                                     created_by=admin.id))
            db.flush()
            notes.append(f"{org.name}: shortlist \"{sl.name}\" with {min(3, res['total'])} sites")
        finally:
            db.info.pop("principal", None)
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
        lines = [load_mkb10(db), *load_public(db)]
        orgs = create_orgs_and_users(db, password)
        lines += create_demo(db, orgs, rnd)
        db.flush()
        lines += create_shortlists(db, orgs)
        db.commit()
        counts = {m.__tablename__: db.scalar(select(func.count()).select_from(m))
                  for m in (Person, Site, Study, StudySite, StudyRole, Rating, ComplianceFlag, Shortlist, ShortlistItem)}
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
