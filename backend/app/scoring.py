"""Site score 0–100 for "Nađi tim za studiju" (FR-08). Pure functions over plain data: no database access.

Parts and default weights (CRO/04, "Pretraga: filteri, rangiranje i prikaz rezultata"):

    patients     K1      30   patients per year in the indication (or the therapeutic area)
    experience   K2      20   PI studies in the indication / area / phase, public studies at the site
    performance  K3      20   enrollment vs. plan, retention, major deviations (own CRO history)
    capacity     K6, K7  10   PI workload and availability, competing studies, team stability and backups
    startup      K4, K8  10   days to activation, to first patient, feasibility response time
    cooperation  K5, K9  10   rating averages (only with >= 3 ratings), query response time

A part without data (e.g. a site the CRO never worked with) is not counted as zero: it is left out and
the remaining weights are scaled up proportionally. The response marks which parts had no data.
"""

import math
from dataclasses import dataclass, field

DEFAULT_WEIGHTS: dict[str, float] = {
    "patients": 30, "experience": 20, "performance": 20, "capacity": 10, "startup": 10, "cooperation": 10,
}
LABELS = {
    "patients": "Pacijenti", "experience": "Iskustvo PI-ja u oblasti i fazi", "performance": "Istorija učinka",
    "capacity": "Kapacitet i stabilnost tima", "startup": "Brz start i zalaganje", "cooperation": "Saradnja i kvalitet podataka",
}


@dataclass
class StudyHistory:
    """One own (CRO) site-on-study row with metrics."""

    same_indication: bool
    enrollment_ratio: float | None = None
    retention_rate: float | None = None
    deviation_rate: float | None = None
    days_to_activation: int | None = None
    days_to_first_patient: int | None = None
    feasibility_response_days: int | None = None
    avg_query_response_days: float | None = None


@dataclass
class Candidate:
    """Everything the score needs about one site + its best PI. Built by app/search.py."""

    patients_indication: int | None = None  # patients/year for the requested indication
    patients_area: int | None = None  # patients/year in other indications of the same area
    patients_needed: int | None = None
    pi_studies_indication: int = 0
    pi_studies_area: int = 0
    pi_studies_phase: int = 0
    pi_years_indication: int = 0
    site_public_area: int = 0  # public (ALIMS / ClinicalTrials.gov) studies at the site in the area
    history: list[StudyHistory] = field(default_factory=list)
    pi_active_studies: int = 0
    competing_studies: int = 0
    pi_availability: str | None = None  # AVAILABLE | LIMITED
    pi_research_fte: float | None = None
    crc_tenure_months: int | None = None  # None = no active CRC
    has_pi_backup: bool = False
    has_crc_backup: bool = False
    rating_averages: list[float] = field(default_factory=list)  # dimension averages with >= 3 ratings


@dataclass
class Part:
    key: str
    label: str
    weight: float
    score: float | None  # 0..1, None = no data
    detail: str

    @property
    def has_data(self) -> bool:
        return self.score is not None


@dataclass
class Score:
    total: float  # 0..100
    parts: list[Part]

    @property
    def missing(self) -> list[str]:
        return [p.key for p in self.parts if not p.has_data]


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def _linear(value: float, best: float, worst: float) -> float:
    """1.0 at `best`, 0.0 at `worst`, linear in between (works for both directions)."""
    return _clamp((value - worst) / (best - worst))


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


# ------------------------------------------------------------------ parts
def patients_part(c: Candidate) -> tuple[float | None, str]:
    if c.patients_indication is None and c.patients_area is None:
        return None, "Centar nije uneo broj pacijenata u ovoj oblasti."
    effective = (c.patients_indication or 0) + 0.3 * (c.patients_area or 0)  # other indications of the area count a little
    reference = max(100, 10 * (c.patients_needed or 0))  # ~10 patients seen per patient to enroll
    score = _clamp(math.log1p(effective) / math.log1p(reference))
    if c.patients_indication is not None:
        return score, f"{c.patients_indication} pacijenata godišnje sa traženom indikacijom."
    return score, f"Indikacija nije uneta; {c.patients_area} pacijenata godišnje u oblasti."


def experience_part(c: Candidate) -> tuple[float | None, str]:
    x = (1.0 * c.pi_studies_indication + 0.5 * c.pi_studies_area + 0.5 * c.pi_studies_phase
         + c.pi_years_indication / 5 + 0.15 * c.site_public_area)
    score = 1 - math.exp(-x / 3)
    detail = (f"PI: {c.pi_studies_indication} studija u indikaciji, {c.pi_studies_area} u oblasti, "
              f"{c.pi_studies_phase} u istoj fazi, {c.pi_years_indication} god. rada sa indikacijom; "
              f"centar: {c.site_public_area} javnih studija u oblasti.")
    return score, detail


