from datetime import date, datetime

from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column, relationship

from . import enums as E
from .db import Base


# ------------------------------------------------------------------ mixins
class Timestamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Owned(Timestamps):
    """Visibility + provenance (CRO/04 "Zajednička polja").

    organization_id NULL = shared row (catalogs, public data), visible to everyone, editable by APP_ADMIN only.
    Otherwise the row belongs to that CRO. Filtering happens in app/tenancy.py, never per endpoint.
    """

    __owned__ = True

    @declared_attr
    def organization_id(cls) -> Mapped[int | None]:
        return mapped_column(ForeignKey("organization.id", ondelete="RESTRICT"), index=True)

    data_source: Mapped[str] = mapped_column(String(20), default="CRO", server_default="CRO")
    source_ref: Mapped[str | None] = mapped_column(Text)

    @declared_attr
    def created_by(cls) -> Mapped[int | None]:
        return mapped_column(ForeignKey("app_user.id", ondelete="SET NULL"))


def owned_checks(table: str) -> tuple:
    return (CheckConstraint(E.check_in("data_source", E.DATA_SOURCE), name=f"ck_{table}_data_source"),)


# ------------------------------------------------------------------ organizations & users
class Organization(Timestamps, Base):
    __tablename__ = "organization"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    kind: Mapped[str] = mapped_column(String(20), default="CRO")
    country: Mapped[str | None] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    __table_args__ = (CheckConstraint(E.check_in("kind", E.ORG_KIND), name="ck_organization_kind"),)


class AppUser(Timestamps, Base):
    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organization.id", ondelete="RESTRICT"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization: Mapped[Organization | None] = relationship()

    __table_args__ = (
        Index("uq_app_user_email_ci", func.lower(email), unique=True),
        CheckConstraint(E.check_in("role", E.USER_ROLE), name="ck_app_user_role"),
        CheckConstraint(
            "(role = 'APP_ADMIN' AND organization_id IS NULL) OR (role = 'CRO_ADMIN' AND organization_id IS NOT NULL)",
            name="ck_app_user_role_org",
        ),
    )


# ------------------------------------------------------------------ catalogs (shared, no organization_id)
class TherapeuticArea(Timestamps, Base):
    __tablename__ = "therapeutic_area"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    mkb_ranges: Mapped[list[str]] = mapped_column(ARRAY(String(20)), default=list, server_default="{}")


class Indication(Timestamps, Base):
    __tablename__ = "indication"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    name_sr: Mapped[str] = mapped_column(Text)  # as in the source file (may be Cyrillic)
    name_sr_latn: Mapped[str] = mapped_column(Text)  # Latin script, shown in the UI
    chapter: Mapped[str | None] = mapped_column(String(10))
    parent_code: Mapped[str | None] = mapped_column(String(10), index=True)
    therapeutic_area_id: Mapped[int | None] = mapped_column(
        ForeignKey("therapeutic_area.id", ondelete="SET NULL"), index=True
    )
    # lower-case, diacritics folded ("pluca" finds "pluća"); trigram-indexed
    search_text: Mapped[str] = mapped_column(Text)

    therapeutic_area: Mapped[TherapeuticArea | None] = relationship()

    __table_args__ = (
        Index("ix_indication_search_trgm", "search_text", postgresql_using="gin", postgresql_ops={"search_text": "gin_trgm_ops"}),
    )


class ImportRun(Base):
    __tablename__ = "import_run"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(10))
    source_file: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list] = mapped_column(JSONB, default=list)

    __table_args__ = (CheckConstraint(E.check_in("source", E.IMPORT_SOURCE), name="ck_import_run_source"),)


class School(Base):
    __tablename__ = "school"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(120))

    __table_args__ = (Index("uq_school_name_ci", func.lower(name), unique=True),)


class Skill(Base):
    __tablename__ = "skill"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str | None] = mapped_column(String(80))  # incl. 'procedure', 'system'

    __table_args__ = (Index("uq_skill_name_ci", func.lower(name), unique=True),)


