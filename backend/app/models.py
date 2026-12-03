from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Person(Base):
    __tablename__ = "person"

    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    headline: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(200), unique=True)
    location: Mapped[str | None] = mapped_column(String(120))
    summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    employments: Mapped[list["Employment"]] = relationship(
        back_populates="person", cascade="all, delete-orphan", order_by="Employment.start_date.desc()"
    )
    educations: Mapped[list["Education"]] = relationship(
        back_populates="person", cascade="all, delete-orphan", order_by="Education.end_year.desc().nullsfirst()"
    )
    skills: Mapped[list["PersonSkill"]] = relationship(back_populates="person", cascade="all, delete-orphan")


class Employer(Base):
    __tablename__ = "employer"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    industry: Mapped[str | None] = mapped_column(String(120))
    location: Mapped[str | None] = mapped_column(String(120))
    website: Mapped[str | None] = mapped_column(String(200))

    employments: Mapped[list["Employment"]] = relationship(back_populates="employer")

    __table_args__ = (Index("uq_employer_name_ci", func.lower(name), unique=True),)


class Employment(Base):
    __tablename__ = "employment"

    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), index=True)
    employer_id: Mapped[int] = mapped_column(ForeignKey("employer.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)  # NULL = current job
    description: Mapped[str | None] = mapped_column(Text)

    person: Mapped[Person] = relationship(back_populates="employments")
    employer: Mapped[Employer] = relationship(back_populates="employments")

    __table_args__ = (CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_employment_dates"),)


class School(Base):
    __tablename__ = "school"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(120))

    educations: Mapped[list["Education"]] = relationship(back_populates="school")

    __table_args__ = (Index("uq_school_name_ci", func.lower(name), unique=True),)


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
    school: Mapped[School] = relationship(back_populates="educations")


class Skill(Base):
    __tablename__ = "skill"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str | None] = mapped_column(String(80))

    people: Mapped[list["PersonSkill"]] = relationship(back_populates="skill")

    __table_args__ = (Index("uq_skill_name_ci", func.lower(name), unique=True),)


class PersonSkill(Base):
    __tablename__ = "person_skill"

    person_id: Mapped[int] = mapped_column(ForeignKey("person.id", ondelete="CASCADE"), primary_key=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skill.id", ondelete="CASCADE"), primary_key=True, index=True)
    level: Mapped[int] = mapped_column(SmallInteger, default=3)  # 1 = beginner … 5 = expert
    years: Mapped[int | None] = mapped_column(SmallInteger)

    person: Mapped[Person] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship(back_populates="people")

    __table_args__ = (CheckConstraint("level BETWEEN 1 AND 5", name="ck_person_skill_level"),)
