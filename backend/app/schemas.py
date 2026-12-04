from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Role = Literal["PI", "SUB_I", "CRC", "STUDY_NURSE", "PHARMACIST"]
UserRole = Literal["APP_ADMIN", "CRO_ADMIN"]
Availability = Literal["AVAILABLE", "LIMITED", "NOT_AVAILABLE"]
QualType = Literal["GCP", "LICENSE", "IATA", "OTHER"]
EmployerKind = Literal["HEALTHCARE_INSTITUTION", "COMPANY", "OTHER"]
ConsentBasis = Literal["CONSENT", "LEGITIMATE_INTEREST"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class OwnedOut(ORM):
    """Visibility/provenance fields shown on every tenant row (UI: 'Zajedničko', 'DEMO' badges)."""

    organization_id: int | None
    data_source: str


# ------------------------------------------------------------------ auth, organizations, users
class LoginIn(BaseModel):
    email: str
    password: str

    model_config = ConfigDict(json_schema_extra={"examples": [{"email": "admin@talentbook.local", "password": "…"}]})


class OrganizationIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: Literal["CRO"] = "CRO"
    country: str | None = None
    is_active: bool = True


class OrganizationOut(ORM, OrganizationIn):
    id: int


class UserIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    role: UserRole
    organization_id: int | None = None
    is_active: bool = True
    password: str | None = Field(None, min_length=8, description="Required when creating a user")

    @model_validator(mode="after")
    def check_org(self):
        if self.role == "CRO_ADMIN" and not self.organization_id:
            raise ValueError("CRO_ADMIN must belong to an organization")
        if self.role == "APP_ADMIN" and self.organization_id:
            raise ValueError("APP_ADMIN has no organization")
        return self


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    organization_id: int | None
    is_active: bool
    last_login_at: datetime | None


class MeOut(UserOut):
    organization: OrganizationOut | None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: MeOut


# ------------------------------------------------------------------ catalogs
class AreaIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    mkb_ranges: list[str] = Field(default_factory=list, examples=[["C00-D48"]])

    @field_validator("mkb_ranges")
    @classmethod
    def check_ranges(cls, v: list[str]) -> list[str]:
        from .catalogs import valid_range

        v = [r.strip().upper() for r in v if r.strip()]
        bad = [r for r in v if not valid_range(r)]
        if bad:
            raise ValueError(f"Invalid MKB-10 range(s): {', '.join(bad)} (expected e.g. C00-D48)")
        return v


class AreaOut(ORM, AreaIn):
    id: int


class AreaListItem(AreaOut):
    indication_count: int


class AreaRef(ORM):
    id: int
    name: str


class IndicationOut(ORM):
    id: int
    code: str
    name: str = Field(validation_alias="name_sr_latn")
    name_sr: str
    chapter: str | None
    therapeutic_area: AreaRef | None


class ImportRunOut(ORM):
    id: int
    source: str
    source_file: str | None
    started_at: datetime
    finished_at: datetime | None
    created: int
    updated: int
    skipped: int
    errors: list


class SchoolIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    location: str | None = None


class SchoolOut(ORM, SchoolIn):
    id: int


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: str | None = Field(None, examples=["procedure", "system"])


class SkillOut(ORM, SkillIn):
    id: int


class SkillListItem(SkillOut):
    people_count: int


# ------------------------------------------------------------------ employers / institutions
class EmployerIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: EmployerKind = "HEALTHCARE_INSTITUTION"
    industry: str | None = None
    location: str | None = None
    city: str | None = None
    country: str | None = None
    is_public: bool | None = None
    website: str | None = None
    organization_id: int | None = Field(None, description="APP_ADMIN only; ignored for CRO_ADMIN")


class EmployerRef(ORM):
    id: int
    name: str
    kind: str
    city: str | None


class EmployerOut(OwnedOut):
    id: int
    name: str
    kind: str
    industry: str | None
    location: str | None
    city: str | None
    country: str | None
    is_public: bool | None
    website: str | None


class EmployerListItem(EmployerOut):
    people_count: int
    current_count: int
    site_count: int


class EmployerAlumnus(BaseModel):
    person_id: int
    name: str
    title: str
    start_date: date
    end_date: date | None
    months: int


class SiteRef(ORM):
    id: int
    name: str
    city: str | None


class EmployerDetail(EmployerOut):
    people: list[EmployerAlumnus]
    sites: list[SiteRef]


# ------------------------------------------------------------------ sites
class SiteIn(BaseModel):
    employer_id: int | None = None
    employer_name: str | None = Field(None, description="Institution name; created (as HEALTHCARE_INSTITUTION) if missing")
    name: str = Field(min_length=1, max_length=250, examples=["Klinika za pulmologiju"])
    city: str | None = None
    country: str | None = "Srbija"
    equipment: list[str] = Field(default_factory=list, examples=[["-80°C zamrzivač", "centrifuga", "EKG"]])
    ec_turnaround_days: int | None = Field(None, ge=0, le=730)
    contract_turnaround_days: int | None = Field(None, ge=0, le=730)
    notes: str | None = None
    organization_id: int | None = Field(None, description="APP_ADMIN only; ignored for CRO_ADMIN")

    @model_validator(mode="after")
    def check(self):
        if not self.employer_id and not (self.employer_name or "").strip():
            raise ValueError("employer_id or employer_name is required")
        self.equipment = sorted({e.strip() for e in self.equipment if e.strip()})
        return self


class SiteIndicationIn(BaseModel):
    indication_id: int | None = None
    code: str | None = Field(None, examples=["C34"])
    patients_per_year: int | None = Field(None, ge=0)
    source: Literal["SELF_REPORTED", "VERIFIED"] = "SELF_REPORTED"

    @model_validator(mode="after")
    def check(self):
        if not self.indication_id and not self.code:
            raise ValueError("indication_id or code is required")
        return self


class SiteIndicationOut(OwnedOut):
    id: int
    indication: IndicationOut
    patients_per_year: int | None
    source: str


class PersonRef(ORM):
    id: int
    first_name: str
    last_name: str
    title: str | None
    specialty: str | None
    data_source: str


class StaffIn(BaseModel):
    person_id: int
    role: Role
    start_date: date
    end_date: date | None = None
    research_fte: float | None = Field(None, ge=0, le=1)
    is_backup: bool = False

    @model_validator(mode="after")
    def check(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class StaffUpdate(BaseModel):
    role: Role
    start_date: date
    end_date: date | None = None
    research_fte: float | None = Field(None, ge=0, le=1)
    is_backup: bool = False

    @model_validator(mode="after")
    def check(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class StaffOut(OwnedOut):
    id: int
    site_id: int
    person: PersonRef
    role: str
    start_date: date
    end_date: date | None
    research_fte: float | None
    is_backup: bool
    tenure_months: int
    has_backup: bool  # another active person in the same role at this site
    gcp_valid: bool


class SiteOut(OwnedOut):
    id: int
    name: str
    employer: EmployerRef
    city: str | None
    country: str | None
    equipment: list[str]
    ec_turnaround_days: int | None
    contract_turnaround_days: int | None
    notes: str | None


class SiteListItem(SiteOut):
    current_staff: int
    roles_present: list[str]
    indication_count: int


class SiteProfile(SiteOut):
    indications: list[SiteIndicationOut]
    staff_current: list[StaffOut]
    staff_past: list[StaffOut]
    missing_roles: list[str]
    studies: list["SiteStudyRow"] = []
    experience: list["AreaExperience"] = []
    compliance: list["ComplianceOut"] = []
    ratings: list["DimensionSummaryOut"] = []


# ------------------------------------------------------------------ person parts
class EmploymentIn(BaseModel):
    employer_id: int | None = None
    employer_name: str | None = None
    title: str = Field(min_length=1, max_length=200)
    start_date: date
    end_date: date | None = None
    description: str | None = None

    @model_validator(mode="after")
    def check(self):
        if not self.employer_id and not (self.employer_name or "").strip():
            raise ValueError("employer_id or employer_name is required")
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must be after start_date")
        return self


class EmploymentOut(ORM):
    id: int
    employer: EmployerRef
    title: str
    start_date: date
    end_date: date | None
    description: str | None
    months: int


class EducationIn(BaseModel):
    school_id: int | None = None
    school_name: str | None = None
    degree: str | None = None
    field_of_study: str | None = None
    start_year: int | None = None
    end_year: int | None = None

    @model_validator(mode="after")
    def check(self):
        if not self.school_id and not (self.school_name or "").strip():
            raise ValueError("school_id or school_name is required")
        return self


class EducationOut(ORM):
    id: int
    school: SchoolOut
    degree: str | None
    field_of_study: str | None
    start_year: int | None
    end_year: int | None


class PersonSkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    level: int = Field(3, ge=1, le=5)
    years: int | None = Field(None, ge=0, le=60)


class PersonSkillOut(BaseModel):
    skill_id: int
    name: str
    category: str | None
    level: int
    years: int | None


class QualificationIn(BaseModel):
    type: QualType
    name: str | None = Field(None, examples=["ICH GCP E6(R3)"])
    issued_on: date | None = None
    expires_on: date | None = None
    issuer: str | None = None

    @model_validator(mode="after")
    def check(self):
        if self.issued_on and self.expires_on and self.expires_on < self.issued_on:
            raise ValueError("expires_on must be on or after issued_on")
        return self


class QualificationOut(OwnedOut):
    id: int
    type: str
    name: str | None
    issued_on: date | None
    expires_on: date | None
    issuer: str | None
    status: Literal["VALID", "EXPIRING", "EXPIRED", "NO_EXPIRY"]  # EXPIRING = within 60 days


class AvailabilityIn(BaseModel):
    availability_status: Availability
    max_new_studies: int | None = Field(None, ge=0, le=50)


class AvailabilityOut(BaseModel):
    status: str | None
    max_new_studies: int | None
    updated_at: date | None
    unconfirmed: bool  # older than 90 days or never confirmed


class PersonIndicationIn(BaseModel):
    indication_id: int | None = None
    code: str | None = None
    years: int | None = Field(None, ge=0, le=60)

    @model_validator(mode="after")
    def check(self):
        if not self.indication_id and not self.code:
            raise ValueError("indication_id or code is required")
        return self


class PersonIndicationOut(ORM):
    id: int
    indication: IndicationOut
    years: int | None


class SiteRoleOut(BaseModel):
    id: int
    site: SiteRef
    employer: EmployerRef
    role: str
    start_date: date
    end_date: date | None
    research_fte: float | None
    is_backup: bool
    tenure_months: int


# ------------------------------------------------------------------ person
class PersonIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    title: str | None = Field(None, examples=["dr", "prim. dr", "prof. dr"])
    specialty: str | None = None
    subspecialty: str | None = None
    headline: str | None = None
    email: str | None = None
    location: str | None = None
    summary: str | None = None
    languages: list[str] = Field(default_factory=list, examples=[["sr", "en"]])
    consent_basis: ConsentBasis = "LEGITIMATE_INTEREST"
    consent_date: date | None = None
    visible_to_cro: bool = True
    organization_id: int | None = Field(None, description="APP_ADMIN only; ignored for CRO_ADMIN")

    @field_validator("languages")
    @classmethod
    def norm_lang(cls, v: list[str]) -> list[str]:
        return sorted({x.strip().lower() for x in v if x.strip()})


class PersonOut(OwnedOut):
    id: int
    first_name: str
    last_name: str
    title: str | None
    specialty: str | None
    subspecialty: str | None
    headline: str | None
    email: str | None
    location: str | None
    summary: str | None
    languages: list[str]
    consent_basis: str
    consent_date: date | None
    visible_to_cro: bool


class PersonProfile(PersonOut):
    employments: list[EmploymentOut]
    educations: list[EducationOut]
    skills: list[PersonSkillOut]
    qualifications: list[QualificationOut]
    indications: list[PersonIndicationOut]
    site_roles: list[SiteRoleOut]
    availability: AvailabilityOut
    gcp_valid: bool
    gcp_expiring: bool
    total_experience_months: int
    studies: list["StudyParticipation"] = []
    active_studies: int = 0
    compliance: list["ComplianceOut"] = []
    ratings: list["DimensionSummaryOut"] = []
    debarred: bool = False


class MatchedSkill(BaseModel):
    name: str
    level: int


class CurrentRole(BaseModel):
    site_id: int
    site_name: str
    city: str | None
    role: str
    is_backup: bool
    tenure_months: int


class PersonSearchItem(BaseModel):
    id: int
    first_name: str
    last_name: str
    title: str | None
    specialty: str | None
    headline: str | None
    location: str | None
    data_source: str
    organization_id: int | None
    current_title: str | None
    current_employer: str | None
    total_experience_months: int
    matched_skills: list[MatchedSkill]
    top_skills: list[MatchedSkill]
    score: float
    current_roles: list[CurrentRole] = []
    areas: list[str] = []
    gcp_valid: bool = False
    gcp_expiring: bool = False
    availability: str | None = None
    availability_unconfirmed: bool = True


class SearchResult(BaseModel):
    total: int
    items: list[PersonSearchItem]


# ------------------------------------------------------------------ studies (iteration 2)
Phase = Literal["I", "II", "III", "IV"]
StudySiteStatus = Literal["IDENTIFIED", "FEASIBILITY", "QUALIFIED", "SELECTED", "NOT_SELECTED", "START_UP",
                          "ACTIVATED", "ENROLLING", "FOLLOW_UP", "CLOSED", "HALTED"]
Dimension = Literal["RESPONSIVENESS", "COMMUNICATION", "TIMELINESS", "DATA_QUALITY", "PROTOCOL_ADHERENCE", "COMMITMENT"]


class StudyIn(BaseModel):
    title: str = Field(min_length=1, examples=["Randomizovana studija faze 3 u HOBP"])
    protocol_code: str | None = None
    public_id: str | None = Field(None, description="NCT number or ALIMS request number")
    sponsor_name: str | None = None
    cro_name: str | None = None
    phase: Phase | None = None
    indication_id: int | None = None
    indication_code: str | None = Field(None, examples=["J44"])
    submitted_on: date | None = None
    start_date: date | None = None
    end_date: date | None = None
    is_confidential: bool = False
    organization_id: int | None = Field(None, description="APP_ADMIN only; ignored for CRO_ADMIN")


class StudyOut(OwnedOut):
    """For a confidential study seen by someone who did not enter it, only area, phase and year are filled."""

    id: int
    title: str
    protocol_code: str | None
    public_id: str | None
    sponsor_name: str | None
    cro_name: str | None
    phase: str | None
    phase_label: str | None
    indication: IndicationOut | None
    therapeutic_area: AreaRef | None
    conditions: list[str]
    public_status: str | None
    submitted_on: date | None
    start_date: date | None
    end_date: date | None
    year: int | None
    is_confidential: bool
    masked: bool
    source_ref: str | None


class StudyListItem(StudyOut):
    site_count: int


class StudyList(BaseModel):
    total: int
    items: list[StudyListItem]


class Derived(BaseModel):
    enrollment_ratio: float | None
    retention_rate: float | None
    deviation_rate: float | None
    days_to_activation: int | None
    days_to_first_patient: int | None
    feasibility_response_days: int | None


class StudySiteIn(BaseModel):
    site_id: int | None = None
    status: StudySiteStatus = "IDENTIFIED"
    feasibility_sent_on: date | None = None
    feasibility_returned_on: date | None = None
    selected_on: date | None = None
    activated_on: date | None = None
    first_patient_on: date | None = None
    last_patient_on: date | None = None
    closed_on: date | None = None
    target_enrollment: int | None = Field(None, ge=0)
    screened: int | None = Field(None, ge=0)
    randomized: int | None = Field(None, ge=0)
    screen_failed: int | None = Field(None, ge=0)
    discontinued: int | None = Field(None, ge=0)
    major_deviations: int | None = Field(None, ge=0)
    avg_query_response_days: float | None = Field(None, ge=0)

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "site_id": 1, "status": "ENROLLING", "selected_on": "2025-03-01", "activated_on": "2025-05-15",
        "first_patient_on": "2025-06-02", "target_enrollment": 12, "screened": 15, "randomized": 10,
        "screen_failed": 5, "discontinued": 1, "major_deviations": 0, "avg_query_response_days": 3.5}]})


