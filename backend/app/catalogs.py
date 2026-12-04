"""MKB-10 chapters, default therapeutic areas and code -> area mapping (FR-01)."""

import re

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .models import Indication, TherapeuticArea

CODE_RE = re.compile(r"^([A-Z])(\d{2})(?:\.(\d{1,2}))?$")

# WHO ICD-10 chapters (same in the Serbian MKB-10 edition)
CHAPTERS = [
    ("I", "A00-B99"), ("II", "C00-D48"), ("III", "D50-D89"), ("IV", "E00-E90"), ("V", "F00-F99"),
    ("VI", "G00-G99"), ("VII", "H00-H59"), ("VIII", "H60-H95"), ("IX", "I00-I99"), ("X", "J00-J99"),
    ("XI", "K00-K93"), ("XII", "L00-L99"), ("XIII", "M00-M99"), ("XIV", "N00-N99"), ("XV", "O00-O99"),
    ("XVI", "P00-P96"), ("XVII", "Q00-Q99"), ("XVIII", "R00-R99"), ("XIX", "S00-T98"), ("XX", "V01-Y98"),
    ("XXI", "Z00-Z99"), ("XXII", "U00-U99"),
]

# Default therapeutic areas (agreed 4. 12. 2026); APP_ADMIN can change them via the API.
DEFAULT_AREAS = [
    ("Infektivne bolesti", ["A00-B99"]),
    ("Onkologija", ["C00-D48"]),
    ("Hematologija", ["D50-D89"]),
    ("Endokrinologija", ["E00-E90"]),
    ("Psihijatrija", ["F00-F99"]),
    ("Neurologija", ["G00-G99"]),
    ("Oftalmologija", ["H00-H59"]),
    ("Kardiologija", ["I00-I99"]),
    ("Pulmologija", ["J00-J99"]),
    ("Gastroenterologija", ["K00-K93"]),
    ("Dermatologija", ["L00-L99"]),
    ("Reumatologija", ["M00-M99"]),
    ("Nefrologija i urologija", ["N00-N99"]),
]


def normalize_code(raw: str) -> str | None:
    """'C341' / 'c34.1' / 'C34.1*' -> 'C34.1'. Returns None for block headings ('A00-A09') and junk."""
    code = raw.strip().upper().rstrip("*†+").replace(" ", "")
    if re.fullmatch(r"[A-Z]\d{3,4}", code):
        code = f"{code[:3]}.{code[3:]}"
    return code if CODE_RE.match(code) else None


def _key(code3: str) -> tuple[str, int]:
    return code3[0], int(code3[1:3])


def in_range(code: str, rng: str) -> bool:
    lo, _, hi = rng.partition("-")
    hi = hi or lo
    k = _key(code[:3])
    return _key(lo.strip()) <= k <= _key(hi.strip())


def chapter_for(code: str) -> str | None:
    return next((ch for ch, rng in CHAPTERS if in_range(code, rng)), None)


def area_for(code: str, areas: list[TherapeuticArea]) -> int | None:
    for a in areas:
        if any(in_range(code, r) for r in a.mkb_ranges or []):
            return a.id
    return None


def valid_range(rng: str) -> bool:
    lo, _, hi = rng.partition("-")
    return all(re.fullmatch(r"[A-Z]\d{2}", x.strip()) for x in (lo, hi or lo))


def reassign_areas(db: Session) -> int:
    """Recompute indication.therapeutic_area_id from area ranges (after import or area edit)."""
    areas = list(db.scalars(select(TherapeuticArea).order_by(TherapeuticArea.id)))
    db.execute(update(Indication).values(therapeutic_area_id=None))
    changed = 0
    for ind in db.scalars(select(Indication)):
        aid = area_for(ind.code, areas)
        if aid:
            ind.therapeutic_area_id = aid
            changed += 1
    db.flush()
    return changed


def ensure_default_areas(db: Session) -> None:
    existing = {a.name for a in db.scalars(select(TherapeuticArea))}
    for name, ranges in DEFAULT_AREAS:
        if name not in existing:
            db.add(TherapeuticArea(name=name, mkb_ranges=ranges))
    db.flush()
