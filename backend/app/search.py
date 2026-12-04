"""FR-08 "Nađi tim za studiju": hard filters + ranking. Data is loaded in bulk (a fixed number of queries,
independent of the number of sites) through the normal tenancy filter, then scored by app/scoring.py."""

from collections import defaultdict
from datetime import date

from fastapi import HTTPException
from types import SimpleNamespace as NS

from sqlalchemy import Integer, any_, func, literal, or_, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session

from . import scoring
from .models import (ComplianceFlag, Employer, Indication, Person, PersonIndication, PersonSkill, Qualification, Rating, Site,
                     SiteIndication, SiteStaff, Skill, Study, StudyRole, StudySite)
from .services import availability_unconfirmed, gcp_expiring, gcp_valid, months_between
from .studies import ACTIVE, current_ratings, derived_metrics, is_active_flag, summarize

ROLE_LABEL = {"PI": "PI", "SUB_I": "Sub-I", "CRC": "CRC", "STUDY_NURSE": "sestra", "PHARMACIST": "farmaceut"}
DEFAULT_ROLES = ["PI", "CRC"]
EXCLUSIONS = {
    "no_pi": "Bez aktivnog PI-ja u vašim podacima",
    "no_experience": "PI bez iskustva u oblasti",
    "no_gcp": "PI bez važećeg GCP-a",
    "debarred": "PI na listi zabrana",
    "not_available": "PI ne prima nove studije",
}


def _any(col, ids):
    """`col = ANY(:array)`: one array parameter instead of thousands of IN parameters."""
    return col == any_(literal(list(ids), ARRAY(Integer)))


def _badge(code: str, label: str, tone: str = "default") -> dict:
    return {"code": code, "label": label, "tone": tone}