class StudyRoleIn(BaseModel):
    person_id: int
    role: Role
    start_date: date | None = None
    end_date: date | None = None


class StudyRoleOut(OwnedOut):
    id: int
    person: PersonRef
    role: str
    start_date: date | None
    end_date: date | None


class RatingIn(BaseModel):
    person_id: int | None = Field(None, description="Empty = rating of the site")
    dimension: Dimension
    score: int = Field(ge=1, le=5)
    comment: str | None = Field(None, max_length=280)
    replaces_id: int | None = Field(None, description="Correction: id of the rating this one replaces")


class RatingOut(OwnedOut):
    id: int
    study_site_id: int
    person_id: int | None
    dimension: str
    score: int
    comment: str | None
    replaces_id: int | None
    created_by: int | None
    created_at: datetime
    replaced: bool = False


class DimensionSummaryOut(BaseModel):
    dimension: str
    average: float | None  # null until at least 3 ratings
    count: int


class RatingsOut(BaseModel):
    summary: list[DimensionSummaryOut]
    items: list[RatingOut]


class StudySiteSummary(OwnedOut):
    id: int
    status: str
    site: SiteRef
    employer: EmployerRef
    selected_on: date | None
    activated_on: date | None
    first_patient_on: date | None
    target_enrollment: int | None
    randomized: int | None
    derived: Derived