def performance_part(c: Candidate) -> tuple[float | None, str]:
    rows = [h for h in c.history if h.enrollment_ratio is not None]
    if not rows:
        return None, "Nema istorije učinka sa vašim CRO-om."
    per_study = []
    for h in rows:
        s = 0.6 * _clamp(h.enrollment_ratio)
        s += 0.25 * (h.retention_rate if h.retention_rate is not None else 0.8)
        s += 0.15 * (1 - _clamp(h.deviation_rate or 0.0))
        per_study.append((s, 2.0 if h.same_indication else 1.0))
    score = sum(s * w for s, w in per_study) / sum(w for _, w in per_study)
    ratio = _mean([h.enrollment_ratio for h in rows])
    return score, f"{len(rows)} studija sa učinkom; prosečno uključeno {round(100 * ratio)}% plana."


def capacity_part(c: Candidate) -> tuple[float | None, str]:
    load = 1 - min(1.0, c.pi_active_studies / 5)
    competing = 1 - min(1.0, c.competing_studies / 3)
    availability = {"AVAILABLE": 1.0, "LIMITED": 0.6}.get(c.pi_availability or "", 0.8)
    fte = c.pi_research_fte if c.pi_research_fte is not None else 0.5
    stability = 0.0 if c.crc_tenure_months is None else min(1.0, c.crc_tenure_months / 36)
    backups = 0.5 * c.has_pi_backup + 0.5 * c.has_crc_backup
    score = 0.3 * load + 0.15 * competing + 0.2 * availability + 0.1 * fte + 0.15 * stability + 0.1 * backups
    detail = (f"PI ima {c.pi_active_studies} aktivnih studija; {c.competing_studies} konkurentnih u centru; "
              + ("CRC " + (f"{c.crc_tenure_months} mes. u centru" if c.crc_tenure_months is not None else "ne postoji"))
              + (", postoji zamena" if c.has_pi_backup or c.has_crc_backup else ", bez zamene") + ".")
    return score, detail


def startup_part(c: Candidate) -> tuple[float | None, str]:
    act = [h.days_to_activation for h in c.history if h.days_to_activation is not None]
    fpi = [h.days_to_first_patient for h in c.history if h.days_to_first_patient is not None]
    fea = [h.feasibility_response_days for h in c.history if h.feasibility_response_days is not None]
    scores = []
    if act:
        scores.append((_linear(_mean(act), 90, 300), 0.4))
    if fpi:
        scores.append((_linear(_mean(fpi), 14, 120), 0.3))
    if fea:
        scores.append((_linear(_mean(fea), 5, 30), 0.3))
    if not scores:
        return None, "Nema podataka o startu i odgovorima na feasibility."
    score = sum(s * w for s, w in scores) / sum(w for _, w in scores)
    parts = []
    if act:
        parts.append(f"aktivacija prosečno {round(_mean(act))} dana")
    if fpi:
        parts.append(f"prvi pacijent {round(_mean(fpi))} dana posle aktivacije")
    if fea:
        parts.append(f"odgovor na feasibility {round(_mean(fea))} dana")
    return score, "; ".join(parts).capitalize() + "."


def cooperation_part(c: Candidate) -> tuple[float | None, str]:
    queries = [h.avg_query_response_days for h in c.history if h.avg_query_response_days is not None]
    scores = []
    if c.rating_averages:
        scores.append((_mean([(a - 1) / 4 for a in c.rating_averages]), 0.7))
    if queries:
        scores.append((_linear(_mean(queries), 2, 14), 0.3))
    if not scores:
        return None, "Nema ocena (najmanje 3 po dimenziji) ni podataka o upitima."
    score = sum(s * w for s, w in scores) / sum(w for _, w in scores)
    parts = []
    if c.rating_averages:
        parts.append(f"prosečna ocena {_mean(c.rating_averages):.1f}/5")
    if queries:
        parts.append(f"odgovor na upite {_mean(queries):.1f} dana")
    return score, "; ".join(parts).capitalize() + "."


PARTS = {
    "patients": patients_part, "experience": experience_part, "performance": performance_part,
    "capacity": capacity_part, "startup": startup_part, "cooperation": cooperation_part,
}


def normalize_weights(weights: dict[str, float] | None) -> dict[str, float]:
    """User weights override the defaults; unknown keys are ignored, negatives become 0."""
    out = dict(DEFAULT_WEIGHTS)
    for k, v in (weights or {}).items():
        if k in out and v is not None:
            out[k] = max(0.0, float(v))
    return out


def score(c: Candidate, weights: dict[str, float] | None = None) -> Score:
    w = normalize_weights(weights)
    parts = []
    for key, fn in PARTS.items():
        value, detail = fn(c)
        parts.append(Part(key, LABELS[key], w[key], None if value is None else round(_clamp(value), 4), detail))
    available = [p for p in parts if p.has_data and p.weight > 0]
    total_weight = sum(p.weight for p in available)
    total = 100 * sum(p.weight * p.score for p in available) / total_weight if total_weight else 0.0
    return Score(round(total, 1), parts)


def contribution(part: Part, parts: list[Part]) -> float | None:
    """Points this part adds to the 0–100 total (after redistributing missing weights)."""
    if not part.has_data or part.weight <= 0:
        return None
    total_weight = sum(p.weight for p in parts if p.has_data and p.weight > 0)
    return round(100 * part.weight * part.score / total_weight, 1)
