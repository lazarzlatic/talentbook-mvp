"""Study / site-on-study rules (FR-05), ratings (FR-06) and compliance (FR-07): pure functions, unit-tested."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from fastapi import HTTPException

from .enums import RATING_DIMENSION

# Milestones in the order they must happen (each pair checked only when both dates are present)
MILESTONES = ["feasibility_sent_on", "feasibility_returned_on", "selected_on", "activated_on",
              "first_patient_on", "last_patient_on", "closed_on"]
METRICS = ["target_enrollment", "screened", "randomized", "screen_failed", "discontinued", "major_deviations",
           "avg_query_response_days"]

# Main life cycle; a site may skip forward (not every CRO records every step) but never go back.
LIFECYCLE = ["IDENTIFIED", "FEASIBILITY", "QUALIFIED", "SELECTED", "START_UP", "ACTIVATED", "ENROLLING", "FOLLOW_UP", "CLOSED"]
PRE_SELECTION = {"IDENTIFIED", "FEASIBILITY", "QUALIFIED"}
RUNNING = {"SELECTED", "START_UP", "ACTIVATED", "ENROLLING", "FOLLOW_UP"}
ACTIVE = {"ACTIVATED", "ENROLLING", "FOLLOW_UP"}  # counts for active_studies (K6)


def allowed_transition(old: str, new: str) -> bool:
    if old == new:
        return True
    if old in ("CLOSED", "NOT_SELECTED"):
        return False  # terminal
    if new == "NOT_SELECTED":
        return old in PRE_SELECTION
    if new == "HALTED":
        return old in RUNNING
    if old == "HALTED":
        return new in ACTIVE or new == "CLOSED"  # resume or close
    return new in LIFECYCLE and LIFECYCLE.index(new) > LIFECYCLE.index(old)


def validate_study_site(values: dict, old_status: str | None = None) -> None:
    """422 on non-chronological milestones, impossible counts or a forbidden status change."""
    errors = []
    dated = [(k, values.get(k)) for k in MILESTONES if values.get(k)]
    for (k1, d1), (k2, d2) in zip(dated, dated[1:]):
        if d2 < d1:
            errors.append(f"{k2} ({d2}) must not be before {k1} ({d1})")
    n = {k: values.get(k) for k in METRICS}
    if n["randomized"] is not None and n["screened"] is not None and n["randomized"] > n["screened"]:
        errors.append("randomized cannot be greater than screened")
    if n["screen_failed"] is not None and n["screened"] is not None and n["screen_failed"] > n["screened"]:
        errors.append("screen_failed cannot be greater than screened")
    if n["discontinued"] is not None and n["randomized"] is not None and n["discontinued"] > n["randomized"]:
        errors.append("discontinued cannot be greater than randomized")
    if old_status is not None and not allowed_transition(old_status, values["status"]):
        errors.append(f"status change {old_status} -> {values['status']} is not allowed")
    if errors:
        raise HTTPException(422, "; ".join(errors))


def _ratio(a, b) -> float | None:
    return round(a / b, 3) if a is not None and b else None


def _days(a: date | None, b: date | None) -> int | None:
    return (b - a).days if a and b else None


def derived_metrics(ss) -> dict:
    """Derived values from CRO/04 'Izvedene vrednosti' for one study_site row."""
    return {
        "enrollment_ratio": _ratio(ss.randomized, ss.target_enrollment),
        "retention_rate": round(1 - ss.discontinued / ss.randomized, 3) if ss.randomized and ss.discontinued is not None else None,
        "deviation_rate": _ratio(ss.major_deviations, ss.randomized),
        "days_to_activation": _days(ss.selected_on, ss.activated_on),
        "days_to_first_patient": _days(ss.activated_on, ss.first_patient_on),
        "feasibility_response_days": _days(ss.feasibility_sent_on, ss.feasibility_returned_on),
    }


# ------------------------------------------------------------------ confidentiality
def can_see_confidential(study, user_id: int | None) -> bool:
    """A confidential study is shown in full only to the user who entered it (CRO/04 FR-05)."""
    return not study.is_confidential or (user_id is not None and study.created_by == user_id)


# ------------------------------------------------------------------ ratings
MIN_RATINGS_FOR_AVERAGE = 3


@dataclass
class DimensionSummary:
    dimension: str
    average: float | None
    count: int


def current_ratings(ratings: list) -> list:
    """Ratings that are not replaced by a later correction."""
    replaced = {r.replaces_id for r in ratings if r.replaces_id}
    return [r for r in ratings if r.id not in replaced]


def summarize(ratings: list) -> list[DimensionSummary]:
    by_dim: dict[str, list[int]] = defaultdict(list)
    for r in current_ratings(ratings):
        by_dim[r.dimension].append(r.score)
    out = []
    for dim in RATING_DIMENSION:
        scores = by_dim.get(dim, [])
        avg = round(sum(scores) / len(scores), 2) if len(scores) >= MIN_RATINGS_FOR_AVERAGE else None
        out.append(DimensionSummary(dim, avg, len(scores)))
    return out


# ------------------------------------------------------------------ compliance
def is_active_flag(flag, on: date | None = None) -> bool:
    on = on or date.today()
    return flag.resolved_on is None or flag.resolved_on > on


def is_debarred(flags: list, on: date | None = None) -> bool:
    """FR-07: an active DEBARMENT excludes the person from search results (used by FR-08 in iteration 3)."""
    return any(f.type == "DEBARMENT" and is_active_flag(f, on) for f in flags)