class StudySiteOut(StudySiteSummary):
    study: StudyOut
    feasibility_sent_on: date | None
    feasibility_returned_on: date | None
    last_patient_on: date | None
    closed_on: date | None
    screened: int | None
    screen_failed: int | None
    discontinued: int | None
    major_deviations: int | None
    avg_query_response_days: float | None
    roles: list[StudyRoleOut]
    ratings: RatingsOut
    is_public: bool


class StudyDetail(StudyOut):
    sites: list[StudySiteSummary]


class ComplianceIn(BaseModel):
    site_id: int | None = None
    person_id: int | None = None
    type: Literal["AUDIT_FINDING", "INSPECTION_483", "WARNING_LETTER", "DEBARMENT", "OTHER"]
    severity: Literal["MINOR", "MAJOR", "CRITICAL"] | None = None
    found_on: date
    resolved_on: date | None = None
    note: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def check(self):
        if not self.site_id and not self.person_id:
            raise ValueError("site_id or person_id is required")
        if self.resolved_on and self.resolved_on < self.found_on:
            raise ValueError("resolved_on must be on or after found_on")
        return self


class ComplianceOut(OwnedOut):
    id: int
    site_id: int | None
    person_id: int | None
    type: str
    severity: str | None
    found_on: date
    resolved_on: date | None
    note: str | None
    active: bool = False


