"""People: search (old TalentBook), profile, experience, education, skills; FR-03/FR-04 parts of the profile."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import and_, desc, exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import schemas as s
from ..auth import CurrentPrincipal
from ..db import get_db
from ..models import (
    ComplianceFlag,
    Rating,
    Education,
    Employment,
    Indication,
    Person,
    PersonIndication,
    PersonSkill,
    Qualification,
    Site,
    SiteStaff,
    Skill,
    Study,
    StudyRole,
    StudySite,
)
from ..services import (
    availability_unconfirmed,
    commit,
    experience_months,
    experience_subquery,
    gcp_expiring,
    gcp_valid,
    get_or_create_employer,
    get_or_create_school,
    get_or_create_skill,
    months_between,
    qualification_status,
    resolve_indication,
    today,
)
from ..tenancy import Principal, assert_writable, get_visible, stamp

router = APIRouter(prefix="/api")
DB = Annotated[Session, Depends(get_db)]

PERSON_LOAD = (
    selectinload(Person.employments).selectinload(Employment.employer),
    selectinload(Person.educations).selectinload(Education.school),
    selectinload(Person.skills).selectinload(PersonSkill.skill),
    selectinload(Person.qualifications),
    selectinload(Person.indications).selectinload(PersonIndication.indication),
    selectinload(Person.site_roles).selectinload(SiteStaff.site).selectinload(Site.employer),
)


def _load(db: Session, person_id: int) -> Person:
    return get_visible(db, Person, person_id, *PERSON_LOAD, label="Person")


def _writable_person(db: Session, p: Principal, person_id: int) -> Person:
    person = _load(db, person_id)
    assert_writable(p, person)
    return person


def _profile(db: Session, p: Person) -> s.PersonProfile:
    from ..tenancy import get_principal
    from .studies import person_extras

    exp = experience_months(db, [p.id])
    roles = sorted(p.site_roles, key=lambda r: (r.end_date is None, r.end_date or date.max, r.start_date), reverse=True)
    return s.PersonProfile(
        **s.PersonOut.model_validate(p).model_dump(),
        employments=[
            s.EmploymentOut(
                id=e.id,
                employer=s.EmployerRef.model_validate(e.employer),
                title=e.title,
                start_date=e.start_date,
                end_date=e.end_date,
                description=e.description,
                months=months_between(e.start_date, e.end_date),
            )
            for e in sorted(p.employments, key=lambda e: (e.end_date is None, e.end_date or date.max, e.start_date), reverse=True)
        ],
        educations=[s.EducationOut.model_validate(ed) for ed in p.educations],
        skills=[
            s.PersonSkillOut(skill_id=ps.skill_id, name=ps.skill.name, category=ps.skill.category, level=ps.level, years=ps.years)
            for ps in sorted(p.skills, key=lambda x: (-x.level, x.skill.name.lower()))
        ],
        qualifications=[
            s.QualificationOut(**s.OwnedOut.model_validate(q).model_dump(), id=q.id, type=q.type, name=q.name,
                               issued_on=q.issued_on, expires_on=q.expires_on, issuer=q.issuer, status=qualification_status(q))
            for q in p.qualifications
        ],
        indications=sorted((s.PersonIndicationOut.model_validate(i) for i in p.indications), key=lambda x: x.indication.code),
        site_roles=[
            s.SiteRoleOut(
                id=r.id, site=s.SiteRef.model_validate(r.site), employer=s.EmployerRef.model_validate(r.site.employer),
                role=r.role, start_date=r.start_date, end_date=r.end_date, research_fte=r.research_fte,
                is_backup=r.is_backup, tenure_months=months_between(r.start_date, r.end_date),
            )
            for r in roles
        ],
        availability=s.AvailabilityOut(
            status=p.availability_status, max_new_studies=p.max_new_studies, updated_at=p.availability_updated_at,
            unconfirmed=availability_unconfirmed(p.availability_updated_at),
        ),
        gcp_valid=gcp_valid(p.qualifications),
        gcp_expiring=gcp_expiring(p.qualifications),
        total_experience_months=exp.get(p.id, 0),
        **person_extras(db, p.id, get_principal(db)),
    )


# ---------------------------------------------------------------- search (unchanged behavior; FR-09 comes in iteration 3)
@router.get("/people", response_model=s.SearchResult, tags=["people"])
def search_people(
    p: CurrentPrincipal,
    db: DB,
    skills: Annotated[list[str], Query(description="Skill names, repeat the param for several")] = [],
    mode: Literal["all", "any"] = "all",
    min_level: Annotated[int, Query(ge=1, le=5)] = 1,
    q: str | None = None,
    employer_id: int | None = None,
    current_only: bool = False,
    school_id: int | None = None,
    min_years: Annotated[float | None, Query(ge=0)] = None,
    location: str | None = None,
    role: Annotated[Literal["PI", "SUB_I", "CRC", "STUDY_NURSE", "PHARMACIST"] | None, Query(description="FR-09: active role at a site")] = None,
    city: Annotated[str | None, Query(description="FR-09: city of the site where the person currently works")] = None,
    therapeutic_area_id: Annotated[int | None, Query(description="FR-09: declared indication or study in this area")] = None,
    indication_id: Annotated[int | None, Query(description="FR-09: declared indication or study with this indication")] = None,
    gcp_valid: Annotated[bool | None, Query(description="FR-09: true = only people with a valid GCP certificate")] = None,
    available_only: Annotated[bool, Query(description="FR-09: only AVAILABLE or LIMITED people")] = False,
    min_tenure_months: Annotated[int | None, Query(ge=0, description="FR-09: months in the current site role (with `role`: in that role)")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    exp = experience_subquery()
    exp_days = func.coalesce(exp.c.days, 0)
    stmt = select(Person.id, exp_days.label("days")).outerjoin(exp, exp.c.person_id == Person.id)
    score = exp_days / 3650.0

    wanted: list[Skill] = []
    if skills:
        names = {n.strip().lower() for n in skills if n.strip()}
        wanted = list(db.scalars(select(Skill).where(func.lower(Skill.name).in_(names))))
        if (mode == "all" and len(wanted) < len(names)) or not wanted:
            return s.SearchResult(total=0, items=[])
        match = (
            select(PersonSkill.person_id, func.count().label("cnt"), func.sum(PersonSkill.level).label("lvl"))
            .where(PersonSkill.skill_id.in_([w.id for w in wanted]), PersonSkill.level >= min_level)
            .group_by(PersonSkill.person_id)
        )
        if mode == "all":
            match = match.having(func.count() == len(wanted))
        match = match.subquery("m")
        stmt = stmt.join(match, match.c.person_id == Person.id)
        score = score + match.c.cnt * 10 + match.c.lvl

    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                (Person.first_name + " " + Person.last_name).ilike(like),
                Person.headline.ilike(like),
                Person.specialty.ilike(like),
                Person.summary.ilike(like),
                exists().where(Employment.person_id == Person.id, Employment.title.ilike(like)),
            )
        )
    if employer_id:
        cond = [Employment.person_id == Person.id, Employment.employer_id == employer_id]
        if current_only:
            cond.append(Employment.end_date.is_(None))
        stmt = stmt.where(exists().where(and_(*cond)))
    if school_id:
        stmt = stmt.where(exists().where(Education.person_id == Person.id, Education.school_id == school_id))
    if location:
        stmt = stmt.where(Person.location.ilike(f"%{location.strip()}%"))
    if min_years is not None:
        stmt = stmt.where(exp_days >= min_years * 365.25)

    # FR-09: role search (replacements)
    today = date.today()
    if role or city or min_tenure_months is not None:
        cond = [SiteStaff.person_id == Person.id, SiteStaff.start_date <= today,
                or_(SiteStaff.end_date.is_(None), SiteStaff.end_date >= today)]
        if role:
            cond.append(SiteStaff.role == role)
        if min_tenure_months:
            cond.append(SiteStaff.start_date <= _months_ago(today, min_tenure_months))
        if city:
            cond += [Site.id == SiteStaff.site_id, Site.city.ilike(f"%{city.strip()}%")]
        stmt = stmt.where(exists().where(and_(*cond)))
        tenure = (select(func.max(today - SiteStaff.start_date)).where(*cond[:4] if role else cond[:3]).scalar_subquery())
        score = score + func.coalesce(tenure, 0) / 365.0
    if therapeutic_area_id or indication_id:
        if indication_id:
            ind_ids = select(Indication.id).where(Indication.id == indication_id)
        else:
            ind_ids = select(Indication.id).where(Indication.therapeutic_area_id == therapeutic_area_id)
        declared = exists().where(PersonIndication.person_id == Person.id, PersonIndication.indication_id.in_(ind_ids))
        on_study = exists().where(StudyRole.person_id == Person.id, StudyRole.study_site_id == StudySite.id,
                                  StudySite.study_id == Study.id, Study.indication_id.in_(ind_ids))
        stmt = stmt.where(or_(declared, on_study))
    if gcp_valid is not None:
        has_gcp = exists().where(Qualification.person_id == Person.id, Qualification.type == "GCP", Qualification.expires_on >= today)
        stmt = stmt.where(has_gcp if gcp_valid else ~has_gcp)
    if available_only:
        stmt = stmt.where(Person.availability_status.in_(["AVAILABLE", "LIMITED"]))

    stmt = stmt.add_columns(score.label("score"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(desc("score"), Person.last_name, Person.id).limit(limit).offset(offset)).all()
    ids = [r.id for r in rows]
    people = {
        x.id: x
        for x in db.scalars(
            select(Person).where(Person.id.in_(ids)).options(
                selectinload(Person.employments).selectinload(Employment.employer),
                selectinload(Person.skills).selectinload(PersonSkill.skill),
                selectinload(Person.qualifications),
                selectinload(Person.site_roles).selectinload(SiteStaff.site),
                selectinload(Person.indications).selectinload(PersonIndication.indication).selectinload(Indication.therapeutic_area),
            )
        )
    }
    wanted_ids = {w.id for w in wanted}
    items = []
    for r in rows:
        x = people[r.id]
        current = sorted((e for e in x.employments if e.end_date is None), key=lambda e: e.start_date, reverse=True)
        ranked = sorted(x.skills, key=lambda k: (-k.level, k.skill.name.lower()))
        items.append(
            s.PersonSearchItem(
                id=x.id, first_name=x.first_name, last_name=x.last_name, title=x.title, specialty=x.specialty,
                headline=x.headline, location=x.location, data_source=x.data_source, organization_id=x.organization_id,
                current_title=current[0].title if current else None,
                current_employer=current[0].employer.name if current else None,
                total_experience_months=round(r.days / 30.4375),
                matched_skills=[s.MatchedSkill(name=k.skill.name, level=k.level) for k in ranked if k.skill_id in wanted_ids],
                top_skills=[s.MatchedSkill(name=k.skill.name, level=k.level) for k in ranked[:6]],
                score=round(float(r.score), 2),
                **_role_fields(x, today),
            )
        )
    return s.SearchResult(total=total, items=items)


def _months_ago(d: date, months: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 - months, 12)
    return date(y, m + 1, min(d.day, 28))


def _role_fields(x: Person, today: date) -> dict:
    """FR-09: current site and role, areas, GCP status and availability on each result."""
    current = sorted((r for r in x.site_roles if r.start_date <= today and (r.end_date is None or r.end_date >= today)),
                     key=lambda r: r.start_date)
    areas = sorted({i.indication.therapeutic_area.name for i in x.indications if i.indication.therapeutic_area})
    return dict(
        current_roles=[s.CurrentRole(site_id=r.site_id, site_name=r.site.name, city=r.site.city, role=r.role,
                                     is_backup=r.is_backup, tenure_months=months_between(r.start_date, today)) for r in current],
        areas=areas, gcp_valid=gcp_valid(x.qualifications, today), gcp_expiring=gcp_expiring(x.qualifications, today),
        availability=x.availability_status, availability_unconfirmed=availability_unconfirmed(x.availability_updated_at, today),
    )


# ---------------------------------------------------------------- person CRUD
@router.post("/people", response_model=s.PersonProfile, status_code=201, tags=["people"])
def create_person(body: s.PersonIn, p: CurrentPrincipal, db: DB):
    person = stamp(p, Person(**body.model_dump(exclude={"organization_id"})), body.organization_id)
    db.add(person)
    commit(db)
    return _profile(db, _load(db, person.id))


@router.get("/people/{person_id}", response_model=s.PersonProfile, tags=["people"])
def get_person(person_id: int, p: CurrentPrincipal, db: DB):
    return _profile(db, _load(db, person_id))


@router.put("/people/{person_id}", response_model=s.PersonProfile, tags=["people"])
def update_person(person_id: int, body: s.PersonIn, p: CurrentPrincipal, db: DB):
    person = _writable_person(db, p, person_id)
    for k, v in body.model_dump(exclude={"organization_id"}).items():
        setattr(person, k, v)
    if p.is_app_admin and "organization_id" in body.model_fields_set:
        person.organization_id = body.organization_id
    commit(db)
    return _profile(db, _load(db, person_id))


# ---------------------------------------------------------------- NFR-06 GDPR / ZZPL
def _columns(obj) -> dict:
    return {c.key: getattr(obj, c.key) for c in obj.__mapper__.column_attrs}


@router.get("/people/{person_id}/export", tags=["people"], summary="Izvoz svih podataka o osobi (JSON, GDPR/ZZPL)")
def export_person(person_id: int, p: CurrentPrincipal, db: DB):
    """Everything stored about one person in this CRO's data: profile, career, education, skills, qualifications,
    declared indications, site roles, study roles, ratings of the person and compliance findings."""
    person = get_visible(db, Person, person_id, label="Person")
    by_person = lambda model: [_columns(x) for x in db.scalars(select(model).where(model.person_id == person_id).order_by(model.id))]  # noqa: E731
    data = {
        "exported_at": date.today(),
        "person": _columns(person),
        "employments": by_person(Employment),
        "educations": by_person(Education),
        "skills": [{**_columns(x), "skill": x.skill.name} for x in db.scalars(select(PersonSkill).where(PersonSkill.person_id == person_id))],
        "qualifications": by_person(Qualification),
        "indications": by_person(PersonIndication),
        "site_roles": by_person(SiteStaff),
        "study_roles": by_person(StudyRole),
        "ratings": by_person(Rating),
        "compliance_flags": by_person(ComplianceFlag),
    }
    name = f"osoba-{person_id}.json"
    return JSONResponse(jsonable_encoder(data), headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.delete("/people/{person_id}", status_code=204, tags=["people"],
               summary="Brisanje osobe sa svim povezanim podacima (GDPR/ZZPL)")
def delete_person(person_id: int, p: CurrentPrincipal, db: DB):
    """Deletes the person and every row about them (career, skills, qualifications, site and study roles, ratings of the
    person, compliance findings). Site-level study metrics stay: they are aggregate and name no one."""
    person = _writable_person(db, p, person_id)
    db.delete(person)
    commit(db)
    return Response(status_code=204)


# ---------------------------------------------------------------- FR-04 qualifications, availability, indications
@router.post("/people/{person_id}/qualifications", response_model=s.PersonProfile, status_code=201, tags=["people"])
def add_qualification(person_id: int, body: s.QualificationIn, p: CurrentPrincipal, db: DB):
    person = _writable_person(db, p, person_id)
    db.add(stamp(p, Qualification(person_id=person_id, **body.model_dump()), person.organization_id))
    commit(db)
    return _profile(db, _load(db, person_id))


@router.put("/people/{person_id}/qualifications/{qualification_id}", response_model=s.PersonProfile, tags=["people"])
def update_qualification(person_id: int, qualification_id: int, body: s.QualificationIn, p: CurrentPrincipal, db: DB):
    _writable_person(db, p, person_id)
    q = get_visible(db, Qualification, qualification_id, label="Qualification")
    if q.person_id != person_id:
        raise HTTPException(404, "Qualification not found")
    assert_writable(p, q)
    for k, v in body.model_dump().items():
        setattr(q, k, v)
    commit(db)
    return _profile(db, _load(db, person_id))


@router.delete("/people/{person_id}/qualifications/{qualification_id}", response_model=s.PersonProfile, tags=["people"])
def delete_qualification(person_id: int, qualification_id: int, p: CurrentPrincipal, db: DB):
    _writable_person(db, p, person_id)
    q = get_visible(db, Qualification, qualification_id, label="Qualification")
    if q.person_id != person_id:
        raise HTTPException(404, "Qualification not found")
    assert_writable(p, q)
    db.delete(q)
    commit(db)
    return _profile(db, _load(db, person_id))


@router.put("/people/{person_id}/availability", response_model=s.PersonProfile, tags=["people"])
def set_availability(person_id: int, body: s.AvailabilityIn, p: CurrentPrincipal, db: DB):
    """Saving availability also confirms it (availability_updated_at = today)."""
    person = _writable_person(db, p, person_id)
    person.availability_status = body.availability_status
    person.max_new_studies = body.max_new_studies
    person.availability_updated_at = today()
    commit(db)
    return _profile(db, _load(db, person_id))


@router.put("/people/{person_id}/indications", response_model=s.PersonProfile, tags=["people"])
def set_person_indications(person_id: int, body: list[s.PersonIndicationIn], p: CurrentPrincipal, db: DB):
    """Replaces the person's experience by indication (MKB-10)."""
    person = _writable_person(db, p, person_id)
    person.indications.clear()
    db.flush()
    seen: set[int] = set()
    for item in body:
        ind = resolve_indication(db, item.indication_id, item.code)
        if ind.id in seen:
            continue
        seen.add(ind.id)
        person.indications.append(stamp(p, PersonIndication(indication_id=ind.id, years=item.years), person.organization_id))
    commit(db)
    return _profile(db, _load(db, person_id))


