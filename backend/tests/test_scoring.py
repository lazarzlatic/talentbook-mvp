"""NFR-03: every score part, the "no data" case and weight handling (pure functions, no database)."""

import pytest

from app import scoring
from app.scoring import Candidate, StudyHistory


def part(result, key):
    return next(p for p in result.parts if p.key == key)


def full_history(**kw):
    base = dict(same_indication=True, enrollment_ratio=1.0, retention_rate=0.9, deviation_rate=0.05, days_to_activation=90,
                days_to_first_patient=14, feasibility_response_days=5, avg_query_response_days=2)
    base.update(kw)
    return StudyHistory(**base)


# ------------------------------------------------------------------ patients (K1)
def test_patients_no_data():
    value, detail = scoring.patients_part(Candidate())
    assert value is None and "nije uneo" in detail


def test_patients_grows_with_volume_and_caps():
    low = scoring.patients_part(Candidate(patients_indication=10))[0]
    high = scoring.patients_part(Candidate(patients_indication=500))[0]
    assert 0 < low < high == 1.0


def test_patients_reference_depends_on_needed():
    few = scoring.patients_part(Candidate(patients_indication=100, patients_needed=5))[0]
    many = scoring.patients_part(Candidate(patients_indication=100, patients_needed=50))[0]
    assert few == 1.0 and many < few


def test_patients_area_only_counts_less():
    v, detail = scoring.patients_part(Candidate(patients_area=100))
    assert 0 < v < scoring.patients_part(Candidate(patients_indication=100))[0]
    assert "oblasti" in detail


# ------------------------------------------------------------------ experience (K2)
def test_experience_zero_and_growth():
    assert scoring.experience_part(Candidate())[0] == 0
    a = scoring.experience_part(Candidate(pi_studies_area=1))[0]
    b = scoring.experience_part(Candidate(pi_studies_indication=1))[0]
    c = scoring.experience_part(Candidate(pi_studies_indication=6, pi_studies_phase=4, pi_years_indication=15, site_public_area=10))[0]
    assert 0 < a < b < c < 1


# ------------------------------------------------------------------ performance (K3)
def test_performance_no_history():
    assert scoring.performance_part(Candidate())[0] is None
    # rows without enrollment data do not count either
    assert scoring.performance_part(Candidate(history=[StudyHistory(same_indication=True)]))[0] is None


def test_performance_values():
    good = scoring.performance_part(Candidate(history=[full_history()]))[0]
    bad = scoring.performance_part(Candidate(history=[full_history(enrollment_ratio=0.2, retention_rate=0.5, deviation_rate=0.5)]))[0]
    assert good == pytest.approx(0.6 + 0.25 * 0.9 + 0.15 * 0.95)
    assert bad < good
    # over-enrollment is capped, missing retention/deviation get neutral defaults
    v = scoring.performance_part(Candidate(history=[StudyHistory(same_indication=False, enrollment_ratio=2.0)]))[0]
    assert v == pytest.approx(0.6 + 0.25 * 0.8 + 0.15)


def test_performance_same_indication_weighs_double():
    c = Candidate(history=[full_history(enrollment_ratio=1.0), full_history(same_indication=False, enrollment_ratio=0.0)])
    v, detail = scoring.performance_part(c)
    g = scoring.performance_part(Candidate(history=[full_history()]))[0]
    b = scoring.performance_part(Candidate(history=[full_history(enrollment_ratio=0.0)]))[0]
    assert v == pytest.approx((2 * g + b) / 3)
    assert "2 studija" in detail and "50%" in detail


# ------------------------------------------------------------------ capacity and stability (K6, K7)
def test_capacity_best_and_worst():
    best = scoring.capacity_part(Candidate(pi_availability="AVAILABLE", pi_research_fte=1.0, crc_tenure_months=48,
                                           has_pi_backup=True, has_crc_backup=True))
    worst = scoring.capacity_part(Candidate(pi_active_studies=8, competing_studies=5, pi_availability="LIMITED",
                                            pi_research_fte=0.0, crc_tenure_months=None))
    assert best[0] == pytest.approx(1.0)
    assert worst[0] == pytest.approx(0.2 * 0.6)
    assert "postoji zamena" in best[1] and "ne postoji" in worst[1] and "bez zamene" in worst[1]


