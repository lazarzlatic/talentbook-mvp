from datetime import date
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import and_, desc, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from . import schemas as s
from .db import Base, engine, get_db, settings
from .models import Education, Employer, Employment, Person, PersonSkill, School, Skill
from .services import (
    experience_months,
    experience_subquery,
    get_or_create_employer,
    get_or_create_school,
    get_or_create_skill,
    months_between,
)

app = FastAPI(title="TalentBook API", version="0.1.0", description="Mini people/skills directory PoC")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB = Annotated[Session, Depends(get_db)]


@app.on_event("startup")
def create_schema() -> None:
    # PoC: create tables on start. Next step would be Alembic migrations.
    Base.metadata.create_all(engine)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ---------------------------------------------------------------- helpers
def _load_person(db: Session, person_id: int) -> Person:
    p = db.scalar(
        select(Person)
        .where(Person.id == person_id)
        .options(
            selectinload(Person.employments).selectinload(Employment.employer),
            selectinload(Person.educations).selectinload(Education.school),
            selectinload(Person.skills).selectinload(PersonSkill.skill),
        )
    )
    if not p:
        raise HTTPException(404, "Person not found")
    return p


def _profile(db: Session, p: Person) -> s.PersonProfile:
    exp = experience_months(db, [p.id])
    return s.PersonProfile(
        **s.PersonOut.model_validate(p).model_dump(),
        employments=[
            s.EmploymentOut(
                id=e.id,
                employer=s.EmployerOut.model_validate(e.employer),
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
        total_experience_months=exp.get(p.id, 0),
    )


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as ex:
        db.rollback()
        raise HTTPException(409, "Conflict: " + str(ex.orig).split("\n")[0]) from ex


# ---------------------------------------------------------------- people: search
@app.get("/api/people", response_model=s.SearchResult, tags=["people"])
def search_people(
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
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    exp = experience_subquery()
    exp_days = func.coalesce(exp.c.days, 0)
    stmt = select(Person.id, exp_days.label("days")).outerjoin(exp, exp.c.person_id == Person.id)
    score = exp_days / 3650.0  # tie-breaker: ~0.1 per year of experience

    wanted: list[Skill] = []
    if skills:
        names = {n.strip().lower() for n in skills if n.strip()}
        wanted = list(db.scalars(select(Skill).where(func.lower(Skill.name).in_(names))))
        if mode == "all" and len(wanted) < len(names):
            return s.SearchResult(total=0, items=[])  # an unknown skill can never be matched by everyone
        if not wanted:
            return s.SearchResult(total=0, items=[])
        match = (
            select(
                PersonSkill.person_id,
                func.count().label("cnt"),
                func.sum(PersonSkill.level).label("lvl"),
            )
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

    stmt = stmt.add_columns(score.label("score"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(desc("score"), Person.last_name, Person.id).limit(limit).offset(offset)).all()
    ids = [r.id for r in rows]

    people = {
        p.id: p
        for p in db.scalars(
            select(Person)
            .where(Person.id.in_(ids))
            .options(
                selectinload(Person.employments).selectinload(Employment.employer),
                selectinload(Person.skills).selectinload(PersonSkill.skill),
            )
        )
    }
    wanted_ids = {w.id for w in wanted}
    items = []
    for r in rows:
        p = people[r.id]
        current = sorted((e for e in p.employments if e.end_date is None), key=lambda e: e.start_date, reverse=True)
        ranked = sorted(p.skills, key=lambda x: (-x.level, x.skill.name.lower()))
        items.append(
            s.PersonSearchItem(
                id=p.id,
                first_name=p.first_name,
                last_name=p.last_name,
                headline=p.headline,
                location=p.location,
                current_title=current[0].title if current else None,
                current_employer=current[0].employer.name if current else None,
                total_experience_months=round(r.days / 30.4375),
                matched_skills=[s.MatchedSkill(name=x.skill.name, level=x.level) for x in ranked if x.skill_id in wanted_ids],
                top_skills=[s.MatchedSkill(name=x.skill.name, level=x.level) for x in ranked[:6]],
                score=round(float(r.score), 2),
            )
        )
    return s.SearchResult(total=total, items=items)


# ---------------------------------------------------------------- people: CRUD
@app.post("/api/people", response_model=s.PersonProfile, status_code=201, tags=["people"])
def create_person(body: s.PersonIn, db: DB):
    p = Person(**body.model_dump())
    db.add(p)
    _commit(db)
    return _profile(db, _load_person(db, p.id))


@app.get("/api/people/{person_id}", response_model=s.PersonProfile, tags=["people"])
def get_person(person_id: int, db: DB):
    return _profile(db, _load_person(db, person_id))


@app.put("/api/people/{person_id}", response_model=s.PersonProfile, tags=["people"])
def update_person(person_id: int, body: s.PersonIn, db: DB):
    p = _load_person(db, person_id)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    _commit(db)
    return _profile(db, _load_person(db, person_id))


@app.delete("/api/people/{person_id}", status_code=204, tags=["people"])
def delete_person(person_id: int, db: DB):
    p = db.get(Person, person_id)
    if not p:
        raise HTTPException(404, "Person not found")
    db.delete(p)
    _commit(db)
    return Response(status_code=204)


# ---------------------------------------------------------------- experience
@app.post("/api/people/{person_id}/employments", response_model=s.PersonProfile, status_code=201, tags=["profile"])
def add_employment(person_id: int, body: s.EmploymentIn, db: DB):
    _load_person(db, person_id)
    emp = get_or_create_employer(db, body.employer_id, body.employer_name)
    db.add(Employment(person_id=person_id, employer_id=emp.id, **body.model_dump(exclude={"employer_id", "employer_name"})))
    _commit(db)
    return _profile(db, _load_person(db, person_id))


@app.put("/api/employments/{employment_id}", response_model=s.PersonProfile, tags=["profile"])
def update_employment(employment_id: int, body: s.EmploymentIn, db: DB):
    e = db.get(Employment, employment_id)
    if not e:
        raise HTTPException(404, "Employment not found")
    e.employer_id = get_or_create_employer(db, body.employer_id, body.employer_name).id
    for k, v in body.model_dump(exclude={"employer_id", "employer_name"}).items():
        setattr(e, k, v)
    _commit(db)
    return _profile(db, _load_person(db, e.person_id))


@app.delete("/api/employments/{employment_id}", response_model=s.PersonProfile, tags=["profile"])
def delete_employment(employment_id: int, db: DB):
    e = db.get(Employment, employment_id)
    if not e:
        raise HTTPException(404, "Employment not found")
    pid = e.person_id
    db.delete(e)
    _commit(db)
    return _profile(db, _load_person(db, pid))


# ---------------------------------------------------------------- education
@app.post("/api/people/{person_id}/educations", response_model=s.PersonProfile, status_code=201, tags=["profile"])
def add_education(person_id: int, body: s.EducationIn, db: DB):
    _load_person(db, person_id)
    sch = get_or_create_school(db, body.school_id, body.school_name)
    db.add(Education(person_id=person_id, school_id=sch.id, **body.model_dump(exclude={"school_id", "school_name"})))
    _commit(db)
    return _profile(db, _load_person(db, person_id))


@app.put("/api/educations/{education_id}", response_model=s.PersonProfile, tags=["profile"])
def update_education(education_id: int, body: s.EducationIn, db: DB):
    ed = db.get(Education, education_id)
    if not ed:
        raise HTTPException(404, "Education not found")
    ed.school_id = get_or_create_school(db, body.school_id, body.school_name).id
    for k, v in body.model_dump(exclude={"school_id", "school_name"}).items():
        setattr(ed, k, v)
    _commit(db)
    return _profile(db, _load_person(db, ed.person_id))


@app.delete("/api/educations/{education_id}", response_model=s.PersonProfile, tags=["profile"])
def delete_education(education_id: int, db: DB):
    ed = db.get(Education, education_id)
    if not ed:
        raise HTTPException(404, "Education not found")
    pid = ed.person_id
    db.delete(ed)
    _commit(db)
    return _profile(db, _load_person(db, pid))


# ---------------------------------------------------------------- person skills
@app.put("/api/people/{person_id}/skills", response_model=s.PersonProfile, tags=["profile"])
def set_skills(person_id: int, body: list[s.PersonSkillIn], db: DB):
    """Replaces the person's whole skill set (simplest contract for a chip editor)."""
    p = _load_person(db, person_id)
    new: dict[int, PersonSkill] = {}
    for item in body:
        sk = get_or_create_skill(db, item.name)
        new[sk.id] = PersonSkill(skill_id=sk.id, level=item.level, years=item.years)
    p.skills.clear()
    db.flush()
    p.skills.extend(new.values())
    _commit(db)
    return _profile(db, _load_person(db, person_id))


# ---------------------------------------------------------------- employers
@app.get("/api/employers", response_model=list[s.EmployerListItem], tags=["employers"])
def list_employers(db: DB, q: str | None = None):
    people = func.count(func.distinct(Employment.person_id))
    current = func.count(func.distinct(Employment.person_id)).filter(Employment.end_date.is_(None))
    stmt = (
        select(Employer, people.label("people_count"), current.label("current_count"))
        .outerjoin(Employment)
        .group_by(Employer.id)
        .order_by(desc("people_count"), Employer.name)
    )
    if q:
        stmt = stmt.where(Employer.name.ilike(f"%{q}%"))
    return [
        s.EmployerListItem(**s.EmployerOut.model_validate(e).model_dump(), people_count=pc, current_count=cc)
        for e, pc, cc in db.execute(stmt).all()
    ]


@app.post("/api/employers", response_model=s.EmployerOut, status_code=201, tags=["employers"])
def create_employer(body: s.EmployerIn, db: DB):
    e = Employer(**body.model_dump())
    db.add(e)
    _commit(db)
    return e


@app.get("/api/employers/{employer_id}", response_model=s.EmployerDetail, tags=["employers"])
def get_employer(employer_id: int, db: DB):
    e = db.get(Employer, employer_id)
    if not e:
        raise HTTPException(404, "Employer not found")
    rows = db.scalars(
        select(Employment)
        .where(Employment.employer_id == employer_id)
        .options(selectinload(Employment.person))
        .order_by(Employment.end_date.desc().nullsfirst(), Employment.start_date.desc())
    )
    return s.EmployerDetail(
        **s.EmployerOut.model_validate(e).model_dump(),
        people=[
            s.EmployerAlumnus(
                person_id=r.person_id,
                name=f"{r.person.first_name} {r.person.last_name}",
                title=r.title,
                start_date=r.start_date,
                end_date=r.end_date,
                months=months_between(r.start_date, r.end_date),
            )
            for r in rows
        ],
    )


@app.put("/api/employers/{employer_id}", response_model=s.EmployerOut, tags=["employers"])
def update_employer(employer_id: int, body: s.EmployerIn, db: DB):
    e = db.get(Employer, employer_id)
    if not e:
        raise HTTPException(404, "Employer not found")
    for k, v in body.model_dump().items():
        setattr(e, k, v)
    _commit(db)
    return e


# ---------------------------------------------------------------- schools & skills
@app.get("/api/schools", response_model=list[s.SchoolOut], tags=["reference"])
def list_schools(db: DB):
    return db.scalars(select(School).order_by(School.name)).all()


@app.post("/api/schools", response_model=s.SchoolOut, status_code=201, tags=["reference"])
def create_school(body: s.SchoolIn, db: DB):
    sch = School(**body.model_dump())
    db.add(sch)
    _commit(db)
    return sch


@app.get("/api/skills", response_model=list[s.SkillListItem], tags=["reference"])
def list_skills(db: DB):
    cnt = func.count(PersonSkill.person_id)
    rows = db.execute(
        select(Skill, cnt.label("c")).outerjoin(PersonSkill).group_by(Skill.id).order_by(desc("c"), Skill.name)
    ).all()
    return [s.SkillListItem(**s.SkillOut.model_validate(sk).model_dump(), people_count=c) for sk, c in rows]


@app.post("/api/skills", response_model=s.SkillOut, status_code=201, tags=["reference"])
def create_skill(body: s.SkillIn, db: DB):
    sk = Skill(**body.model_dump())
    db.add(sk)
    _commit(db)
    return sk