def search_sites(db: Session, q, today: date | None = None) -> dict:
    today = today or date.today()
    ind = db.get(Indication, q.indication_id)
    if ind is None:
        raise HTTPException(422, "Unknown indication_id")
    family = set(db.scalars(select(Indication.id).where(or_(
        Indication.id == ind.id, Indication.parent_code == ind.code, Indication.code == (ind.parent_code or "-")))))
    area_id = ind.therapeutic_area_id
    if area_id:
        area = set(db.scalars(select(Indication.id).where(Indication.therapeutic_area_id == area_id)))
    else:
        area = set(family)
    required_roles = list(dict.fromkeys(["PI", *(q.required_roles or DEFAULT_ROLES)]))
    weights = scoring.normalize_weights(q.weights)

    # ---------------------------------------------------------- 1. sites (location, equipment)
    # Column selects (no ORM identity map) keep this fast at 10k people / 2k sites (NFR-02); tenancy still applies.
    stmt = select(Site.id, Site.name, Site.city, Site.equipment, Employer.id, Employer.name, Employer.kind, Employer.city) \
        .join(Employer, Site.employer_id == Employer.id)
    if q.country:
        stmt = stmt.where(Site.country.ilike(f"%{q.country.strip()}%"))
    if q.city:
        stmt = stmt.where(Site.city.ilike(f"%{q.city.strip()}%"))
    all_sites = [NS(id=r[0], name=r[1], city=r[2], equipment=r[3] or [], employer=NS(id=r[4], name=r[5], kind=r[6], city=r[7]))
                 for r in db.execute(stmt)]
    wanted_eq = {e.strip().lower() for e in q.required_equipment or [] if e.strip()}
    sites = [x for x in all_sites if wanted_eq <= {e.lower() for e in x.equipment}]
    excluded = {"equipment": len(all_sites) - len(sites)}
    excluded.update({k: 0 for k in EXCLUSIONS})
    site_by_id = {x.id: x for x in sites}
    site_ids = list(site_by_id)
    if not site_ids:
        return _response(q, weights, [], excluded)

    # ---------------------------------------------------------- 2. active staff + people
    staff_rows = []
    people: dict[int, NS] = {}
    for r in db.execute(select(
            SiteStaff.site_id, SiteStaff.person_id, SiteStaff.role, SiteStaff.start_date, SiteStaff.research_fte, SiteStaff.is_backup,
            Person.first_name, Person.last_name, Person.title, Person.specialty, Person.data_source, Person.availability_status,
            Person.availability_updated_at, Person.languages)
            .join(Person, SiteStaff.person_id == Person.id)
            .where(_any(SiteStaff.site_id, site_ids), SiteStaff.start_date <= today,
                   or_(SiteStaff.end_date.is_(None), SiteStaff.end_date >= today))):
        person = people.get(r.person_id) or NS(
            id=r.person_id, first_name=r.first_name, last_name=r.last_name, title=r.title, specialty=r.specialty,
            data_source=r.data_source, availability_status=r.availability_status,
            availability_updated_at=r.availability_updated_at, languages=r.languages or [])
        people[r.person_id] = person
        staff_rows.append(NS(site_id=r.site_id, person_id=r.person_id, role=r.role, start_date=r.start_date,
                             research_fte=r.research_fte, is_backup=r.is_backup, person=person))
    staff_by_site: dict[int, list] = defaultdict(list)
    for r in staff_rows:
        staff_by_site[r.site_id].append(r)
    person_ids = {r.person_id for r in staff_rows}
    pi_ids = {r.person_id for r in staff_rows if r.role == "PI"}

    gcp: dict[int, list] = defaultdict(list)
    for qual in db.execute(select(Qualification.person_id, Qualification.type, Qualification.expires_on)
                           .where(_any(Qualification.person_id, person_ids), Qualification.type == "GCP")):
        gcp[qual.person_id].append(qual)

    person_flags: dict[int, list] = defaultdict(list)
    site_flags: dict[int, list] = defaultdict(list)
    flag_cols = (ComplianceFlag.person_id, ComplianceFlag.site_id, ComplianceFlag.type, ComplianceFlag.resolved_on)
    for f in db.execute(select(*flag_cols).where(or_(_any(ComplianceFlag.person_id, person_ids), _any(ComplianceFlag.site_id, site_ids)))):
        if is_active_flag(f, today):
            if f.person_id in person_ids:
                person_flags[f.person_id].append(f)
            if f.site_id in site_by_id:
                site_flags[f.site_id].append(f)

    # PI experience: declared (person_indication) and from studies (study_role)
    pi_ind: dict[int, list[tuple[int, int | None]]] = defaultdict(list)
    for pid, iid, years in db.execute(select(PersonIndication.person_id, PersonIndication.indication_id, PersonIndication.years)
                                      .where(_any(PersonIndication.person_id, pi_ids))):
        if iid in area:
            pi_ind[pid].append((iid, years))
    pi_studies: dict[int, dict[int, tuple]] = defaultdict(dict)  # person -> study_id -> (indication, phase, active)
    for pid, sid, iid, phase, status, end in db.execute(select(
            StudyRole.person_id, Study.id, Study.indication_id, Study.phase, StudySite.status, StudyRole.end_date)
            .join(StudySite, StudyRole.study_site_id == StudySite.id).join(Study, StudySite.study_id == Study.id)
            .where(_any(StudyRole.person_id, pi_ids))):
        active = status in ACTIVE and (end is None or end >= today)
        prev = pi_studies[pid].get(sid)
        pi_studies[pid][sid] = (iid, phase, active or (prev[2] if prev else False))

    # site history: own CRO rows (metrics), public rows (experience), active rows in the area (competition)
    history: dict[int, list] = defaultdict(list)
    public_area: dict[int, set] = defaultdict(set)
    competing: dict[int, set] = defaultdict(set)
    ss_site: dict[int, int] = {}
    ss_cols = [StudySite.id, StudySite.study_id, StudySite.site_id, StudySite.organization_id, StudySite.status,
               StudySite.randomized, StudySite.target_enrollment, StudySite.discontinued, StudySite.major_deviations,
               StudySite.selected_on, StudySite.activated_on, StudySite.first_patient_on, StudySite.feasibility_sent_on,
               StudySite.feasibility_returned_on, StudySite.avg_query_response_days]
    for ss in db.execute(select(*ss_cols, Study.indication_id).join(Study, StudySite.study_id == Study.id)
                         .where(_any(StudySite.site_id, site_ids))):
        iid = ss.indication_id
        ss_site[ss.id] = ss.site_id
        in_area = iid in area
        if ss.organization_id is None:
            if in_area:
                public_area[ss.site_id].add(ss.study_id)
        else:
            d = derived_metrics(ss)
            history[ss.site_id].append(scoring.StudyHistory(
                same_indication=iid in family, enrollment_ratio=d["enrollment_ratio"], retention_rate=d["retention_rate"],
                deviation_rate=d["deviation_rate"], days_to_activation=d["days_to_activation"],
                days_to_first_patient=d["days_to_first_patient"], feasibility_response_days=d["feasibility_response_days"],
                avg_query_response_days=ss.avg_query_response_days))
        if in_area and ss.status in ACTIVE:
            competing[ss.site_id].add(ss.study_id)

    site_ratings: dict[int, list] = defaultdict(list)
    person_ratings: dict[int, list] = defaultdict(list)
    for r in db.execute(select(Rating.id, Rating.study_site_id, Rating.person_id, Rating.dimension, Rating.score, Rating.replaces_id)
                        .where(_any(Rating.study_site_id, ss_site))):
        if r.person_id is None:
            site_ratings[ss_site[r.study_site_id]].append(r)
        else:
            person_ratings[r.person_id].append(r)

    # patients per year: max per (site, indication) over shared + own rows, then summed
    patients: dict[int, dict[int, int]] = defaultdict(dict)
    for sid, iid, n in db.execute(select(SiteIndication.site_id, SiteIndication.indication_id, SiteIndication.patients_per_year)
                                  .where(_any(SiteIndication.site_id, site_ids))):
        if iid in area and n is not None:
            patients[sid][iid] = max(n, patients[sid].get(iid, 0))

    # skills of active staff (badges only)
    wanted_skills = {x.strip().lower() for x in q.required_skills or [] if x.strip()}
    staff_skills: dict[int, set[str]] = defaultdict(set)
    if wanted_skills:
        for pid, name in db.execute(select(PersonSkill.person_id, func.lower(Skill.name)).join(Skill)
                                    .where(_any(PersonSkill.person_id, person_ids), func.lower(Skill.name).in_(wanted_skills))):
            staff_skills[pid].add(name)
    languages = [x.strip().lower() for x in q.languages or [] if x.strip()]

    # ---------------------------------------------------------- 3. per site: hard filters, best PI, score
    items = []
    for sid, site in site_by_id.items():
        staff = staff_by_site.get(sid, [])
        pis = [r for r in staff if r.role == "PI"]
        if not pis:
            excluded["no_pi"] += 1
            continue
        reasons: dict[str, int] = defaultdict(int)
        best = None
        for pi_row in pis:
            person = pi_row.person
            studies = pi_studies.get(person.id, {})
            area_studies = {k: v for k, v in studies.items() if v[0] in area}
            if not area_studies and not pi_ind.get(person.id):
                reasons["no_experience"] += 1
                continue
            if not gcp_valid(gcp.get(person.id, []), today):
                reasons["no_gcp"] += 1
                continue
            if any(f.type == "DEBARMENT" for f in person_flags.get(person.id, [])):
                reasons["debarred"] += 1
                continue
            if person.availability_status == "NOT_AVAILABLE":
                reasons["not_available"] += 1
                continue
            cand = _candidate(q, pi_row, staff, area_studies, studies, pi_ind.get(person.id, []), family, sid,
                              patients, public_area, history, competing, site_ratings, person_ratings, today)
            result = scoring.score(cand, weights)
            if best is None or result.total > best[1].total:
                best = (pi_row, result, cand)
        if best is None:
            # count the site once, under the reason that stopped its most promising PI
            for key in EXCLUSIONS:
                if reasons.get(key):
                    excluded[key] += 1
                    break
            continue
        items.append(_item(site, staff, best, required_roles, gcp, person_flags, site_flags, history, competing,
                           wanted_skills, staff_skills, languages, today))

    items.sort(key=lambda x: (-x["score"], x["site"]["name"]))
    return _response(q, weights, items, excluded)