def test_capacity_unknown_availability_is_neutral():
    v = scoring.capacity_part(Candidate(crc_tenure_months=18))[0]
    assert v == pytest.approx(0.3 + 0.15 + 0.2 * 0.8 + 0.1 * 0.5 + 0.15 * 0.5)


# ------------------------------------------------------------------ fast start (K4, K8)
def test_startup_no_data():
    assert scoring.startup_part(Candidate(history=[StudyHistory(same_indication=True, enrollment_ratio=1)]))[0] is None


def test_startup_scale():
    fast = scoring.startup_part(Candidate(history=[full_history()]))
    slow = scoring.startup_part(Candidate(history=[full_history(days_to_activation=300, days_to_first_patient=120, feasibility_response_days=30)]))
    mid = scoring.startup_part(Candidate(history=[StudyHistory(same_indication=True, days_to_activation=195)]))
    assert fast[0] == 1.0 and slow[0] == 0.0 and mid[0] == pytest.approx(0.5)
    assert "aktivacija prosečno 90 dana" in fast[1].lower() and "feasibility" in fast[1]


def test_startup_partial_data():
    v, detail = scoring.startup_part(Candidate(history=[StudyHistory(same_indication=True, feasibility_response_days=5),
                                                        StudyHistory(same_indication=True, days_to_first_patient=14)]))
    assert v == 1.0 and "aktivacija" not in detail.lower()


# ------------------------------------------------------------------ cooperation (K5, K9)
def test_cooperation_no_data():
    assert scoring.cooperation_part(Candidate())[0] is None


def test_cooperation_ratings_and_queries():
    assert scoring.cooperation_part(Candidate(rating_averages=[5, 5]))[0] == 1.0
    assert scoring.cooperation_part(Candidate(rating_averages=[1]))[0] == 0.0
    v, detail = scoring.cooperation_part(Candidate(rating_averages=[3], history=[full_history(avg_query_response_days=14)]))
    assert v == pytest.approx(0.7 * 0.5)
    assert "3.0/5" in detail and "14.0 dana" in detail
    only_q = scoring.cooperation_part(Candidate(history=[full_history(avg_query_response_days=2)]))
    assert only_q[0] == 1.0 and "ocena" not in only_q[1]


# ------------------------------------------------------------------ total, weights, missing parts
def test_new_site_is_scored_from_available_parts():
    c = Candidate(patients_indication=1000, pi_studies_indication=30)  # no history, no ratings
    r = scoring.score(c)
    assert set(r.missing) == {"performance", "startup", "cooperation"}
    have = [p for p in r.parts if p.has_data]
    expected = 100 * sum(p.weight * p.score for p in have) / sum(p.weight for p in have)
    assert r.total == pytest.approx(round(expected, 1))
    assert r.total > 80  # not pushed to the bottom because history is missing
    assert scoring.contribution(part(r, "performance"), r.parts) is None
    pts = [scoring.contribution(p, r.parts) for p in have]
    assert sum(pts) == pytest.approx(r.total, abs=0.3)


def test_full_data_default_weights():
    c = Candidate(patients_indication=1000, pi_studies_indication=30, history=[full_history()], pi_availability="AVAILABLE",
                  pi_research_fte=1, crc_tenure_months=60, has_pi_backup=True, has_crc_backup=True, rating_averages=[5])
    r = scoring.score(c)
    assert r.missing == [] and r.total > 95
    assert [p.weight for p in r.parts] == [30, 20, 20, 10, 10, 10]


def test_user_weights_change_ranking():
    patients_site = Candidate(patients_indication=1000, pi_studies_indication=1)
    expert_site = Candidate(patients_indication=5, pi_studies_indication=20)
    assert scoring.score(patients_site).total > scoring.score(expert_site).total
    w = {"patients": 0, "experience": 100}
    assert scoring.score(expert_site, w).total > scoring.score(patients_site, w).total


def test_normalize_weights():
    w = scoring.normalize_weights({"patients": -5, "nepoznato": 50, "startup": None, "experience": "40"})
    assert w["patients"] == 0 and w["experience"] == 40 and w["startup"] == 10 and "nepoznato" not in w
    assert scoring.normalize_weights(None) == scoring.DEFAULT_WEIGHTS


def test_all_weights_zero():
    r = scoring.score(Candidate(patients_indication=10), {k: 0 for k in scoring.DEFAULT_WEIGHTS})
    assert r.total == 0
    assert scoring.contribution(part(r, "patients"), r.parts) is None
