"""FR-10 shortlists: saved sites for a study, with the search profile, and CSV export."""

import csv
import io
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .. import schemas as s
from ..auth import CurrentPrincipal
from ..db import get_db
from ..models import Indication, Shortlist, ShortlistItem, Site
from ..search import search_sites
from ..services import commit
from ..tenancy import Principal, assert_writable, get_visible, stamp

router = APIRouter(prefix="/api", tags=["shortlists"])
DB = Annotated[Session, Depends(get_db)]
LOAD = (selectinload(Shortlist.indication).selectinload(Indication.therapeutic_area),
        selectinload(Shortlist.items).selectinload(ShortlistItem.site).selectinload(Site.employer))


def _profile(sl: Shortlist) -> s.SiteSearchIn:
    return s.SiteSearchIn.model_validate(sl.search_profile)


def live_results(db: Session, sl: Shortlist) -> dict[int, dict]:
    """Run the saved search again; site_id -> current result (only sites that pass the hard filters)."""
    q = _profile(sl).model_copy(update={"limit": 100000, "offset": 0})
    return {x["site"]["id"]: x for x in search_sites(db, q)["items"]}


def _out(sl: Shortlist, count: int) -> dict:
    return dict(id=sl.id, organization_id=sl.organization_id, data_source=sl.data_source, name=sl.name, note=sl.note,
                indication=s.IndicationOut.model_validate(sl.indication) if sl.indication else None,
                search_profile=sl.search_profile, created_at=sl.created_at, item_count=count)


def detail(db: Session, sl: Shortlist) -> dict:
    live = live_results(db, sl)
    items = []
    for it in sl.items:
        result = live.get(it.site_id)
        items.append(dict(
            id=it.id, organization_id=it.organization_id, data_source=it.data_source, position=it.position, note=it.note,
            site=s.SiteRef.model_validate(it.site), employer=s.EmployerRef.model_validate(it.site.employer),
            passes_filters=result is not None, result=result or it.snapshot, from_snapshot=result is None and it.snapshot is not None,
        ))
    return {**_out(sl, len(items)), "items": items}


def _load(db: Session, shortlist_id: int) -> Shortlist:
    return get_visible(db, Shortlist, shortlist_id, *LOAD, label="Shortlist")


@router.get("/shortlists", response_model=list[s.ShortlistOut], summary="Uži izbori vašeg CRO-a")
def list_shortlists(p: CurrentPrincipal, db: DB):
    counts = dict(db.execute(select(ShortlistItem.shortlist_id, func.count()).group_by(ShortlistItem.shortlist_id)).all())
    rows = db.scalars(select(Shortlist).options(*LOAD[:1]).order_by(Shortlist.created_at.desc(), Shortlist.id.desc()))
    return [_out(x, counts.get(x.id, 0)) for x in rows]


@router.post("/shortlists", response_model=s.ShortlistDetail, status_code=201, summary="Novi uži izbor sa profilom pretrage")
def create_shortlist(body: s.ShortlistIn, p: CurrentPrincipal, db: DB):
    if db.get(Indication, body.search_profile.indication_id) is None:
        raise HTTPException(422, "Unknown indication_id in search_profile")
    sl = stamp(p, Shortlist(name=body.name.strip(), note=body.note, indication_id=body.search_profile.indication_id,
                            search_profile=body.search_profile.model_dump(mode="json")), body.organization_id)
    db.add(sl)
    commit(db)
    return detail(db, _load(db, sl.id))


@router.get("/shortlists/{shortlist_id}", response_model=s.ShortlistDetail)
def get_shortlist(shortlist_id: int, p: CurrentPrincipal, db: DB):
    return detail(db, _load(db, shortlist_id))


@router.put("/shortlists/{shortlist_id}", response_model=s.ShortlistDetail)
def update_shortlist(shortlist_id: int, body: s.ShortlistUpdate, p: CurrentPrincipal, db: DB):
    sl = _load(db, shortlist_id)
    assert_writable(p, sl)
    sl.name, sl.note = body.name.strip(), body.note
    commit(db)
    return detail(db, _load(db, shortlist_id))