class StudyParticipation(BaseModel):
    """A person's role on a study (person profile)."""

    id: int
    role: str
    start_date: date | None
    end_date: date | None
    study_site_id: int
    status: str
    study: StudyOut
    site: SiteRef


class AreaExperience(BaseModel):
    area: str | None
    public_studies: int
    own_studies: int


class UnmappedStudy(BaseModel):
    id: int
    public_id: str | None
    title: str
    conditions: list[str]
    data_source: str


class SiteStudyRow(StudySiteSummary):
    study: StudyOut


SiteProfile.model_rebuild()
PersonProfile.model_rebuild()


# ------------------------------------------------------------------ FR-08 "Nađi tim"
class SiteSearchIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "indication_id": 1234, "phase": "III", "country": "Srbija", "city": "Beograd", "patients_needed": 12,
        "required_roles": ["PI", "CRC", "STUDY_NURSE"], "required_equipment": ["zamrzivač -80°C"],
        "required_skills": ["Medidata Rave"], "languages": ["en"],
        "weights": {"patients": 30, "experience": 20, "performance": 20, "capacity": 10, "startup": 10, "cooperation": 10},
        "limit": 20, "offset": 0,
    }]})

    indication_id: int
    phase: Literal["I", "II", "III", "IV"] | None = None
    country: str | None = None
    city: str | None = None
    patients_needed: int | None = Field(None, ge=1, le=10000)
    required_roles: list[Literal["PI", "SUB_I", "CRC", "STUDY_NURSE", "PHARMACIST"]] = Field(default_factory=lambda: ["PI", "CRC"])
    required_equipment: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    weights: dict[str, float] | None = None
    limit: int = Field(20, ge=1, le=200)
    offset: int = Field(0, ge=0)


