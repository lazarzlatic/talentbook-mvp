"""FR-13: login, current user, organizations and users (APP_ADMIN)."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import schemas as s
from ..auth import AppAdmin, CurrentPrincipal, create_token, hash_password, verify_password
from ..db import get_db
from ..models import AppUser, Organization
from ..services import commit

router = APIRouter(prefix="/api")
DB = Annotated[Session, Depends(get_db)]


def _me(db: Session, user: AppUser) -> s.MeOut:
    org = db.get(Organization, user.organization_id) if user.organization_id else None
    return s.MeOut(
        **s.UserOut.model_validate(user).model_dump(),
        organization=s.OrganizationOut.model_validate(org) if org else None,
    )


@router.post("/auth/login", response_model=s.TokenOut, tags=["auth"])
def login(body: s.LoginIn, db: DB):
    user = db.scalar(select(AppUser).where(func.lower(AppUser.email) == body.email.strip().lower()))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    if user.organization_id:
        org = db.get(Organization, user.organization_id)
        if org and not org.is_active:
            raise HTTPException(401, "Organization is not active")
    user.last_login_at = datetime.now(UTC)
    db.commit()
    return s.TokenOut(access_token=create_token(user), user=_me(db, user))


@router.get("/auth/me", response_model=s.MeOut, tags=["auth"])
def me(p: CurrentPrincipal, db: DB):
    return _me(db, db.get(AppUser, p.user_id))


# ------------------------------------------------------------------ organizations
@router.get("/organizations", response_model=list[s.OrganizationOut], tags=["admin"])
def list_organizations(_: AppAdmin, db: DB):
    return db.scalars(select(Organization).order_by(Organization.name)).all()


@router.post("/organizations", response_model=s.OrganizationOut, status_code=201, tags=["admin"])
def create_organization(body: s.OrganizationIn, _: AppAdmin, db: DB):
    org = Organization(**body.model_dump())
    db.add(org)
    commit(db)
    return org


@router.put("/organizations/{org_id}", response_model=s.OrganizationOut, tags=["admin"])
def update_organization(org_id: int, body: s.OrganizationIn, _: AppAdmin, db: DB):
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    for k, v in body.model_dump().items():
        setattr(org, k, v)
    commit(db)
    return org


# ------------------------------------------------------------------ users
@router.get("/users", response_model=list[s.UserOut], tags=["admin"])
def list_users(p: AppAdmin, db: DB):
    stmt = select(AppUser).order_by(AppUser.email)
    if p.selected_org:
        stmt = stmt.where(AppUser.organization_id == p.selected_org)
    return db.scalars(stmt).all()


def _check_org(db: Session, org_id: int | None) -> None:
    if org_id and not db.get(Organization, org_id):
        raise HTTPException(422, "Unknown organization")


@router.post("/users", response_model=s.UserOut, status_code=201, tags=["admin"])
def create_user(body: s.UserIn, _: AppAdmin, db: DB):
    if not body.password:
        raise HTTPException(422, "password is required when creating a user")
    _check_org(db, body.organization_id)
    user = AppUser(**body.model_dump(exclude={"password"}), password_hash=hash_password(body.password))
    user.email = user.email.strip().lower()
    db.add(user)
    commit(db)
    return user


@router.put("/users/{user_id}", response_model=s.UserOut, tags=["admin"])
def update_user(user_id: int, body: s.UserIn, _: AppAdmin, db: DB):
    user = db.get(AppUser, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    _check_org(db, body.organization_id)
    for k, v in body.model_dump(exclude={"password"}).items():
        setattr(user, k, v)
    user.email = user.email.strip().lower()
    if body.password:
        user.password_hash = hash_password(body.password)
    commit(db)
    return user