@router.delete("/shortlists/{shortlist_id}", status_code=204)
def delete_shortlist(shortlist_id: int, p: CurrentPrincipal, db: DB):
    sl = _load(db, shortlist_id)
    assert_writable(p, sl)
    db.delete(sl)
    commit(db)
    return Response(status_code=204)


@router.post("/shortlists/{shortlist_id}/items", response_model=s.ShortlistDetail, status_code=201,
             summary="Dodaj centar u uži izbor (čuva i snimak rezultata pretrage)")
def add_item(shortlist_id: int, body: s.ShortlistItemIn, p: CurrentPrincipal, db: DB):
    sl = _load(db, shortlist_id)
    assert_writable(p, sl)
    get_visible(db, Site, body.site_id, label="Site")
    if any(it.site_id == body.site_id for it in sl.items):
        raise HTTPException(409, "Site is already on the shortlist")
    snapshot = live_results(db, sl).get(body.site_id)
    position = max((it.position for it in sl.items), default=0) + 1
    db.add(stamp(p, ShortlistItem(shortlist_id=sl.id, site_id=body.site_id, note=body.note, position=position, snapshot=snapshot),
                 sl.organization_id))
    commit(db)
    return detail(db, _load(db, shortlist_id))


def _item(db: Session, p: Principal, item_id: int) -> ShortlistItem:
    it = get_visible(db, ShortlistItem, item_id, label="Shortlist item")
    assert_writable(p, it)
    return it


@router.put("/shortlist-items/{item_id}", response_model=s.ShortlistDetail)
def update_item(item_id: int, body: s.ShortlistItemNote, p: CurrentPrincipal, db: DB):
    it = _item(db, p, item_id)
    it.note = body.note
    commit(db)
    return detail(db, _load(db, it.shortlist_id))


@router.delete("/shortlist-items/{item_id}", response_model=s.ShortlistDetail)
def delete_item(item_id: int, p: CurrentPrincipal, db: DB):
    it = _item(db, p, item_id)
    sid = it.shortlist_id
    db.delete(it)
    commit(db)
    return detail(db, _load(db, sid))


CSV_COLUMNS = ["Centar", "Ustanova", "Grad", "PI", "CRC", "Skor", "Pacijenata godišnje (indikacija)", "Aktivne studije PI-ja",
               "GCP PI-ja", "Prolazi filtere", "Napomena"]


def csv_rows(d: dict) -> list[list]:
    rows = []
    for it in d["items"]:
        r = it["result"]
        if r is not None:
            r = r if isinstance(r, dict) else r.model_dump()
        crc = ", ".join(m["name"] for m in sorted((r or {}).get("team", []), key=lambda m: m["is_backup"]) if m["role"] == "CRC")
        pi = (r or {}).get("pi") or {}
        gcp = "" if not pi else ("ističe" if pi.get("gcp_expiring") else "važi" if pi.get("gcp_valid") else "ne važi")
        rows.append([
            it["site"].name, it["employer"].name, it["site"].city or it["employer"].city or "", pi.get("name", ""), crc,
            "" if r is None else f"{r['score']:.1f}".replace(".", ","),
            "" if r is None or r.get("patients_per_year") is None else r["patients_per_year"],
            pi.get("active_studies", ""), gcp,
            "da" if it["passes_filters"] else ("ne (podaci iz snimka)" if it["from_snapshot"] else "ne"),
            it["note"] or "",
        ])
    return rows


@router.get("/shortlists/{shortlist_id}/export.csv", response_class=Response, summary="Izvoz užeg izbora u CSV (za sponzora)",
            responses={200: {"content": {"text/csv": {}}, "description": "UTF-8 sa BOM, separator ';' (Excel, srpska podešavanja)"}})
def export_csv(shortlist_id: int, p: CurrentPrincipal, db: DB):
    d = detail(db, _load(db, shortlist_id))
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(CSV_COLUMNS)
    w.writerows(csv_rows(d))
    name = f"uzi-izbor-{shortlist_id}.csv"
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