# ---------------------------------------------------------------- experience / education / skills (old TalentBook)
@router.post("/people/{person_id}/employments", response_model=s.PersonProfile, status_code=201, tags=["people"])
def add_employment(person_id: int, body: s.EmploymentIn, p: CurrentPrincipal, db: DB):
    _writable_person(db, p, person_id)
    emp = get_or_create_employer(db, p, body.employer_id, body.employer_name)
    db.add(Employment(person_id=person_id, employer_id=emp.id, **body.model_dump(exclude={"employer_id", "employer_name"})))
    commit(db)
    return _profile(db, _load(db, person_id))


@router.put("/employments/{employment_id}", response_model=s.PersonProfile, tags=["people"])
def update_employment(employment_id: int, body: s.EmploymentIn, p: CurrentPrincipal, db: DB):
    e = get_visible(db, Employment, employment_id, label="Employment")
    _writable_person(db, p, e.person_id)
    e.employer_id = get_or_create_employer(db, p, body.employer_id, body.employer_name).id
    for k, v in body.model_dump(exclude={"employer_id", "employer_name"}).items():
        setattr(e, k, v)
    commit(db)
    return _profile(db, _load(db, e.person_id))


@router.delete("/employments/{employment_id}", response_model=s.PersonProfile, tags=["people"])
def delete_employment(employment_id: int, p: CurrentPrincipal, db: DB):
    e = get_visible(db, Employment, employment_id, label="Employment")
    pid = e.person_id
    _writable_person(db, p, pid)
    db.delete(e)
    commit(db)
    return _profile(db, _load(db, pid))


