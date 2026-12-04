"""FR-05 studies and sites on studies, FR-06 ratings, FR-07 compliance flags, FR-14 unmapped indications."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import schemas as s
from ..auth import AppAdmin, CurrentPrincipal
from ..db import get_db
from ..models import ComplianceFlag, Indication, Person, Rating, Site, Study, StudyRole, StudySite, StudySiteRevision
from ..services import commit, resolve_indication
from ..studies import METRICS, MILESTONES, can_see_confidential, current_ratings, derived_metrics, is_active_flag, summarize, validate_study_site
from ..tenancy import Principal, assert_writable, get_visible, stamp

router = APIRouter(prefix="/api")
DB = Annotated[Session, Depends(get_db)]

STUDY_LOAD = (selectinload(Study.indication).selectinload(Indication.therapeutic_area),)


# ------------------------------------------------------------------ builders (shared with sites/people routers)
def study_out(st: Study, p: Principal) -> dict:
    masked = not can_see_confidential(st, p.user_id)
    area = st.indication.therapeutic_area if st.indication else None
    year = (st.start_date or st.submitted_on or st.created_at).year if (st.start_date or st.submitted_on or st.created_at) else None
    out = dict(
        id=st.id, organization_id=st.organization_id, data_source=st.data_source, title=st.title,
        protocol_code=st.protocol_code, public_id=st.public_id, sponsor_name=st.sponsor_name, cro_name=st.cro_name,
        phase=st.phase, phase_label=st.phase_label or st.phase,
        indication=s.IndicationOut.model_validate(st.indication) if st.indication else None,
        therapeutic_area=s.AreaRef.model_validate(area) if area else None, conditions=st.conditions or [],
        public_status=st.public_status, submitted_on=st.submitted_on, start_date=st.start_date, end_date=st.end_date,
        year=year, is_confidential=st.is_confidential, masked=masked, source_ref=st.source_ref,
    )
    if masked:  # confidential: only area, phase and year
        out.update(title="Poverljiva studija", protocol_code=None, public_id=None, sponsor_name=None, cro_name=None,
                   indication=None, conditions=[], submitted_on=None, start_date=None, end_date=None, source_ref=None)
    return out


def study_site_summary(ss: StudySite) -> dict:
    return dict(
        id=ss.id, organization_id=ss.organization_id, data_source=ss.data_source, status=ss.status,
        site=s.SiteRef.model_validate(ss.site), employer=s.EmployerRef.model_validate(ss.site.employer),
        selected_on=ss.selected_on, activated_on=ss.activated_on, first_patient_on=ss.first_patient_on,
        target_enrollment=ss.target_enrollment, randomized=ss.randomized, derived=s.Derived(**derived_metrics(ss)),
    )


def rating_out(r: Rating, replaced: set[int]) -> s.RatingOut:
    return s.RatingOut.model_validate(r, from_attributes=True).model_copy(update={"replaced": r.id in replaced})


def ratings_out(ratings: list[Rating]) -> s.RatingsOut:
    replaced = {r.replaces_id for r in ratings if r.replaces_id}
    return s.RatingsOut(
        summary=[s.DimensionSummaryOut(**vars(d)) for d in summarize(ratings)],
        items=[rating_out(r, replaced) for r in sorted(ratings, key=lambda r: r.id, reverse=True)],
    )


def compliance_out(f: ComplianceFlag) -> s.ComplianceOut:
    return s.ComplianceOut.model_validate(f, from_attributes=True).model_copy(update={"active": is_active_flag(f)})


def _load_study_site(db: Session, ss_id: int) -> StudySite:
    return get_visible(
        db, StudySite, ss_id,
        selectinload(StudySite.study).selectinload(Study.indication).selectinload(Indication.therapeutic_area),
        selectinload(StudySite.site).selectinload(Site.employer),
        selectinload(StudySite.roles).selectinload(StudyRole.person),
        selectinload(StudySite.ratings),
        label="Study site",
    )


def _study_site_out(ss: StudySite, p: Principal) -> s.StudySiteOut:
    return s.StudySiteOut(
        **study_site_summary(ss), study=s.StudyOut(**study_out(ss.study, p)),
        feasibility_sent_on=ss.feasibility_sent_on, feasibility_returned_on=ss.feasibility_returned_on,
        last_patient_on=ss.last_patient_on, closed_on=ss.closed_on, screened=ss.screened, screen_failed=ss.screen_failed,
        discontinued=ss.discontinued, major_deviations=ss.major_deviations, avg_query_response_days=ss.avg_query_response_days,
        roles=[s.StudyRoleOut(**s.OwnedOut.model_validate(r).model_dump(), id=r.id, person=s.PersonRef.model_validate(r.person),
                              role=r.role, start_date=r.start_date, end_date=r.end_date) for r in ss.roles],
        ratings=ratings_out(ss.ratings), is_public=ss.organization_id is None and ss.data_source.startswith("PUBLIC"),
    )


# ------------------------------------------------------------------ studies
@router.get("/studies", response_model=s.StudyList, tags=["studies"])
def list_studies(
    p: CurrentPrincipal,
    db: DB,
    q: Annotated[str | None, Query(description="Title, protocol, NCT / ALIMS number, sponsor")] = None,
    indication_id: int | None = None,
    area_id: int | None = None,
    phase: Literal["I", "II", "III", "IV"] | None = None,
    source: Annotated[Literal["public", "own"] | None, Query(description="public = ALIMS + ClinicalTrials.gov; own = CRO + DEMO")] = None,
    site_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    stmt = select(Study)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Study.title.ilike(like), Study.protocol_code.ilike(like), Study.public_id.ilike(like), Study.sponsor_name.ilike(like)),
            or_(Study.is_confidential.is_(False), Study.created_by == p.user_id),  # never reveal a confidential title by search
        )
    if indication_id:
        stmt = stmt.where(Study.indication_id == indication_id)
    if area_id:
        stmt = stmt.join(Indication, Indication.id == Study.indication_id).where(Indication.therapeutic_area_id == area_id)
    if phase:
        stmt = stmt.where(Study.phase == phase)
    if source == "public":
        stmt = stmt.where(Study.data_source.in_(["PUBLIC_ALIMS", "PUBLIC_CTGOV"]))
    elif source == "own":
        stmt = stmt.where(Study.organization_id.is_not(None))
    if site_id:
        stmt = stmt.where(Study.id.in_(select(StudySite.study_id).where(StudySite.site_id == site_id)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    studies = db.scalars(
        stmt.options(*STUDY_LOAD).order_by(Study.organization_id.is_(None), func.coalesce(Study.start_date, Study.submitted_on).desc().nullslast(), Study.id.desc())
        .limit(limit).offset(offset)
    ).all()
    counts = dict(db.execute(
        select(StudySite.study_id, func.count()).where(StudySite.study_id.in_([x.id for x in studies])).group_by(StudySite.study_id)
    ).all())
    return s.StudyList(total=total, items=[s.StudyListItem(**study_out(x, p), site_count=counts.get(x.id, 0)) for x in studies])


def _study_values(db: Session, body: s.StudyIn) -> dict:
    values = body.model_dump(exclude={"organization_id", "indication_code"})
    if body.indication_code or body.indication_id:
        values["indication_id"] = resolve_indication(db, body.indication_id, body.indication_code).id
    values["phase_label"] = body.phase
    return values


@router.post("/studies", response_model=s.StudyDetail, status_code=201, tags=["studies"])
def create_study(body: s.StudyIn, p: CurrentPrincipal, db: DB):
    st = stamp(p, Study(**_study_values(db, body)), body.organization_id)
    db.add(st)
    commit(db)
    return get_study(st.id, p, db)


@router.get("/studies/{study_id}", response_model=s.StudyDetail, tags=["studies"])
def get_study(study_id: int, p: CurrentPrincipal, db: DB):
    st = get_visible(db, Study, study_id, *STUDY_LOAD, label="Study")
    rows = db.scalars(
        select(StudySite).where(StudySite.study_id == study_id)
        .options(selectinload(StudySite.site).selectinload(Site.employer)).order_by(StudySite.id)
    ).all()
    return s.StudyDetail(**study_out(st, p), sites=[s.StudySiteSummary(**study_site_summary(x)) for x in rows])


@router.put("/studies/{study_id}", response_model=s.StudyDetail, tags=["studies"])
def update_study(study_id: int, body: s.StudyIn, p: CurrentPrincipal, db: DB):
    st = get_visible(db, Study, study_id, label="Study")
    assert_writable(p, st)
    if not can_see_confidential(st, p.user_id) and not p.is_app_admin:
        raise HTTPException(403, "Only the user who entered a confidential study can change it")
    for k, v in _study_values(db, body).items():
        setattr(st, k, v)
    commit(db)
    return get_study(study_id, p, db)


@router.put("/studies/{study_id}/indication", response_model=s.StudyDetail, tags=["studies"])
def map_indication(study_id: int, body: s.PersonIndicationIn, p: AppAdmin, db: DB):
    """FR-14: manual mapping of a public study to MKB-10 (APP_ADMIN). Body: {indication_id} or {code}."""
    st = get_visible(db, Study, study_id, label="Study")
    st.indication_id = resolve_indication(db, body.indication_id, body.code).id
    commit(db)
    return get_study(study_id, p, db)


@router.get("/admin/unmapped-studies", response_model=list[s.UnmappedStudy], tags=["studies"])
def unmapped_studies(_: AppAdmin, db: DB, limit: Annotated[int, Query(ge=1, le=500)] = 100, offset: int = 0):
    rows = db.scalars(
        select(Study).where(Study.indication_id.is_(None), Study.organization_id.is_(None)).order_by(Study.id).limit(limit).offset(offset)
    )
    return [s.UnmappedStudy(id=x.id, public_id=x.public_id, title=x.title, conditions=x.conditions or [], data_source=x.data_source) for x in rows]


# ------------------------------------------------------------------ sites on studies
@router.post("/studies/{study_id}/sites", response_model=s.StudySiteOut, status_code=201, tags=["studies"])
def add_study_site(study_id: int, body: s.StudySiteIn, p: CurrentPrincipal, db: DB):
    get_visible(db, Study, study_id, label="Study")
    if not body.site_id:
        raise HTTPException(422, "site_id is required")
    get_visible(db, Site, body.site_id, label="Site")
    values = body.model_dump()
    validate_study_site(values)
    ss = stamp(p, StudySite(study_id=study_id, **values))
    db.add(ss)
    commit(db)
    return _study_site_out(_load_study_site(db, ss.id), p)


@router.get("/study-sites/{ss_id}", response_model=s.StudySiteOut, tags=["studies"])
def get_study_site(ss_id: int, p: CurrentPrincipal, db: DB):
    return _study_site_out(_load_study_site(db, ss_id), p)


@router.put("/study-sites/{ss_id}", response_model=s.StudySiteOut, tags=["studies"])
def update_study_site(ss_id: int, body: s.StudySiteIn, p: CurrentPrincipal, db: DB):
    """Milestones must be chronological and the status change allowed (422). Every change is kept in
    study_site_revision (who, when, old and new values)."""
    ss = _load_study_site(db, ss_id)
    assert_writable(p, ss)
    values = body.model_dump(exclude={"site_id"})
    validate_study_site(values, old_status=ss.status)
    fields = ["status", *MILESTONES, *METRICS]
    old = {k: getattr(ss, k) for k in fields}
    changed = {k for k in fields if old[k] != values[k]}
    if changed:
        db.add(stamp(p, StudySiteRevision(
            study_site_id=ss.id, old_values={k: _json(old[k]) for k in changed}, new_values={k: _json(values[k]) for k in changed},
        ), ss.organization_id))
        for k in changed:
            setattr(ss, k, values[k])
    commit(db)
    return _study_site_out(_load_study_site(db, ss_id), p)


def _json(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


@router.get("/study-sites/{ss_id}/revisions", tags=["studies"])
def study_site_revisions(ss_id: int, p: CurrentPrincipal, db: DB):
    _load_study_site(db, ss_id)
    rows = db.scalars(select(StudySiteRevision).where(StudySiteRevision.study_site_id == ss_id).order_by(StudySiteRevision.id))
    return [{"id": r.id, "created_by": r.created_by, "created_at": r.created_at, "old": r.old_values, "new": r.new_values} for r in rows]


@router.post("/study-sites/{ss_id}/roles", response_model=s.StudySiteOut, status_code=201, tags=["studies"])
def add_study_role(ss_id: int, body: s.StudyRoleIn, p: CurrentPrincipal, db: DB):
    _load_study_site(db, ss_id)
    person = get_visible(db, Person, body.person_id, label="Person")
    if body.start_date and body.end_date and body.end_date < body.start_date:
        raise HTTPException(422, "end_date must be on or after start_date")
    db.add(stamp(p, StudyRole(study_site_id=ss_id, **body.model_dump()), person.organization_id))
    commit(db)
    return _study_site_out(_load_study_site(db, ss_id), p)


# ------------------------------------------------------------------ ratings (FR-06)
@router.post("/study-sites/{ss_id}/ratings", response_model=s.RatingOut, status_code=201, tags=["ratings"])
def add_rating(ss_id: int, body: s.RatingIn, p: CurrentPrincipal, db: DB):
    """Ratings are never changed or deleted. To correct one, post a new rating with replaces_id."""
    ss = _load_study_site(db, ss_id)
    if ss.organization_id is None:
        raise HTTPException(422, "Public study records have no ratings")
    if body.person_id and not any(r.person_id == body.person_id for r in ss.roles):
        raise HTTPException(422, "The person has no role on this study site")
    if body.replaces_id:
        old = next((r for r in ss.ratings if r.id == body.replaces_id), None)
        if old is None or old.dimension != body.dimension or old.person_id != body.person_id:
            raise HTTPException(422, "replaces_id must be a rating of the same study site, person and dimension")
        if any(r.replaces_id == old.id for r in ss.ratings):
            raise HTTPException(422, "That rating was already corrected")
    r = stamp(p, Rating(study_site_id=ss_id, **body.model_dump()))
    db.add(r)
    commit(db)
    return rating_out(r, set())


@router.get("/people/{person_id}/ratings", response_model=s.RatingsOut, tags=["ratings"])
def person_ratings(person_id: int, p: CurrentPrincipal, db: DB):
    get_visible(db, Person, person_id, label="Person")
    return ratings_out(list(db.scalars(select(Rating).where(Rating.person_id == person_id))))


@router.get("/sites/{site_id}/ratings", response_model=s.RatingsOut, tags=["ratings"])
def site_ratings(site_id: int, p: CurrentPrincipal, db: DB):
    get_visible(db, Site, site_id, label="Site")
    rows = db.scalars(select(Rating).join(StudySite).where(StudySite.site_id == site_id, Rating.person_id.is_(None)))
    return ratings_out(list(rows))


# ------------------------------------------------------------------ compliance (FR-07)
@router.get("/compliance-flags", response_model=list[s.ComplianceOut], tags=["compliance"])
def list_flags(p: CurrentPrincipal, db: DB, site_id: int | None = None, person_id: int | None = None):
    stmt = select(ComplianceFlag).order_by(ComplianceFlag.found_on.desc())
    if site_id:
        stmt = stmt.where(ComplianceFlag.site_id == site_id)
    if person_id:
        stmt = stmt.where(ComplianceFlag.person_id == person_id)
    return [compliance_out(f) for f in db.scalars(stmt)]


@router.post("/compliance-flags", response_model=s.ComplianceOut, status_code=201, tags=["compliance"])
def create_flag(body: s.ComplianceIn, p: CurrentPrincipal, db: DB):
    if body.site_id:
        get_visible(db, Site, body.site_id, label="Site")
    if body.person_id:
        get_visible(db, Person, body.person_id, label="Person")
    f = stamp(p, ComplianceFlag(**body.model_dump()))
    db.add(f)
    commit(db)
    return compliance_out(f)


@router.put("/compliance-flags/{flag_id}", response_model=s.ComplianceOut, tags=["compliance"])
def update_flag(flag_id: int, body: s.ComplianceIn, p: CurrentPrincipal, db: DB):
    f = get_visible(db, ComplianceFlag, flag_id, label="Compliance flag")
    assert_writable(p, f)
    for k, v in body.model_dump().items():
        setattr(f, k, v)
    commit(db)
    return compliance_out(f)


# ------------------------------------------------------------------ used by the site and person profiles
def site_extras(db: Session, site_id: int, p: Principal) -> dict:
    rows = db.scalars(
        select(StudySite).where(StudySite.site_id == site_id)
        .options(selectinload(StudySite.study).selectinload(Study.indication).selectinload(Indication.therapeutic_area),
                 selectinload(StudySite.site).selectinload(Site.employer))
    ).all()
    rows = sorted(rows, key=lambda x: (x.organization_id is None, -(x.study.start_date or x.study.submitted_on or x.study.created_at.date()).toordinal()))
    exp: dict[str | None, list[int]] = {}
    for x in rows:
        area = x.study.indication.therapeutic_area.name if x.study.indication and x.study.indication.therapeutic_area else None
        c = exp.setdefault(area, [0, 0])
        c[0 if x.organization_id is None else 1] += 1
    flags = db.scalars(select(ComplianceFlag).where(ComplianceFlag.site_id == site_id).order_by(ComplianceFlag.found_on.desc())).all()
    ratings = db.scalars(select(Rating).join(StudySite).where(StudySite.site_id == site_id, Rating.person_id.is_(None))).all()
    return dict(
        studies=[s.SiteStudyRow(**study_site_summary(x), study=s.StudyOut(**study_out(x.study, p))) for x in rows],
        experience=sorted((s.AreaExperience(area=a, public_studies=c[0], own_studies=c[1]) for a, c in exp.items()),
                          key=lambda e: -(e.public_studies + e.own_studies)),
        compliance=[compliance_out(f) for f in flags],
        ratings=[s.DimensionSummaryOut(**vars(d)) for d in summarize(list(ratings))],
    )


def person_extras(db: Session, person_id: int, p: Principal) -> dict:
    from ..studies import ACTIVE, is_debarred

    roles = db.scalars(
        select(StudyRole).where(StudyRole.person_id == person_id).options(
            selectinload(StudyRole.study_site).selectinload(StudySite.study).selectinload(Study.indication).selectinload(Indication.therapeutic_area),
            selectinload(StudyRole.study_site).selectinload(StudySite.site),
        )
    ).all()
    flags = db.scalars(select(ComplianceFlag).where(ComplianceFlag.person_id == person_id).order_by(ComplianceFlag.found_on.desc())).all()
    ratings = db.scalars(select(Rating).where(Rating.person_id == person_id)).all()
    return dict(
        studies=[s.StudyParticipation(id=r.id, role=r.role, start_date=r.start_date, end_date=r.end_date, study_site_id=r.study_site_id,
                                      status=r.study_site.status, study=s.StudyOut(**study_out(r.study_site.study, p)),
                                      site=s.SiteRef.model_validate(r.study_site.site))
                 for r in sorted(roles, key=lambda r: r.start_date or r.study_site.study.created_at.date(), reverse=True)],
        active_studies=len({r.study_site_id for r in roles if r.study_site.status in ACTIVE and r.end_date is None}),
        compliance=[compliance_out(f) for f in flags],
        ratings=[s.DimensionSummaryOut(**vars(d)) for d in summarize(list(ratings))],
        debarred=is_debarred(list(flags)),
    )


__all__ = ["router", "site_extras", "person_extras", "current_ratings"]