# ------------------------------------------------------------------ people (tenant data)
class Person(Owned, Base):
    __tablename__ = "person"

    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str | None] = mapped_column(String(40))
    specialty: Mapped[str | None] = mapped_column(String(160))
    subspecialty: Mapped[str | None] = mapped_column(String(160))
    headline: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(120))
    summary: Mapped[str | None] = mapped_column(Text)
    languages: Mapped[list[str]] = mapped_column(ARRAY(String(8)), default=list, server_default="{}")
    availability_status: Mapped[str | None] = mapped_column(String(20))
    max_new_studies: Mapped[int | None] = mapped_column(SmallInteger)
    availability_updated_at: Mapped[date | None] = mapped_column(Date)
    consent_basis: Mapped[str] = mapped_column(String(30), default="LEGITIMATE_INTEREST", server_default="LEGITIMATE_INTEREST")
    consent_date: Mapped[date | None] = mapped_column(Date)
    visible_to_cro: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    employments: Mapped[list["Employment"]] = relationship(back_populates="person", cascade="all, delete-orphan")
    educations: Mapped[list["Education"]] = relationship(
        back_populates="person", cascade="all, delete-orphan", order_by="Education.end_year.desc().nullsfirst()"
    )
    skills: Mapped[list["PersonSkill"]] = relationship(back_populates="person", cascade="all, delete-orphan")
    qualifications: Mapped[list["Qualification"]] = relationship(
        back_populates="person", cascade="all, delete-orphan", order_by="Qualification.expires_on.desc().nullslast()"
    )
    indications: Mapped[list["PersonIndication"]] = relationship(back_populates="person", cascade="all, delete-orphan")
    site_roles: Mapped[list["SiteStaff"]] = relationship(back_populates="person", cascade="all, delete-orphan")

    __table_args__ = (
        *owned_checks("person"),
        # email is optional (many NULLs allowed); shared persons (organization_id NULL) are compared too
        Index("uq_person_email_org", "organization_id", func.lower(email), unique=True,
              postgresql_nulls_not_distinct=True, postgresql_where=email.isnot(None)),
        CheckConstraint(E.check_in("availability_status", E.AVAILABILITY), name="ck_person_availability"),
        CheckConstraint(E.check_in("consent_basis", E.CONSENT_BASIS), name="ck_person_consent_basis"),
    )


class Employer(Owned, Base):
    """Employer; with kind=HEALTHCARE_INSTITUTION it is the institution ("ustanova") that contains sites."""

    __tablename__ = "employer"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30), default="COMPANY", server_default="COMPANY")
    industry: Mapped[str | None] = mapped_column(String(120))
    location: Mapped[str | None] = mapped_column(String(120))
    city: Mapped[str | None] = mapped_column(String(120))
    country: Mapped[str | None] = mapped_column(String(80))
    is_public: Mapped[bool | None] = mapped_column(Boolean)
    website: Mapped[str | None] = mapped_column(String(200))

    employments: Mapped[list["Employment"]] = relationship(back_populates="employer")
    sites: Mapped[list["Site"]] = relationship(back_populates="employer")
    aliases: Mapped[list["InstitutionAlias"]] = relationship(back_populates="employer", cascade="all, delete-orphan")

    __table_args__ = (
        *owned_checks("employer"),
        CheckConstraint(E.check_in("kind", E.EMPLOYER_KIND), name="ck_employer_kind"),
        # unique per owner: another CRO's private employer must not cause a 409 (it would reveal it exists)
        Index("uq_employer_org_name_ci", "organization_id", func.lower(name), unique=True, postgresql_nulls_not_distinct=True),
    )