@router.post("/people/{person_id}/educations", response_model=s.PersonProfile, status_code=201, tags=["people"])
def add_education(person_id: int, body: s.EducationIn, p: CurrentPrincipal, db: DB):
    _writable_person(db, p, person_id)
    sch = get_or_create_school(db, body.school_id, body.school_name)
    db.add(Education(person_id=person_id, school_id=sch.id, **body.model_dump(exclude={"school_id", "school_name"})))
    commit(db)
    return _profile(db, _load(db, person_id))


@router.put("/educations/{education_id}", response_model=s.PersonProfile, tags=["people"])
def update_education(education_id: int, body: s.EducationIn, p: CurrentPrincipal, db: DB):
    ed = get_visible(db, Education, education_id, label="Education")
    _writable_person(db, p, ed.person_id)
    ed.school_id = get_or_create_school(db, body.school_id, body.school_name).id
    for k, v in body.model_dump(exclude={"school_id", "school_name"}).items():
        setattr(ed, k, v)
    commit(db)
    return _profile(db, _load(db, ed.person_id))


@router.delete("/educations/{education_id}", response_model=s.PersonProfile, tags=["people"])
def delete_education(education_id: int, p: CurrentPrincipal, db: DB):
    ed = get_visible(db, Education, education_id, label="Education")
    pid = ed.person_id
    _writable_person(db, p, pid)
    db.delete(ed)
    commit(db)
    return _profile(db, _load(db, pid))


@router.put("/people/{person_id}/skills", response_model=s.PersonProfile, tags=["people"])
def set_skills(person_id: int, body: list[s.PersonSkillIn], p: CurrentPrincipal, db: DB):
    person = _writable_person(db, p, person_id)
    new: dict[int, PersonSkill] = {}
    for item in body:
        sk = get_or_create_skill(db, item.name)
        new[sk.id] = PersonSkill(skill_id=sk.id, level=item.level, years=item.years)
    person.skills.clear()
    db.flush()
    person.skills.extend(new.values())
    commit(db)
    return _profile(db, _load(db, person_id))
