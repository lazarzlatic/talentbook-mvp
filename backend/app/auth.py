from datetime import UTC, datetime, timedelta
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import get_db, settings
from .models import AppUser
from .tenancy import Principal, set_principal

bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def create_token(user: AppUser) -> str:
    now = datetime.now(UTC)
    payload = {"sub": str(user.id), "role": user.role, "iat": now, "exp": now + timedelta(hours=settings.jwt_hours)}
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def get_principal(
    db: Annotated[Session, Depends(get_db)],
    cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    organization_id: Annotated[
        int | None, Query(description="APP_ADMIN only: show shared data + this organization's data")
    ] = None,
) -> Principal:
    if cred is None:
        raise HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"}) from None
    user = db.get(AppUser, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(401, "User is not active")
    principal = Principal(
        user_id=user.id,
        role=user.role,
        organization_id=user.organization_id,
        selected_org=organization_id if user.role == "APP_ADMIN" else None,
    )
    set_principal(db, principal)  # from now on every query in this request is filtered
    return principal


def require_app_admin(p: Annotated[Principal, Depends(get_principal)]) -> Principal:
    if not p.is_app_admin:
        raise HTTPException(403, "Application administrator only")
    return p


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
AppAdmin = Annotated[Principal, Depends(require_app_admin)]