class InstitutionAlias(Owned, Base):
    __tablename__ = "institution_alias"

    id: Mapped[int] = mapped_column(primary_key=True)
    employer_id: Mapped[int] = mapped_column(ForeignKey("employer.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(250))

    employer: Mapped[Employer] = relationship(back_populates="aliases")

    __table_args__ = (*owned_checks("institution_alias"), Index("uq_institution_alias_ci", func.lower(alias), unique=True))


# --- children of person: no organization_id, visibility inherited from the person (tenancy.py)
class Employment(Base):
    __tablename__ = "employment"

    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    employer_id: Mapped[int] = mapped_column(ForeignKey("employer.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text)

    person: Mapped[Person] = relationship(back_populates="employments")
    employer: Mapped[Employer] = relationship(back_populates="employments")

    __table_args__ = (CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_employment_dates"),)


class Education(Base):
    __tablename__ = "education"

    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    school_id: Mapped[int] = mapped_column(ForeignKey("school.id", ondelete="RESTRICT"), index=True)
    degree: Mapped[str | None] = mapped_column(String(120))
    field_of_study: Mapped[str | None] = mapped_column(String(160))
    start_year: Mapped[int | None] = mapped_column(Integer)
    end_year: Mapped[int | None] = mapped_column(Integer)

    person: Mapped[Person] = relationship(back_populates="educations")
    school: Mapped[School] = relationship()


class PersonSkill(Base):
    __tablename__ = "person_skill"

    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skill.id", ondelete="CASCADE"), primary_key=True, index=True)
    level: Mapped[int] = mapped_column(SmallInteger, default=3)
    years: Mapped[int | None] = mapped_column(SmallInteger)

    person: Mapped[Person] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship()

    __table_args__ = (CheckConstraint("level BETWEEN 1 AND 5", name="ck_person_skill_level"),)


# ------------------------------------------------------------------ sites (CRO/04 model)
class Site(Owned, Base):
    __tablename__ = "site"

    id: Mapped[int] = mapped_column(primary_key=True)
    employer_id: Mapped[int] = mapped_column(ForeignKey("employer.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(250))
    city: Mapped[str | None] = mapped_column(String(120))
    country: Mapped[str | None] = mapped_column(String(80))
    equipment: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list, server_default="{}")
    ec_turnaround_days: Mapped[int | None] = mapped_column(SmallInteger)
    contract_turnaround_days: Mapped[int | None] = mapped_column(SmallInteger)
    notes: Mapped[str | None] = mapped_column(Text)

    employer: Mapped[Employer] = relationship(back_populates="sites")
    indications: Mapped[list["SiteIndication"]] = relationship(back_populates="site", cascade="all, delete-orphan")
    staff: Mapped[list["SiteStaff"]] = relationship(back_populates="site", cascade="all, delete-orphan")

    __table_args__ = (
        *owned_checks("site"),
        Index("uq_site_employer_name_org", "employer_id", func.lower(name), "organization_id", unique=True, postgresql_nulls_not_distinct=True),
    )


class SiteIndication(Owned, Base):
    __tablename__ = "site_indication"

    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("site.id", ondelete="CASCADE"), index=True)
    indication_id: Mapped[int] = mapped_column(ForeignKey("indication.id", ondelete="RESTRICT"), index=True)
    patients_per_year: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(20), default="SELF_REPORTED", server_default="SELF_REPORTED")

    site: Mapped[Site] = relationship(back_populates="indications")
    indication: Mapped[Indication] = relationship()

    __table_args__ = (
        *owned_checks("site_indication"),
        CheckConstraint(E.check_in("source", E.INDICATION_SOURCE), name="ck_site_indication_source"),
        CheckConstraint("patients_per_year IS NULL OR patients_per_year >= 0", name="ck_site_indication_patients"),
        UniqueConstraint("site_id", "indication_id", "organization_id", name="uq_site_indication", postgresql_nulls_not_distinct=True),
    )


class SiteStaff(Owned, Base):
    __tablename__ = "site_staff"

    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("site.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)  # NULL = current
    research_fte: Mapped[float | None] = mapped_column(Float)
    is_backup: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    site: Mapped[Site] = relationship(back_populates="staff")
    person: Mapped[Person] = relationship(back_populates="site_roles")

    __table_args__ = (
        *owned_checks("site_staff"),
        CheckConstraint(E.check_in("role", E.STAFF_ROLE), name="ck_site_staff_role"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_site_staff_dates"),
        CheckConstraint("research_fte IS NULL OR (research_fte >= 0 AND research_fte <= 1)", name="ck_site_staff_fte"),
    )


class PersonIndication(Owned, Base):
    __tablename__ = "person_indication"

    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    indication_id: Mapped[int] = mapped_column(ForeignKey("indication.id", ondelete="RESTRICT"), index=True)
    years: Mapped[int | None] = mapped_column(SmallInteger)

    person: Mapped[Person] = relationship(back_populates="indications")
    indication: Mapped[Indication] = relationship()

    __table_args__ = (*owned_checks("person_indication"), UniqueConstraint("person_id", "indication_id", name="uq_person_indication"))


class Qualification(Owned, Base):
    __tablename__ = "qualification"

    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(10))
    name: Mapped[str | None] = mapped_column(String(200))
    issued_on: Mapped[date | None] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)
    issuer: Mapped[str | None] = mapped_column(String(200))

    person: Mapped[Person] = relationship(back_populates="qualifications")

    __table_args__ = (
        *owned_checks("qualification"),
        CheckConstraint(E.check_in("type", E.QUALIFICATION_TYPE), name="ck_qualification_type"),
        CheckConstraint("expires_on IS NULL OR issued_on IS NULL OR expires_on >= issued_on", name="ck_qualification_dates"),
    )


# ------------------------------------------------------------------ studies (iteration 2, FR-05..07)
class Study(Owned, Base):
    __tablename__ = "study"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    protocol_code: Mapped[str | None] = mapped_column(String(120))
    public_id: Mapped[str | None] = mapped_column(String(40))  # NCT number or ALIMS request number
    sponsor_name: Mapped[str | None] = mapped_column(String(250))
    cro_name: Mapped[str | None] = mapped_column(String(250))
    phase: Mapped[str | None] = mapped_column(String(3))  # highest phase, for filtering
    phase_label: Mapped[str | None] = mapped_column(String(20))  # as written, e.g. "II/III"
    indication_id: Mapped[int | None] = mapped_column(ForeignKey("indication.id", ondelete="SET NULL"), index=True)
    conditions: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")  # source wording
    public_status: Mapped[str | None] = mapped_column(String(40))  # ClinicalTrials.gov overall status
    submitted_on: Mapped[date | None] = mapped_column(Date)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    is_confidential: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    indication: Mapped[Indication | None] = relationship()
    sites: Mapped[list["StudySite"]] = relationship(back_populates="study", cascade="all, delete-orphan")

    __table_args__ = (
        *owned_checks("study"),
        CheckConstraint(E.check_in("phase", E.STUDY_PHASE), name="ck_study_phase"),
        Index("uq_study_public_id", "public_id", unique=True, postgresql_where=text("public_id IS NOT NULL AND organization_id IS NULL")),
    )


class StudySite(Owned, Base):
    """A site on a study ("centar na studiji"). All numbers are aggregates - never patient-level data."""

    __tablename__ = "study_site"

    id: Mapped[int] = mapped_column(primary_key=True)
    study_id: Mapped[int] = mapped_column(ForeignKey("study.id", ondelete="CASCADE"), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("site.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="IDENTIFIED")
    feasibility_sent_on: Mapped[date | None] = mapped_column(Date)
    feasibility_returned_on: Mapped[date | None] = mapped_column(Date)
    selected_on: Mapped[date | None] = mapped_column(Date)
    activated_on: Mapped[date | None] = mapped_column(Date)
    first_patient_on: Mapped[date | None] = mapped_column(Date)
    last_patient_on: Mapped[date | None] = mapped_column(Date)
    closed_on: Mapped[date | None] = mapped_column(Date)
    target_enrollment: Mapped[int | None] = mapped_column(Integer)
    screened: Mapped[int | None] = mapped_column(Integer)
    randomized: Mapped[int | None] = mapped_column(Integer)
    screen_failed: Mapped[int | None] = mapped_column(Integer)
    discontinued: Mapped[int | None] = mapped_column(Integer)
    major_deviations: Mapped[int | None] = mapped_column(Integer)
    avg_query_response_days: Mapped[float | None] = mapped_column(Float)

    study: Mapped[Study] = relationship(back_populates="sites")
    site: Mapped["Site"] = relationship()
    roles: Mapped[list["StudyRole"]] = relationship(back_populates="study_site", cascade="all, delete-orphan")
    ratings: Mapped[list["Rating"]] = relationship(back_populates="study_site", cascade="all, delete-orphan")

    __table_args__ = (
        *owned_checks("study_site"),
        CheckConstraint(E.check_in("status", E.STUDY_SITE_STATUS), name="ck_study_site_status"),
        CheckConstraint(
            "COALESCE(target_enrollment, 0) >= 0 AND COALESCE(screened, 0) >= 0 AND COALESCE(randomized, 0) >= 0 "
            "AND COALESCE(screen_failed, 0) >= 0 AND COALESCE(discontinued, 0) >= 0 AND COALESCE(major_deviations, 0) >= 0",
            name="ck_study_site_counts",
        ),
        UniqueConstraint("study_id", "site_id", "organization_id", name="uq_study_site", postgresql_nulls_not_distinct=True),
    )


class StudySiteRevision(Owned, Base):
    """NFR-04 audit trail: every change of milestones/metrics keeps the previous values."""

    __tablename__ = "study_site_revision"

    id: Mapped[int] = mapped_column(primary_key=True)
    study_site_id: Mapped[int] = mapped_column(ForeignKey("study_site.id", ondelete="CASCADE"), index=True)
    old_values: Mapped[dict] = mapped_column(JSONB)
    new_values: Mapped[dict] = mapped_column(JSONB)

    __table_args__ = (*owned_checks("study_site_revision"),)


class StudyRole(Owned, Base):
    __tablename__ = "study_role"

    id: Mapped[int] = mapped_column(primary_key=True)
    study_site_id: Mapped[int] = mapped_column(ForeignKey("study_site.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)

    study_site: Mapped[StudySite] = relationship(back_populates="roles")
    person: Mapped[Person] = relationship()

    __table_args__ = (
        *owned_checks("study_role"),
        CheckConstraint(E.check_in("role", E.STAFF_ROLE), name="ck_study_role_role"),
        CheckConstraint("end_date IS NULL OR start_date IS NULL OR end_date >= start_date", name="ck_study_role_dates"),
    )


class Rating(Owned, Base):
    """Never updated or deleted: a correction is a new row with replaces_id (the old one drops out of averages)."""

    __tablename__ = "rating"

    id: Mapped[int] = mapped_column(primary_key=True)
    study_site_id: Mapped[int] = mapped_column(ForeignKey("study_site.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)  # NULL = site rating
    dimension: Mapped[str] = mapped_column(String(30))
    score: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(String(280))
    replaces_id: Mapped[int | None] = mapped_column(ForeignKey("rating.id", ondelete="SET NULL"), unique=True)

    study_site: Mapped[StudySite] = relationship(back_populates="ratings")

    __table_args__ = (
        *owned_checks("rating"),
        CheckConstraint(E.check_in("dimension", E.RATING_DIMENSION), name="ck_rating_dimension"),
        CheckConstraint("score BETWEEN 1 AND 5", name="ck_rating_score"),
    )


class ComplianceFlag(Owned, Base):
    __tablename__ = "compliance_flag"

    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("site.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20))
    severity: Mapped[str | None] = mapped_column(String(10))
    found_on: Mapped[date] = mapped_column(Date)
    resolved_on: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        *owned_checks("compliance_flag"),
        CheckConstraint("site_id IS NOT NULL OR person_id IS NOT NULL", name="ck_compliance_target"),
        CheckConstraint(E.check_in("type", E.COMPLIANCE_TYPE), name="ck_compliance_type"),
        CheckConstraint(E.check_in("severity", E.SEVERITY), name="ck_compliance_severity"),
        CheckConstraint("resolved_on IS NULL OR resolved_on >= found_on", name="ck_compliance_dates"),
    )


# ------------------------------------------------------------------ FR-10 shortlists
class Shortlist(Owned, Base):
    """A saved list of sites for a study, with the search profile that produced it (to repeat the search)."""

    __tablename__ = "shortlist"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text)
    indication_id: Mapped[int | None] = mapped_column(ForeignKey("indication.id", ondelete="SET NULL"), index=True)
    search_profile: Mapped[dict] = mapped_column(JSONB, default=dict)

    indication: Mapped[Indication | None] = relationship()
    items: Mapped[list["ShortlistItem"]] = relationship(back_populates="shortlist", cascade="all, delete-orphan",
                                                        order_by="ShortlistItem.position")

    __table_args__ = (*owned_checks("shortlist"),)


class ShortlistItem(Owned, Base):
    __tablename__ = "shortlist_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    shortlist_id: Mapped[int] = mapped_column(ForeignKey("shortlist.id", ondelete="CASCADE"), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("site.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str | None] = mapped_column(Text)
    snapshot: Mapped[dict | None] = mapped_column(JSONB)  # search result for the site when it was added

    shortlist: Mapped[Shortlist] = relationship(back_populates="items")
    site: Mapped[Site] = relationship()

    __table_args__ = (*owned_checks("shortlist_item"), UniqueConstraint("shortlist_id", "site_id", name="uq_shortlist_site"))


# tables whose rows carry organization_id (used by tenancy.py and tests)
OWNED_MODELS = [Person, Employer, InstitutionAlias, Site, SiteIndication, SiteStaff, PersonIndication, Qualification,
                Study, StudySite, StudySiteRevision, StudyRole, Rating, ComplianceFlag, Shortlist, ShortlistItem]
# children that inherit visibility from person
PERSON_CHILDREN = [Employment, Education, PersonSkill]
