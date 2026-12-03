"""Query helpers shared by the API routes."""

from datetime import date

from fastapi import HTTPException
from sqlalchemy import Integer, func, select, text
from sqlalchemy.orm import Session

from .models import Employer, School, Skill


def months_between(start: date, end: date | None) -> int:
    end = end or date.today()
    return max(0, round((end - start).days / 30.4375))


# Total experience per person, with overlapping jobs merged (Postgres range_agg),
# so two parallel jobs in the same year count as one year, not two.
EXPERIENCE_SQL = text(
    """
    SELECT person_id, SUM(upper(r) - lower(r))::int AS days
    FROM (
        SELECT person_id,
               unnest(range_agg(daterange(start_date, COALESCE(end_date, CURRENT_DATE), '[]'))) AS r
        FROM employment
        GROUP BY person_id
    ) merged
    GROUP BY person_id
    """
).columns(person_id=Integer, days=Integer)


def experience_subquery():
    return EXPERIENCE_SQL.subquery("exp")


def experience_months(db: Session, person_ids: list[int]) -> dict[int, int]:
    if not person_ids:
        return {}
    exp = experience_subquery()
    rows = db.execute(select(exp.c.person_id, exp.c.days).where(exp.c.person_id.in_(person_ids))).all()
    return {pid: round(days / 30.4375) for pid, days in rows}


def _clean(name: str) -> str:
    return " ".join(name.split())


def get_or_create_employer(db: Session, employer_id: int | None, name: str | None) -> Employer:
    if employer_id:
        emp = db.get(Employer, employer_id)
        if not emp:
            raise HTTPException(404, "Employer not found")
        return emp
    name = _clean(name or "")
    emp = db.scalar(select(Employer).where(func.lower(Employer.name) == name.lower()))
    if not emp:
        emp = Employer(name=name)
        db.add(emp)
        db.flush()
    return emp


def get_or_create_school(db: Session, school_id: int | None, name: str | None) -> School:
    if school_id:
        sch = db.get(School, school_id)
        if not sch:
            raise HTTPException(404, "School not found")
        return sch
    name = _clean(name or "")
    sch = db.scalar(select(School).where(func.lower(School.name) == name.lower()))
    if not sch:
        sch = School(name=name)
        db.add(sch)
        db.flush()
    return sch


def get_or_create_skill(db: Session, name: str) -> Skill:
    name = _clean(name)
    sk = db.scalar(select(Skill).where(func.lower(Skill.name) == name.lower()))
    if not sk:
        sk = Skill(name=name)
        db.add(sk)
        db.flush()
    return sk