class SearchBadge(BaseModel):
    code: str
    label: str
    tone: str


class ScorePart(BaseModel):
    key: str
    label: str
    weight: float
    score: float | None = Field(description="0..1, null = no data (part left out, weights redistributed)")
    has_data: bool
    points: float | None = Field(description="Points this part adds to the 0–100 total")
    detail: str


class TeamMember(BaseModel):
    role: str
    person_id: int
    name: str
    is_backup: bool
    tenure_months: int
    gcp_valid: bool
    data_source: str


class SearchPI(BaseModel):
    id: int
    name: str
    specialty: str | None
    data_source: str
    studies_in_indication: int
    studies_in_area: int
    active_studies: int
    availability: str | None
    gcp_valid: bool
    gcp_expiring: bool


class SiteSearchItem(BaseModel):
    site: SiteRef
    employer: EmployerRef
    pi: SearchPI
    team: list[TeamMember]
    patients_per_year: int | None
    score: float
    parts: list[ScorePart]
    missing_parts: list[str]
    missing_roles: list[str]
    badges: list[SearchBadge]


class Exclusion(BaseModel):
    code: str
    label: str
    count: int


class SiteSearchOut(BaseModel):
    total: int
    weights: dict[str, float]
    excluded: list[Exclusion]
    items: list[SiteSearchItem]


