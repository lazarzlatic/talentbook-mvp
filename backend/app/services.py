"""Query and domain helpers shared by the routers."""

from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import Integer, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .catalogs import normalize_code
from .models import Employer, Indication, InstitutionAlias, Qualification, School, Skill
from .tenancy import Principal, get_visible, stamp

EXPIRY_WARNING_DAYS = 60  # FR-04
AVAILABILITY_STALE_DAYS = 90  # FR-04


def today() -> date:
    return date.today()


def months_between(start: date, end: date | None) -> int:
    end = end or today()
    return max(0, round((end - start).days / 30.4375))


def commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as ex:
        db.rollback()
        raise HTTPException(409, "Conflict: " + str(ex.orig).split("\n")[0]) from ex


# ------------------------------------------------------------------ experience (old TalentBook)
# Total experience with overlapping jobs merged (Postgres range_agg). The person ids passed in
# were already loaded through the visibility filter, and employment inherits person visibility.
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


# ------------------------------------------------------------------ find-or-create
def _clean(name: str) -> str:
    return " ".join(name.split())


def get_or_create_employer(
    db: Session, p: Principal, employer_id: int | None, name: str | None, kind: str = "COMPANY"
) -> Employer:
    if employer_id:
        return get_visible(db, Employer, employer_id, label="Employer")
    name = _clean(name or "")
    # visible rows only (tenancy filter); shared institutions win over the CRO's own copy
    emp = db.scalars(
        select(Employer)
        .where(func.lower(Employer.name) == name.lower())
        .order_by(Employer.organization_id.is_(None).desc(), Employer.id)
    ).first()
    if emp is None:
        alias = db.scalars(select(InstitutionAlias).where(func.lower(InstitutionAlias.alias) == name.lower())).first()
        emp = alias.employer if alias else None
    if emp is None:
        emp = stamp(p, Employer(name=name, kind=kind))
        db.add(emp)
        db.flush()
    return emp


def get_or_create_school(db: Session, school_id: int | None, name: str | None) -> School:
    # shared catalog: anyone may add a new entry, only APP_ADMIN may edit existing ones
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


def resolve_indication(db: Session, indication_id: int | None, code: str | None) -> Indication:
    if indication_id:
        ind = db.get(Indication, indication_id)
    else:
        norm = normalize_code(code or "")
        ind = db.scalar(select(Indication).where(Indication.code == norm)) if norm else None
    if ind is None:
        raise HTTPException(422, f"Unknown MKB-10 indication: {indication_id or code}")
    return ind


def search_indications(db: Session, q: str | None, area_id: int | None, limit: int):
    from .textutil import fold

    stmt = select(Indication)
    if area_id:
        stmt = stmt.where(Indication.therapeutic_area_id == area_id)
    if q and q.strip():
        term = fold(q.strip())
        code = normalize_code(q) or q.strip().upper()
        stmt = stmt.where(or_(Indication.code.ilike(f"{code}%"), Indication.search_text.ilike(f"%{term}%"))).order_by(
            (Indication.code == code).desc(),
            Indication.code.ilike(f"{code}%").desc(),
            func.length(Indication.code),
            Indication.code,
        )
    else:
        stmt = stmt.order_by(Indication.code)
    return db.scalars(stmt.limit(limit)).all()


# ------------------------------------------------------------------ qualifications & availability
def qualification_status(q: Qualification, on: date | None = None) -> str:
    on = on or today()
    if q.expires_on is None:
        return "NO_EXPIRY"
    if q.expires_on < on:
        return "EXPIRED"
    if q.expires_on <= on + timedelta(days=EXPIRY_WARNING_DAYS):
        return "EXPIRING"
    return "VALID"


def gcp_valid(quals: list[Qualification], on: date | None = None) -> bool:
    """FR-04: GCP is valid only with expires_on >= today (a GCP without expiry date does not count)."""
    on = on or today()
    return any(q.type == "GCP" and q.expires_on is not None and q.expires_on >= on for q in quals)


def gcp_expiring(quals: list[Qualification], on: date | None = None) -> bool:
    on = on or today()
    valid = [q for q in quals if q.type == "GCP" and q.expires_on is not None and q.expires_on >= on]
    return bool(valid) and max(q.expires_on for q in valid) <= on + timedelta(days=EXPIRY_WARNING_DAYS)


def availability_unconfirmed(updated_at: date | None, on: date | None = None) -> bool:
    on = on or today()
    return updated_at is None or (on - updated_at).days > AVAILABILITY_STALE_DAYS
