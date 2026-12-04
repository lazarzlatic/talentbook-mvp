"""Import studies with a location in Serbia from ClinicalTrials.gov (API v2 JSON).

Snapshot: backend/data/public/ctgov/ctg-studies.json.zip, downloaded from
https://clinicaltrials.gov/search?country=Serbia (Download -> JSON, all studies, all fields) on 4. 12. 2026.
The same data is available from GET https://clinicaltrials.gov/api/v2/studies?query.locn=Serbia.

* Study: NCT number, title, phases, conditions, lead sponsor, overall status, dates (data_source PUBLIC_CTGOV).
* Locations in Serbia are matched to canonical institutions (app/importers/normalize.py, plus
  institution_alias). Anonymous locations ("Research Site", "Novartis Investigative Site", empty) are skipped
  because they cannot be tied to an institution. Unknown named hospitals become new shared institutions
  and are listed in import_run for review.
* Investigator names (overallOfficials, contacts) are never imported. Re-running does not create duplicates.

    python -m app.importers.ctgov [file.zip|file.json ...]
"""

import json
import re
import sys
import zipfile
from collections.abc import Iterator
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import Indication
from .common import PublicLinker, finish, link_site, new_run, upsert_public_study
from .normalize import city_name, is_generic_site, looks_like_healthcare, match_clinic, match_indication, match_institution

SOURCE = "PUBLIC_CTGOV"
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "public" / "ctgov"

PHASES = {"EARLY_PHASE1": "I", "PHASE1": "I", "PHASE2": "II", "PHASE3": "III", "PHASE4": "IV"}
# overall study status -> status of the site on the study (public data has no site-level dates or numbers)
STATUS = {
    "NOT_YET_RECRUITING": "START_UP", "RECRUITING": "ENROLLING", "ENROLLING_BY_INVITATION": "ENROLLING",
    "ACTIVE_NOT_RECRUITING": "FOLLOW_UP", "COMPLETED": "CLOSED", "TERMINATED": "CLOSED", "WITHDRAWN": "NOT_SELECTED",
    "SUSPENDED": "HALTED", "UNKNOWN": "CLOSED", "AVAILABLE": "ACTIVATED", "APPROVED_FOR_MARKETING": "CLOSED",
}


def _date(value: str | None) -> date | None:
    if not value:
        return None
    m = re.match(r"(\d{4})-(\d{2})(?:-(\d{2}))?", value)
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3) or 1)) if m else None


def iter_studies(path: Path) -> Iterator[dict]:
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if name.endswith(".json"):
                    data = json.loads(z.read(name))
                    yield from (data if isinstance(data, list) else data.get("studies", [data]))
    else:
        data = json.loads(path.read_text())
        yield from (data if isinstance(data, list) else data.get("studies", [data]))


def import_files(db: Session, paths: list[Path]):
    run = new_run("CTGOV", ", ".join(p.name for p in paths))
    db.add(run)
    linker = PublicLinker(db, SOURCE, run)
    codes = {i.code: i.id for i in db.scalars(select(Indication))}
    anonymous = 0
    for path in paths:
        for st in iter_studies(path):
            ps = st.get("protocolSection", {})
            ident, status = ps.get("identificationModule", {}), ps.get("statusModule", {})
            nct = ident.get("nctId")
            locations = [l for l in ps.get("contactsLocationsModule", {}).get("locations", []) if l.get("country") == "Serbia"]
            if not nct or not locations:
                run.skipped += 1
                continue
            phases = [PHASES[p] for p in ps.get("designModule", {}).get("phases", []) if p in PHASES]
            order = ["I", "II", "III", "IV"]
            conditions = ps.get("conditionsModule", {}).get("conditions", [])
            title = ident.get("briefTitle") or ident.get("officialTitle") or nct
            code = match_indication(*conditions, title)
            study, created = upsert_public_study(db, SOURCE, nct, dict(
                title=title, protocol_code=ident.get("orgStudyIdInfo", {}).get("id"),
                sponsor_name=ps.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name"),
                cro_name=None, phase=max(phases, key=order.index) if phases else None,
                phase_label="/".join(dict.fromkeys(phases)) or None,
                indication_id=codes.get(code) if code else None, conditions=conditions[:20],
                public_status=status.get("overallStatus"), start_date=_date(status.get("startDateStruct", {}).get("date")),
                end_date=_date(status.get("completionDateStruct", {}).get("date")),
                source_ref=f"https://clinicaltrials.gov/study/{nct}",
            ))
            run.created += created
            run.updated += not created
            if not code:
                linker.note(unmapped_study=nct, conditions=conditions[:5])
            site_status = STATUS.get(status.get("overallStatus"), "CLOSED")
            for loc in locations:
                facility = (loc.get("facility") or "").strip()
                if is_generic_site(facility):
                    anonymous += 1
                    continue
                city = city_name(loc.get("city"))
                inst = match_institution(facility, city)
                if inst is None and not looks_like_healthcare(facility):
                    anonymous += 1
                    continue
                emp = linker.institution(inst, facility, city)
                rest = re.split(r"[,;]| - ", facility, maxsplit=1)
                clinic = match_clinic(rest[1]) if len(rest) > 1 else None
                site = linker.site(emp, clinic)
                link_site(db, study, site, SOURCE, site_status, nct)
    run.errors.append({"anonymous_locations_skipped": anonymous})
    finish(run, linker)
    db.flush()
    return run


def default_files() -> list[Path]:
    return sorted([*DATA_DIR.glob("*.zip"), *DATA_DIR.glob("*.json")])


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv] or default_files()
    if not paths:
        print(f"No ClinicalTrials.gov files in {DATA_DIR}")
        return 1
    with SessionLocal() as db:
        run = import_files(db, paths)
        db.commit()
        print(f"ClinicalTrials.gov: studies created {run.created}, updated {run.updated}, skipped {run.skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
