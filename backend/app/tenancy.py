"""Row visibility per CRO, in ONE place (CRO/04, FR-13).

Every ORM SELECT run by a session that carries a principal gets extra WHERE criteria:
  * tables with organization_id: `organization_id IS NULL OR organization_id = <scope org>`
  * person children (employment, education, person_skill): only rows of visible persons
APP_ADMIN with no organization selected sees everything (no criteria).

Endpoints never filter by hand. They load rows through `get_visible()` (404 when the row is
someone else's), check `assert_writable()` before changing a row (403 for shared rows), and
call `stamp()` on new rows (organization_id comes from the user, not from the request).
"""

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import event, or_, select
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from .models import OWNED_MODELS, PERSON_CHILDREN, Person

@dataclass(frozen=True)
class Principal:
    user_id: int
    role: str  # APP_ADMIN | CRO_ADMIN
    organization_id: int | None  # the user's own CRO (None for APP_ADMIN)
    selected_org: int | None = None  # APP_ADMIN: ?organization_id= filter

    @property
    def is_app_admin(self) -> bool:
        return self.role == "APP_ADMIN"

    @property
    def scope_org(self) -> int | None:
        """Organization whose rows (plus shared rows) are visible; None = everything (APP_ADMIN only)."""
        return self.selected_org if self.is_app_admin else self.organization_id

def set_principal(db: Session, principal: Principal) -> None:
    db.info["principal"] = principal

def get_principal(db: Session) -> Principal | None:
    return db.info.get("principal")

@event.listens_for(Session, "do_orm_execute")
def _apply_visibility(state: ORMExecuteState) -> None:
    if not state.is_select or state.execution_options.get("skip_tenancy"):
        return
    principal: Principal | None = state.session.info.get("principal")
    if principal is None:
        return  # scripts, seed, importers
    org = principal.scope_org
    if org is None and principal.is_app_admin:
        return
    if org is None:  # CRO_ADMIN without organization: see nothing tenant-owned
        org = -1

    options = [
        with_loader_criteria(model, lambda cls: or_(cls.organization_id.is_(None), cls.organization_id == org), include_aliases=True)
        for model in OWNED_MODELS
    ]
    visible_people = select(Person.id).where(or_(Person.organization_id.is_(None), Person.organization_id == org))
    options += [
        with_loader_criteria(child, lambda cls: cls.person_id.in_(visible_people), include_aliases=True)
        for child in PERSON_CHILDREN
    ]
    state.statement = state.statement.options(*options)

# ------------------------------------------------------------------ helpers used by endpoints
def get_visible(db: Session, model, obj_id: int, *options, label: str | None = None):
    """Load a row through the visibility filter. Missing or foreign row -> 404 (never 403)."""
    obj = db.scalar(select(model).where(model.id == obj_id).options(*options).execution_options(populate_existing=True))
    if obj is None:
        raise HTTPException(404, f"{label or model.__name__} not found")
    return obj

def assert_writable(principal: Principal, obj) -> None:
    """Shared rows (organization_id NULL) can be changed only by APP_ADMIN -> otherwise 403."""
    if principal.is_app_admin:
        return
    if getattr(obj, "organization_id", None) is None:
        raise HTTPException(403, "Shared data can be changed only by the application administrator")
    if obj.organization_id != principal.organization_id:  # defensive; filter already hides it
        raise HTTPException(404, "Not found")

def owner_for_new_row(principal: Principal, requested_org: int | None = None) -> int | None:
    """CRO_ADMIN: always their own CRO (request value ignored). APP_ADMIN: requested value,
    else the selected organization, else shared (NULL)."""
    if not principal.is_app_admin:
        return principal.organization_id
    return requested_org if requested_org is not None else principal.selected_org

def stamp(principal: Principal, obj, requested_org: int | None = None, data_source: str = "CRO"):
    obj.organization_id = owner_for_new_row(principal, requested_org)
    obj.created_by = principal.user_id
    if getattr(obj, "data_source", None) in (None, ""):
        obj.data_source = data_source
    return obj
