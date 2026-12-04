"""FR-01 MKB-10 and therapeutic areas; shared skill and school catalogs."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import schemas as s
from ..auth import AppAdmin, CurrentPrincipal
from ..catalogs import reassign_areas
from ..db import get_db
from ..importers.mkb10 import SOURCE_NOTE
from ..models import ImportRun, Indication, PersonSkill, School, Skill, TherapeuticArea
from ..services import commit, search_indications

router = APIRouter(prefix="/api")
DB = Annotated[Session, Depends(get_db)]


@router.get("/indications", response_model=list[s.IndicationOut], tags=["catalogs"])
def list_indications(
    _: CurrentPrincipal,
    db: DB,
    q: Annotated[str | None, Query(description="MKB-10 code prefix or part of the name (diacritics optional)")] = None,
    area_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """Autocomplete. Examples: `q=C34`, `q=pluća`, `q=pluca`."""
    rows = search_indications(db, q, area_id, limit)
    for r in rows:  # make sure therapeutic_area is loaded for the response
        _ = r.therapeutic_area
    return rows


@router.get("/indications/source", tags=["catalogs"])
def indications_source(_: CurrentPrincipal, db: DB):
    """Attribution for the MKB-10 catalog and the last import."""
    last = db.scalar(select(ImportRun).where(ImportRun.source == "MKB10").order_by(ImportRun.id.desc()))
    total = db.scalar(select(func.count()).select_from(Indication))
    return {"source": SOURCE_NOTE, "codes": total, "last_import": s.ImportRunOut.model_validate(last) if last else None}


@router.get("/therapeutic-areas", response_model=list[s.AreaListItem], tags=["catalogs"])
def list_areas(_: CurrentPrincipal, db: DB):
    cnt = func.count(Indication.id)
    rows = db.execute(
        select(TherapeuticArea, cnt).outerjoin(Indication, Indication.therapeutic_area_id == TherapeuticArea.id)
        .group_by(TherapeuticArea.id).order_by(TherapeuticArea.name)
    ).all()
    return [s.AreaListItem(**s.AreaOut.model_validate(a).model_dump(), indication_count=c) for a, c in rows]


@router.post("/therapeutic-areas", response_model=s.AreaOut, status_code=201, tags=["catalogs"])
def create_area(body: s.AreaIn, _: AppAdmin, db: DB):
    area = TherapeuticArea(**body.model_dump())
    db.add(area)
    db.flush()
    reassign_areas(db)
    commit(db)
    return area


@router.put("/therapeutic-areas/{area_id}", response_model=s.AreaOut, tags=["catalogs"])
def update_area(area_id: int, body: s.AreaIn, _: AppAdmin, db: DB):
    area = db.get(TherapeuticArea, area_id)
    if not area:
        raise HTTPException(404, "Therapeutic area not found")
    for k, v in body.model_dump().items():
        setattr(area, k, v)
    db.flush()
    reassign_areas(db)
    commit(db)
    return area


@router.get("/import-runs", response_model=list[s.ImportRunOut], tags=["catalogs"])
def list_import_runs(_: AppAdmin, db: DB):
    return db.scalars(select(ImportRun).order_by(ImportRun.id.desc()).limit(50)).all()


# ------------------------------------------------------------------ skills & schools (shared catalogs)
@router.get("/skills", response_model=list[s.SkillListItem], tags=["catalogs"])
def list_skills(_: CurrentPrincipal, db: DB):
    # people_count counts only people the user can see (person_skill inherits person visibility)
    counts = dict(db.execute(select(PersonSkill.skill_id, func.count()).group_by(PersonSkill.skill_id)).all())
    skills = db.scalars(select(Skill).order_by(Skill.name)).all()
    items = [s.SkillListItem(**s.SkillOut.model_validate(sk).model_dump(), people_count=counts.get(sk.id, 0)) for sk in skills]
    return sorted(items, key=lambda x: (-x.people_count, x.name.lower()))


@router.post("/skills", response_model=s.SkillOut, status_code=201, tags=["catalogs"])
def create_skill(body: s.SkillIn, _: CurrentPrincipal, db: DB):
    """Any user may add a new shared skill; only APP_ADMIN may change existing ones."""
    sk = Skill(**body.model_dump())
    db.add(sk)
    commit(db)
    return sk


@router.put("/skills/{skill_id}", response_model=s.SkillOut, tags=["catalogs"])
def update_skill(skill_id: int, body: s.SkillIn, _: AppAdmin, db: DB):
    sk = db.get(Skill, skill_id)
    if not sk:
        raise HTTPException(404, "Skill not found")
    for k, v in body.model_dump().items():
        setattr(sk, k, v)
    commit(db)
    return sk


@router.get("/schools", response_model=list[s.SchoolOut], tags=["catalogs"])
def list_schools(_: CurrentPrincipal, db: DB):
    return db.scalars(select(School).order_by(School.name)).all()


@router.post("/schools", response_model=s.SchoolOut, status_code=201, tags=["catalogs"])
def create_school(body: s.SchoolIn, _: CurrentPrincipal, db: DB):
    sch = School(**body.model_dump())
    db.add(sch)
    commit(db)
    return sch
