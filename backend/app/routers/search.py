"""FR-08 "Nađi tim za studiju"."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import schemas as s
from ..auth import CurrentPrincipal
from ..db import get_db
from ..models import Site
from ..scoring import DEFAULT_WEIGHTS, LABELS
from ..search import search_sites

router = APIRouter(prefix="/api/search", tags=["search"])
DB = Annotated[Session, Depends(get_db)]


@router.post("/sites", response_model=s.SiteSearchOut, summary="Nađi tim za studiju: rangirani centri sa PI-jem i timom")
def post_search_sites(body: s.SiteSearchIn, p: CurrentPrincipal, db: DB):
    """Hard filters (active PI with experience in the indication or area, valid GCP, no active debarment,
    all required equipment, PI accepts new studies), then a 0–100 score with a per-part breakdown.
    Parts without data are left out and the other weights are scaled up; `missing_parts` lists them."""
    return search_sites(db, body)


@router.get("/options", response_model=s.SearchOptions, summary="Ponuđene vrednosti za formu pretrage")
def search_options(p: CurrentPrincipal, db: DB):
    eq = db.scalars(select(func.unnest(Site.equipment)).distinct())
    return s.SearchOptions(equipment=sorted({e for e in eq if e}, key=str.lower), weights=DEFAULT_WEIGHTS, weight_labels=LABELS)
