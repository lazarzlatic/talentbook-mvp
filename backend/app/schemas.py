from datetime import date

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- reference data ----------
class EmployerIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    industry: str | None = None
    location: str | None = None
    website: str | None = None


class EmployerOut(ORM, EmployerIn):
    id: int


class EmployerListItem(EmployerOut):
    people_count: int
    current_count: int


class SchoolIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    location: str | None = None


class SchoolOut(ORM, SchoolIn):
    id: int


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: str | None = None


class SkillOut(ORM, SkillIn):
    id: int


class SkillListItem(SkillOut):
    people_count: int


# ---------- profile parts ----------
class EmploymentIn(BaseModel):
    """Pass employer_id, or employer_name to find-or-create the employer."""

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
    employer: EmployerOut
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


# ---------- person ----------
class PersonIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    headline: str | None = None
    email: str | None = None
    location: str | None = None
    summary: str | None = None


class PersonOut(ORM, PersonIn):
    id: int


class PersonProfile(PersonOut):
    employments: list[EmploymentOut]
    educations: list[EducationOut]
    skills: list[PersonSkillOut]
    total_experience_months: int


class MatchedSkill(BaseModel):
    name: str
    level: int


class PersonSearchItem(BaseModel):
    id: int
    first_name: str
    last_name: str
    headline: str | None
    location: str | None
    current_title: str | None
    current_employer: str | None
    total_experience_months: int
    matched_skills: list[MatchedSkill]
    top_skills: list[MatchedSkill]
    score: float


class SearchResult(BaseModel):
    total: int
    items: list[PersonSearchItem]


class EmployerAlumnus(BaseModel):
    person_id: int
    name: str
    title: str
    start_date: date
    end_date: date | None
    months: int


class EmployerDetail(EmployerOut):
    people: list[EmployerAlumnus]
