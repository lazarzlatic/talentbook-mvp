from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import settings
from .routers import auth_admin, catalogs, people, search, shortlists, sites, studies

app = FastAPI(
    title="TalentBook API",
    version="0.2.0",
    description=(
        "PI and site-team finder for CROs (PoC). Every endpoint except `/api/auth/login` needs a "
        "Bearer token. Data is filtered per CRO: shared rows (organization_id = null) are visible to "
        "everyone; a row of another CRO returns 404. APP_ADMIN may add `?organization_id=` to any "
        "request to see shared data + one CRO."
    ),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


for r in (auth_admin.router, catalogs.router, sites.router, people.router, studies.router, search.router, shortlists.router):
    app.include_router(r)