class SearchOptions(BaseModel):
    equipment: list[str]
    weights: dict[str, float]
    weight_labels: dict[str, str]


# ------------------------------------------------------------------ FR-10 shortlists
class ShortlistIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "name": "NSCLC faza III – Srbija", "note": "Za sponzora do petka",
        "search_profile": {"indication_id": 1234, "phase": "III", "required_roles": ["PI", "CRC"], "patients_needed": 10},
    }]})

    name: str = Field(min_length=1, max_length=200)
    note: str | None = Field(None, max_length=2000)
    search_profile: SiteSearchIn = Field(description="Search input that produced the list (repeatable)")
    organization_id: int | None = Field(None, description="APP_ADMIN only; ignored for CRO_ADMIN")


class ShortlistUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    note: str | None = Field(None, max_length=2000)


class ShortlistItemIn(BaseModel):
    site_id: int
    note: str | None = Field(None, max_length=1000)


class ShortlistItemNote(BaseModel):
    note: str | None = Field(None, max_length=1000)


class ShortlistOut(OwnedOut):
    id: int
    name: str
    note: str | None
    indication: IndicationOut | None
    search_profile: dict
    created_at: datetime
    item_count: int = 0


class ShortlistItemOut(OwnedOut):
    id: int
    site: SiteRef
    employer: EmployerRef
    position: int
    note: str | None
    passes_filters: bool = Field(description="False when the site no longer passes the hard filters of the saved profile")
    result: SiteSearchItem | None = Field(description="Current search result for the site (or the snapshot from when it was added)")
    from_snapshot: bool


class ShortlistDetail(ShortlistOut):
    items: list[ShortlistItemOut]
