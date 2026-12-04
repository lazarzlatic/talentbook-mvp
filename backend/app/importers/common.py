"""Shared helpers for public-data importers: shared (organization_id NULL) institutions, sites, studies."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.orm import Session

from ..models import Employer, ImportRun, InstitutionAlias, Site, Study, StudySite
from .normalize import NO_CLINIC, Institution, display_name, norm


class PublicLinker:
    """Find-or-create shared institutions/sites, remembering everything in memory for one import run."""

    def __init__(self, db: Session, data_source: str, run: ImportRun):
        self.db, self.source, self.run = db, data_source, run
        self.employers: dict[str, Employer] = {}
        for e in db.scalars(select(Employer).where(Employer.organization_id.is_(None))):
            self.employers[norm(e.name)] = e
        for a in db.scalars(select(InstitutionAlias).where(InstitutionAlias.organization_id.is_(None))):
            self.employers.setdefault(norm(a.alias), a.employer)
        self.sites: dict[tuple[int, str], Site] = {
            (s.employer_id, norm(s.name)): s for s in db.scalars(select(Site).where(Site.organization_id.is_(None)))
        }
        self.new_institutions: list[str] = []

    def note(self, **kw) -> None:
        if len(self.run.errors) < 500:
            self.run.errors.append(kw)

    def _add_alias(self, emp: Employer, alias: str) -> None:
        key = norm(alias)
        if not key or key in self.employers:
            return
        exists = self.db.scalar(select(func.count()).select_from(InstitutionAlias).where(func.lower(InstitutionAlias.alias) == alias.lower()))
        if not exists:
            self.db.add(InstitutionAlias(employer_id=emp.id, alias=alias[:250], data_source=self.source, organization_id=None))
        self.employers[key] = emp

    def institution(self, inst: Institution | None, raw_name: str, city: str | None) -> Employer:
        """Canonical institution when recognized, otherwise a new shared institution named as in the source."""
        name = inst.name if inst else display_name(raw_name)
        emp = self.employers.get(norm(name))
        if emp is None:
            emp = Employer(name=name, kind="HEALTHCARE_INSTITUTION", city=(inst.city if inst else city), country="Srbija",
                           is_public=(inst.is_public if inst else None), data_source=self.source, organization_id=None)
            self.db.add(emp)
            self.db.flush()
            self.employers[norm(name)] = emp
            for a in (inst.aliases if inst else ()):
                self._add_alias(emp, a)
            if inst is None:
                self.new_institutions.append(name)
        elif emp.city is None and (inst.city if inst else city):
            emp.city = inst.city if inst else city
        if norm(raw_name) != norm(name):
            self._add_alias(emp, " ".join(raw_name.split()))
        return emp

    def site(self, emp: Employer, clinic: str | None) -> Site:
        name = clinic or NO_CLINIC
        key = (emp.id, norm(name))
        s = self.sites.get(key)
        if s is None:
            s = Site(employer_id=emp.id, name=name, city=emp.city, country="Srbija", data_source=self.source, organization_id=None)
            self.db.add(s)
            self.db.flush()
            self.sites[key] = s
        return s


def upsert_public_study(db: Session, source: str, public_id: str, values: dict) -> tuple[Study, bool]:
    """Returns (study, created). Key: public_id among shared studies (no duplicates on re-import)."""
    st = db.scalar(select(Study).where(Study.public_id == public_id, Study.organization_id.is_(None)))
    created = st is None
    if created:
        st = Study(public_id=public_id, data_source=source, organization_id=None, **values)
        db.add(st)
        db.flush()
    else:
        for k, v in values.items():
            if v is not None and k != "indication_id" or (k == "indication_id" and st.indication_id is None):
                setattr(st, k, v)
    return st, created


_linked: dict[int, set[tuple[int, int]]] = {}


def link_site(db: Session, study: Study, site: Site, source: str, status: str, ref: str) -> bool:
    """Shared study_site, once per (study, site) - an agenda may list the same institution twice."""
    seen = _linked.setdefault(id(db), set())
    if not seen:
        seen.update(db.execute(select(StudySite.study_id, StudySite.site_id).where(StudySite.organization_id.is_(None))).all())
        seen.add((0, 0))  # mark as loaded
    if (study.id, site.id) in seen:
        return False
    seen.add((study.id, site.id))
    db.add(StudySite(study_id=study.id, site_id=site.id, status=status, data_source=source, source_ref=ref, organization_id=None))
    return True


def new_run(source: str, files: str) -> ImportRun:
    return ImportRun(source=source, source_file=files, created=0, updated=0, skipped=0, errors=[])


def finish(run: ImportRun, linker: PublicLinker | None = None) -> None:
    if linker:
        _linked.pop(id(linker.db), None)
    if linker and linker.new_institutions:
        run.errors.append({"new_institutions": sorted(set(linker.new_institutions))[:300]})
    flag_modified(run, "errors")  # JSONB in-place appends are not tracked by SQLAlchemy
    run.finished_at = datetime.now(UTC)
