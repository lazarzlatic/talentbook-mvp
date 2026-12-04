"""FR-02 institutions and sites, FR-03 site staff."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from .. import enums as E
from .. import schemas as s
from ..auth import CurrentPrincipal
from ..db import get_db
from ..models import Employer, Employment, Person, Site, SiteIndication, SiteStaff
from ..services import commit, gcp_valid, get_or_create_employer, months_between, resolve_indication
from ..tenancy import Principal, assert_writable, get_visible, owner_for_new_row, stamp

router = APIRouter(prefix="/api")
DB = Annotated[Session, Depends(get_db)]


# ------------------------------------------------------------------ employers / institutions
@router.get("/employers", response_model=list[s.EmployerListItem], tags=["institutions"])
def list_employers(p: CurrentPrincipal, db: DB, q: str | None = None, kind: str | None = None):
    people = func.count(func.distinct(Employment.person_id))
    current = func.count(func.distinct(Employment.person_id)).filter(Employment.end_date.is_(None))
    stmt = select(Employer, people, current).outerjoin(Employment).group_by(Employer.id).order_by(Employer.name)
    if q:
        stmt = stmt.where(Employer.name.ilike(f"%{q}%"))
    if kind:
        stmt = stmt.where(Employer.kind == kind)
    rows = db.execute(stmt).all()
    site_counts = dict(db.execute(select(Site.employer_id, func.count()).group_by(Site.employer_id)).all())
    return [
        s.EmployerListItem(
            **s.EmployerOut.model_validate(e).model_dump(), people_count=pc, current_count=cc, site_count=site_counts.get(e.id, 0)
        )
        for e, pc, cc in rows
    ]


@router.post("/employers", response_model=s.EmployerOut, status_code=201, tags=["institutions"])
def create_employer(body: s.EmployerIn, p: CurrentPrincipal, db: DB):
    e = stamp(p, Employer(**body.model_dump(exclude={"organization_id"})), body.organization_id)
    db.add(e)
    commit(db)
    return e


@router.get("/employers/{employer_id}", response_model=s.EmployerDetail, tags=["institutions"])
def get_employer(employer_id: int, p: CurrentPrincipal, db: DB):
    e = get_visible(db, Employer, employer_id, label="Employer")
    rows = db.scalars(
        select(Employment)
        .where(Employment.employer_id == employer_id)
        .options(selectinload(Employment.person))
        .order_by(Employment.end_date.desc().nullsfirst(), Employment.start_date.desc())
    ).all()
    sites = db.scalars(select(Site).where(Site.employer_id == employer_id).order_by(Site.name)).all()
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
        sites=[s.SiteRef.model_validate(x) for x in sites],
    )


@router.put("/employers/{employer_id}", response_model=s.EmployerOut, tags=["institutions"])
def update_employer(employer_id: int, body: s.EmployerIn, p: CurrentPrincipal, db: DB):
    e = get_visible(db, Employer, employer_id, label="Employer")
    assert_writable(p, e)
    for k, v in body.model_dump(exclude={"organization_id"}).items():
        setattr(e, k, v)
    if p.is_app_admin and "organization_id" in body.model_fields_set:
        e.organization_id = body.organization_id  # APP_ADMIN may change the owner
    commit(db)
    return e


# ------------------------------------------------------------------ sites
SITE_LOAD = (
    selectinload(Site.employer),
    selectinload(Site.indications).selectinload(SiteIndication.indication),
    selectinload(Site.staff).selectinload(SiteStaff.person).selectinload(Person.qualifications),
)


def _staff_out(st: SiteStaff, all_staff: list[SiteStaff]) -> s.StaffOut:
    active = st.end_date is None
    backup = active and any(o.id != st.id and o.role == st.role and o.end_date is None for o in all_staff)
    return s.StaffOut(
        id=st.id,
        site_id=st.site_id,
        organization_id=st.organization_id,
        data_source=st.data_source,
        person=s.PersonRef.model_validate(st.person),
        role=st.role,
        start_date=st.start_date,
        end_date=st.end_date,
        research_fte=st.research_fte,
        is_backup=st.is_backup,
        tenure_months=months_between(st.start_date, st.end_date),
        has_backup=backup,
        gcp_valid=gcp_valid(st.person.qualifications),
    )


ROLE_ORDER = {r: i for i, r in enumerate(E.STAFF_ROLE)}


def _site_profile(site: Site) -> s.SiteProfile:
    from sqlalchemy.orm import object_session

    from ..tenancy import get_principal
    from .studies import site_extras

    db = object_session(site)
    staff = sorted(site.staff, key=lambda x: (ROLE_ORDER[x.role], x.is_backup, x.start_date))
    current = [x for x in staff if x.end_date is None]
    past = sorted((x for x in staff if x.end_date is not None), key=lambda x: x.end_date, reverse=True)
    return s.SiteProfile(
        **s.SiteOut.model_validate(site).model_dump(),
        indications=sorted(
            (s.SiteIndicationOut.model_validate(i) for i in site.indications), key=lambda x: x.indication.code
        ),
        staff_current=[_staff_out(x, staff) for x in current],
        staff_past=[_staff_out(x, staff) for x in past],
        missing_roles=[r for r in E.STAFF_ROLE if not any(x.role == r for x in current)],
        **site_extras(db, site.id, get_principal(db)),
    )


def _load_site(db: Session, site_id: int) -> Site:
    return get_visible(db, Site, site_id, *SITE_LOAD, label="Site")


def _institution(db: Session, p: Principal, body: s.SiteIn) -> Employer:
    emp = get_or_create_employer(db, p, body.employer_id, body.employer_name, kind="HEALTHCARE_INSTITUTION")
    if emp.kind != "HEALTHCARE_INSTITUTION":
        raise HTTPException(422, "A site must belong to a healthcare institution (employer.kind = HEALTHCARE_INSTITUTION)")
    return emp


@router.get("/sites", response_model=list[s.SiteListItem], tags=["sites"])
def list_sites(
    p: CurrentPrincipal,
    db: DB,
    q: Annotated[str | None, Query(description="Part of the site or institution name")] = None,
    city: str | None = None,
    employer_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
):
    stmt = select(Site).join(Site.employer).options(
        selectinload(Site.employer), selectinload(Site.staff), selectinload(Site.indications)
    )
    if q:
        stmt = stmt.where(or_(Site.name.ilike(f"%{q}%"), Employer.name.ilike(f"%{q}%")))
    if city:
        stmt = stmt.where(Site.city.ilike(f"%{city}%"))
    if employer_id:
        stmt = stmt.where(Site.employer_id == employer_id)
    sites = db.scalars(stmt.order_by(Site.city, Employer.name, Site.name).limit(limit)).all()
    out = []
    for site in sites:
        current = [x for x in site.staff if x.end_date is None]
        out.append(
            s.SiteListItem(
                **s.SiteOut.model_validate(site).model_dump(),
                current_staff=len({x.person_id for x in current}),
                roles_present=[r for r in E.STAFF_ROLE if any(x.role == r for x in current)],
                indication_count=len(site.indications),
            )
        )
    return out


@router.post("/sites", response_model=s.SiteProfile, status_code=201, tags=["sites"])
def create_site(body: s.SiteIn, p: CurrentPrincipal, db: DB):
    emp = _institution(db, p, body)
    site = stamp(p, Site(employer_id=emp.id, **body.model_dump(exclude={"employer_id", "employer_name", "organization_id"})), body.organization_id)
    site.city = site.city or emp.city
    db.add(site)
    commit(db)
    return _site_profile(_load_site(db, site.id))


@router.get("/sites/{site_id}", response_model=s.SiteProfile, tags=["sites"])
def get_site(site_id: int, p: CurrentPrincipal, db: DB):
    return _site_profile(_load_site(db, site_id))


@router.put("/sites/{site_id}", response_model=s.SiteProfile, tags=["sites"])
def update_site(site_id: int, body: s.SiteIn, p: CurrentPrincipal, db: DB):
    site = _load_site(db, site_id)
    assert_writable(p, site)
    site.employer_id = _institution(db, p, body).id
    for k, v in body.model_dump(exclude={"employer_id", "employer_name", "organization_id"}).items():
        setattr(site, k, v)
    if p.is_app_admin and "organization_id" in body.model_fields_set:
        site.organization_id = body.organization_id
    commit(db)
    return _site_profile(_load_site(db, site_id))


@router.put("/sites/{site_id}/indications", response_model=s.SiteProfile, tags=["sites"])
def set_site_indications(site_id: int, body: list[s.SiteIndicationIn], p: CurrentPrincipal, db: DB):
    """Replaces the caller's list of indications for this site. Each CRO keeps its own numbers for a
    shared site; rows of other owners are not touched."""
    site = _load_site(db, site_id)
    owner = owner_for_new_row(p)
    for row in [r for r in site.indications if r.organization_id == owner]:
        site.indications.remove(row)
    db.flush()
    seen: set[int] = set()
    for item in body:
        ind = resolve_indication(db, item.indication_id, item.code)
        if ind.id in seen:
            continue
        seen.add(ind.id)
        site.indications.append(
            stamp(p, SiteIndication(indication_id=ind.id, patients_per_year=item.patients_per_year, source=item.source))
        )
    commit(db)
    return _site_profile(_load_site(db, site_id))


# ------------------------------------------------------------------ staff
@router.post("/sites/{site_id}/staff", response_model=s.SiteProfile, status_code=201, tags=["sites"])
def add_staff(site_id: int, body: s.StaffIn, p: CurrentPrincipal, db: DB):
    _load_site(db, site_id)
    person = get_visible(db, Person, body.person_id, label="Person")
    db.add(stamp(p, SiteStaff(site_id=site_id, **body.model_dump()), person.organization_id))
    commit(db)
    return _site_profile(_load_site(db, site_id))


@router.put("/site-staff/{staff_id}", response_model=s.SiteProfile, tags=["sites"])
def update_staff(staff_id: int, body: s.StaffUpdate, p: CurrentPrincipal, db: DB):
    """Closing an affiliation = setting end_date; the row (history) stays."""
    st = get_visible(db, SiteStaff, staff_id, label="Site staff")
    assert_writable(p, st)
    for k, v in body.model_dump().items():
        setattr(st, k, v)
    commit(db)
    return _site_profile(_load_site(db, st.site_id))


@router.delete("/site-staff/{staff_id}", status_code=204, tags=["sites"])
def delete_staff(staff_id: int, p: CurrentPrincipal, db: DB):
    """Only for rows entered by mistake. To record that someone left, set end_date instead."""
    st = get_visible(db, SiteStaff, staff_id, label="Site staff")
    assert_writable(p, st)
    db.delete(st)
    commit(db)
    return Response(status_code=204)