def _candidate(q, pi_row, staff, area_studies, studies, declared, family, sid, patients, public_area, history,
               competing, site_ratings, person_ratings, today) -> scoring.Candidate:
    person = pi_row.person
    fam_pat = [n for iid, n in patients.get(sid, {}).items() if iid in family]
    other_pat = [n for iid, n in patients.get(sid, {}).items() if iid not in family]
    crcs = [r for r in staff if r.role == "CRC"]
    main_crcs = [r for r in crcs if not r.is_backup] or crcs
    averages = [d.average for d in summarize(site_ratings.get(sid, []) + current_ratings(person_ratings.get(person.id, [])))
                if d.average is not None]
    return scoring.Candidate(
        patients_indication=sum(fam_pat) if fam_pat else None,
        patients_area=sum(other_pat) if other_pat else None,
        patients_needed=q.patients_needed,
        pi_studies_indication=sum(1 for v in area_studies.values() if v[0] in family),
        pi_studies_area=sum(1 for v in area_studies.values() if v[0] not in family),
        pi_studies_phase=sum(1 for v in area_studies.values() if q.phase and v[1] == q.phase),
        pi_years_indication=max([y or 0 for iid, y in declared if iid in family] or [max([y or 0 for _, y in declared] or [0]) // 2]),
        site_public_area=len(public_area.get(sid, ())),
        history=history.get(sid, []),
        pi_active_studies=sum(1 for v in studies.values() if v[2]),
        competing_studies=len(competing.get(sid, ())),
        pi_availability=person.availability_status,
        pi_research_fte=pi_row.research_fte,
        crc_tenure_months=max((months_between(r.start_date, today) for r in main_crcs), default=None),
        has_pi_backup=any(r.role == "SUB_I" or (r.role == "PI" and r.person_id != person.id) for r in staff),
        has_crc_backup=len(crcs) > 1 or any(r.is_backup for r in crcs),
        rating_averages=averages,
    )


def _person_name(p) -> str:
    return " ".join(x for x in (p.title, p.first_name, p.last_name) if x)


def _item(site, staff, best, required_roles, gcp, person_flags, site_flags, history, competing, wanted_skills,
          staff_skills, languages, today) -> dict:
    pi_row, result, cand = best
    pi = pi_row.person
    badges = []
    pi_gcp = gcp.get(pi.id, [])
    if gcp_expiring(pi_gcp, today):
        badges.append(_badge("GCP_EXPIRING", "GCP PI-ja ističe", "warning"))
    else:
        badges.append(_badge("GCP_VALID", "GCP važi", "success"))
    roles_present = {r.role for r in staff}
    missing_roles = [r for r in required_roles if r not in roles_present]
    for r in missing_roles:
        badges.append(_badge("MISSING_ROLE", f"Nedostaje uloga: {ROLE_LABEL.get(r, r)}", "error"))
    flags = site_flags.get(site.id, []) + [f for f in person_flags.get(pi.id, []) if f.type != "DEBARMENT"]
    if flags:
        badges.append(_badge("COMPLIANCE", "Nalaz usklađenosti" + (f" ({len(flags)})" if len(flags) > 1 else ""), "error"))
    if competing.get(site.id):
        n = len(competing[site.id])
        badges.append(_badge("COMPETING", f"{n} konkurentn{'a studija' if n == 1 else 'e studije' if n < 5 else 'ih studija'}", "warning"))
    if not history.get(site.id):
        badges.append(_badge("NEW_SITE", "Nov centar", "info"))
    if pi.availability_status == "LIMITED":
        badges.append(_badge("PI_LIMITED", "PI ograničeno dostupan", "warning"))
    if availability_unconfirmed(pi.availability_updated_at, today):
        badges.append(_badge("AVAILABILITY_UNCONFIRMED", "Dostupnost nepotvrđena", "warning"))
    missing_lang = [x for x in languages if x not in {l.lower() for l in pi.languages or []}]
    if missing_lang:
        badges.append(_badge("LANGUAGE", "PI: jezik " + ", ".join(missing_lang) + " nije naveden", "warning"))
    have_skills = set().union(*(staff_skills.get(r.person_id, set()) for r in staff)) if staff else set()
    missing_skills = sorted(wanted_skills - have_skills)
    if missing_skills:
        badges.append(_badge("SKILL", "Tim nema: " + ", ".join(missing_skills), "warning"))

    order = {r: i for i, r in enumerate(ROLE_LABEL)}
    team = [{
        "role": r.role, "person_id": r.person_id, "name": _person_name(r.person), "is_backup": r.is_backup,
        "tenure_months": months_between(r.start_date, today), "gcp_valid": gcp_valid(gcp.get(r.person_id, []), today),
        "data_source": r.person.data_source,
    } for r in sorted(staff, key=lambda r: (order.get(r.role, 9), r.is_backup, r.person.last_name))]

    return {
        "site": {"id": site.id, "name": site.name, "city": site.city},
        "employer": {"id": site.employer.id, "name": site.employer.name, "kind": site.employer.kind, "city": site.employer.city},
        "pi": {
            "id": pi.id, "name": _person_name(pi), "specialty": pi.specialty, "data_source": pi.data_source,
            "studies_in_indication": cand.pi_studies_indication, "studies_in_area": cand.pi_studies_indication + cand.pi_studies_area,
            "active_studies": cand.pi_active_studies, "availability": pi.availability_status,
            "gcp_valid": True, "gcp_expiring": gcp_expiring(pi_gcp, today),
        },
        "team": team,
        "patients_per_year": cand.patients_indication,
        "score": result.total,
        "parts": [{
            "key": p.key, "label": p.label, "weight": p.weight, "score": p.score, "has_data": p.has_data,
            "points": scoring.contribution(p, result.parts), "detail": p.detail,
        } for p in result.parts],
        "missing_parts": result.missing,
        "missing_roles": missing_roles,
        "badges": badges,
    }


def _response(q, weights, items, excluded) -> dict:
    page = items[q.offset:q.offset + q.limit]
    return {
        "total": len(items), "weights": weights,
        "excluded": [{"code": k, "label": EXCLUSIONS.get(k, "Nedostaje oprema"), "count": v} for k, v in excluded.items() if v],
        "items": page,
    }
