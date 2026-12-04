"""Import studies and sites from ALIMS agendas ("Dnevni red za sednicu Komisije za klinička ispitivanja").

Snapshots: backend/data/public/alims/*.pdf (the build environment has no access to alims.gov.rs).

* Each new request (number ending "515 038") becomes a shared study (data_source PUBLIC_ALIMS,
  public_id = request number, submitted_on = session date). Amendments ("515 039", section
  "Izmene i dopune") are skipped: they are not new studies and list investigators by name.
* Institution -> employer (kind HEALTHCARE_INSTITUTION), clinic -> site, participation -> study_site with
  status START_UP. The UI shows it as "zahtev podnet ALIMS-u": an agenda does not mean approval.
* Phase comes from the title ("faze 3", "faza II"); the indication from a keyword dictionary.
  Unmapped studies are listed for the administrator (GET /api/admin/unmapped-studies).
* Investigator names are never imported. Re-running does not create duplicates.

    python -m app.importers.alims [file.pdf ...]
"""

import re
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import Indication
from .common import PublicLinker, finish, link_site, new_run, upsert_public_study
from .normalize import CLINIC_WORDS, match_clinic, match_indication, match_institution, match_phase, norm

SOURCE = "PUBLIC_ALIMS"
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "public" / "alims"

REQ_RE = re.compile(r"^(\d{9})\s+(\d{4})\s+59010 007 000\s+515\s+(\d{3})")
DATE_RE = re.compile(r"održati\s+(\d{1,2})\.(\d{1,2})\.(\d{4})")
INSTITUTION_START = re.compile(
    r"^(univerzitetski|klinicki centar|klinicko[ -]bolnicki|institut|opsta bolnica|zdravstveni centar|specijalna bolnica|gradski zavod|"
    r"zavod za|vojnomedicinsk|dom zdravlja|poliklinik|euromedik|acibadem|klinika za neurologiju i psihijatriju za decu)"
)


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def split_institutions(cell: str) -> list[str]:
    """The 'Ustanove' cell lists one institution per entry; an entry may wrap over several lines.
    A new entry starts on a line that begins with an institution word (UKC, Institut, Opšta bolnica...)."""
    entries: list[str] = []
    for line in (cell or "").split("\n"):
        line = line.strip()
        if not line:
            continue
        if not entries or INSTITUTION_START.match(norm(line)):
            entries.append(line)
        else:
            entries[-1] += " " + line
    return [e.strip(" ,") for e in entries if e.strip(" ,")]


def parse_entry(entry: str) -> tuple[str, str | None]:
    """'UKC Srbije, Klinika za pulmologiju' -> (institution text, clinic text or None)."""
    m = re.search(r"\s(Klinika za|KLINIKA ZA|Klinici za)\s", entry)  # "KBC Zemun Klinika za internu..." (no comma)
    if "," in entry:
        inst, rest = entry.split(",", 1)
    elif m and m.start() > 5:
        inst, rest = entry[: m.start()], entry[m.start():]
    elif " - " in entry:
        inst, rest = entry.split(" - ", 1)
    else:
        inst, rest = entry, ""
    rest = rest.strip(" ,-–")
    clinic = rest if rest and CLINIC_WORDS.search(norm(rest)) else None
    return inst.strip(" ,-–"), clinic


def parse_pdf(path: Path) -> tuple[date | None, list[dict]]:
    import pdfplumber

    rows: list[dict] = []
    session_date = None
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if session_date is None and (m := DATE_RE.search(text)):
                session_date = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            for table in page.extract_tables():
                for raw in table:
                    cells = [(c or "").strip() for c in raw if (c or "").strip()]
                    if len(cells) < 5:
                        continue
                    m = REQ_RE.match(_clean(cells[0]))
                    if not m:
                        continue
                    if m.group(3) != "038":  # amendments: skip (not new studies, contain investigator names)
                        rows.append({"skip": f"{m.group(1)}/{m.group(2)}"})
                        continue
                    if len(cells) == 6:
                        _, title, protocol, institutions, sponsor, applicant = cells
                    else:  # protocol cell missing
                        _, title, institutions, sponsor, applicant = cells[:5]
                        protocol = ""
                    rows.append({
                        "public_id": f"{m.group(1)}/{m.group(2)}",
                        "title": _clean(title).strip("“”\""),
                        "protocol": _clean(protocol).replace("- ", "-").replace("protokol ", "") or None,
                        "institutions": split_institutions(institutions),
                        "sponsor": re.sub(r"^ORG-\d+,\s*", "", _clean(sponsor)) or None,
                        "cro": (_clean(applicant.split("Naziv firme:", 1)[1]) if "Naziv firme:" in applicant else None),
                    })
    return session_date, rows


def import_files(db: Session, paths: list[Path]):
    run = new_run("ALIMS", ", ".join(p.name for p in paths))
    db.add(run)
    linker = PublicLinker(db, SOURCE, run)
    codes = {i.code: i.id for i in db.scalars(select(Indication))}
    for path in paths:
        try:
            session_date, rows = parse_pdf(path)
        except Exception as ex:  # noqa: BLE001
            linker.note(file=path.name, error=str(ex))
            continue
        for row in rows:
            if "skip" in row:
                run.skipped += 1
                continue
            phase, label = match_phase(row["title"])
            code = match_indication(row["title"])
            study, created = upsert_public_study(db, SOURCE, row["public_id"], dict(
                title=row["title"], protocol_code=row["protocol"], sponsor_name=row["sponsor"], cro_name=row["cro"],
                phase=phase, phase_label=label, indication_id=codes.get(code) if code else None,
                conditions=[], submitted_on=session_date, source_ref=f"ALIMS zahtev {row['public_id']} ({path.name})",
            ))
            if created:
                run.created += 1
            else:
                run.updated += 1
            if not code:
                linker.note(unmapped_study=row["public_id"], title=row["title"][:160])
            for entry in row["institutions"]:
                inst_text, clinic_text = parse_entry(entry)
                inst = match_institution(inst_text) or match_institution(entry)
                emp = linker.institution(inst, inst_text, None)
                clinic = (match_clinic(clinic_text) or _clinic_name(clinic_text)) if clinic_text else None
                site = linker.site(emp, clinic)
                link_site(db, study, site, SOURCE, "START_UP", f"ALIMS zahtev {row['public_id']}")
    finish(run, linker)
    db.flush()
    return run


def _clinic_name(text: str) -> str:
    t = _clean(text).split(" - ")[0].split(",")[0]
    t = t[:1].upper() + t[1:].lower() if t.isupper() else t
    return t[:200]


def default_files() -> list[Path]:
    return sorted(DATA_DIR.glob("*.pdf"))


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv] or default_files()
    if not paths:
        print(f"No ALIMS PDF files in {DATA_DIR}")
        return 1
    with SessionLocal() as db:
        run = import_files(db, paths)
        db.commit()
        print(f"ALIMS: studies created {run.created}, updated {run.updated}, skipped (amendments) {run.skipped}, notes {len(run.errors)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
