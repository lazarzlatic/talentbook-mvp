"""Demo data. Run: python -m app.seed  (add --reset to wipe and reseed)."""

import random
import sys
from datetime import date

from sqlalchemy import func, select

from .db import Base, SessionLocal, engine
from .models import Education, Employer, Employment, Person, PersonSkill, School, Skill

rnd = random.Random(42)

FIRST = ["Marko", "Jelena", "Nikola", "Ana", "Stefan", "Milica", "Luka", "Ivana", "Nemanja", "Teodora",
         "Aleksandar", "Jovana", "Filip", "Marija", "Uroš", "Katarina", "Vuk", "Sara", "Dušan", "Tamara",
         "Petar", "Mina", "Đorđe", "Nina", "Miloš", "Anja", "Lazar", "Tijana", "Ognjen", "Maja"]
LAST = ["Petrović", "Jovanović", "Nikolić", "Marković", "Đorđević", "Stojanović", "Ilić", "Stanković",
        "Pavlović", "Milošević", "Kostić", "Popović", "Simić", "Lukić", "Todorović", "Savić", "Ristić", "Mitrović"]
CITIES = ["Beograd", "Novi Sad", "Niš", "Kragujevac", "Subotica", "Remote"]

EMPLOYERS = [
    ("Nordwave Software", "Software services", "Beograd"),
    ("Danube Digital", "Software services", "Novi Sad"),
    ("FinCore Labs", "Fintech", "Beograd"),
    ("MedTrack Systems", "Healthtech", "Niš"),
    ("CloudForge", "Cloud & DevOps", "Remote"),
    ("RetailOne", "E-commerce", "Beograd"),
    ("AgroSense", "Agritech", "Novi Sad"),
    ("PixelPeak Studio", "Game development", "Beograd"),
    ("Telekom Data Center", "Telecom", "Beograd"),
    ("BalkanBank", "Banking", "Beograd"),
    ("Quantica AI", "AI / ML", "Remote"),
    ("LogiChain", "Logistics", "Kragujevac"),
    ("EduSpark", "Edtech", "Novi Sad"),
    ("SecureGrid", "Cybersecurity", "Niš"),
]
SCHOOLS = [
    ("Elektrotehnički fakultet, Univerzitet u Beogradu", "Beograd"),
    ("Fakultet tehničkih nauka, Univerzitet u Novom Sadu", "Novi Sad"),
    ("Elektronski fakultet, Univerzitet u Nišu", "Niš"),
    ("Prirodno-matematički fakultet, Univerzitet u Novom Sadu", "Novi Sad"),
    ("Matematički fakultet, Univerzitet u Beogradu", "Beograd"),
    ("Fakultet organizacionih nauka, Univerzitet u Beogradu", "Beograd"),
    ("Ekonomski fakultet, Univerzitet u Beogradu", "Beograd"),
    ("Fakultet inženjerskih nauka, Univerzitet u Kragujevcu", "Kragujevac"),
]
FIELDS = ["Računarstvo i informatika", "Softversko inženjerstvo", "Informacioni sistemi", "Matematika",
          "Elektrotehnika", "Menadžment"]

# role -> (headline title ladder, core skills, optional skills)
ROLES = {
    "backend": (["Junior Backend Developer", "Backend Developer", "Senior Backend Developer", "Lead Backend Engineer"],
                ["SQL", "PostgreSQL", "REST API", "Git"],
                ["Python", "FastAPI", "Django", "Java", "Spring Boot", "C#", ".NET", "Node.js", "Go", "Redis",
                 "Kafka", "Docker", "Microservices"]),
    "frontend": (["Junior Frontend Developer", "Frontend Developer", "Senior Frontend Developer", "Frontend Lead"],
                 ["JavaScript", "TypeScript", "HTML/CSS", "Git"],
                 ["React", "Angular", "Vue.js", "Next.js", "Material UI", "Redux", "Figma", "Jest"]),
    "devops": (["DevOps Engineer", "Senior DevOps Engineer", "Platform Engineer", "Head of Platform"],
               ["Linux", "Docker", "CI/CD", "Git"],
               ["Kubernetes", "Terraform", "AWS", "Azure", "GCP", "Ansible", "Prometheus", "GitHub Actions",
                "Python", "Bash"]),
    "qa": (["QA Engineer", "Test Automation Engineer", "Senior QA Automation Engineer", "QA Lead"],
           ["Manual Testing", "Test Automation", "Jira"],
           ["Selenium", "Playwright", "Cypress", "Java", "Python", "Postman", "JMeter", "CI/CD", "SQL"]),
    "data": (["Data Analyst", "Data Engineer", "Senior Data Engineer", "ML Engineer"],
             ["SQL", "Python"],
             ["Pandas", "Spark", "Airflow", "dbt", "Power BI", "Machine Learning", "PyTorch", "PostgreSQL", "AWS"]),
    "product": (["Business Analyst", "Product Owner", "Senior Product Manager", "Head of Product"],
                ["Agile", "Scrum", "Jira", "Stakeholder Management"],
                ["Product Discovery", "Roadmapping", "SQL", "Figma", "Confluence", "Data Analysis"]),
}
CATEGORY = {
    **{k: "Language" for k in ["Python", "Java", "C#", "JavaScript", "TypeScript", "Go", "Bash", "SQL", "HTML/CSS"]},
    **{k: "Framework" for k in ["FastAPI", "Django", "Spring Boot", ".NET", "Node.js", "React", "Angular", "Vue.js",
                                "Next.js", "Material UI", "Redux", "Pandas", "Spark", "PyTorch", "dbt"]},
    **{k: "Cloud & DevOps" for k in ["Docker", "Kubernetes", "Terraform", "AWS", "Azure", "GCP", "Ansible",
                                     "Prometheus", "GitHub Actions", "CI/CD", "Linux", "Airflow"]},
    **{k: "Data" for k in ["PostgreSQL", "Redis", "Kafka", "Power BI", "Machine Learning", "Data Analysis"]},
    **{k: "Testing" for k in ["Manual Testing", "Test Automation", "Selenium", "Playwright", "Cypress", "Postman",
                              "JMeter", "Jest"]},
    **{k: "Product & Process" for k in ["Agile", "Scrum", "Jira", "Stakeholder Management", "Product Discovery",
                                        "Roadmapping", "Confluence", "Figma"]},
}


def seed(reset: bool = False) -> None:
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Person)):
            print("Database already has data – use --reset to reseed.")
            return

        employers = [Employer(name=n, industry=i, location=l) for n, i, l in EMPLOYERS]
        schools = [School(name=n, location=l) for n, l in SCHOOLS]
        db.add_all(employers + schools)
        skills: dict[str, Skill] = {}

        def skill(name: str) -> Skill:
            if name not in skills:
                skills[name] = Skill(name=name, category=CATEGORY.get(name))
                db.add(skills[name])
            return skills[name]

        used_emails: set[str] = set()
        for _ in range(60):
            role = rnd.choice(list(ROLES))
            ladder, core, optional = ROLES[role]
            first, last = rnd.choice(FIRST), rnd.choice(LAST)
            email = f"{first}.{last}".lower().translate(str.maketrans("šđčćž", "sdccz")) + "@example.com"
            while email in used_emails:
                email = email.replace("@", f"{rnd.randint(1, 99)}@")
            used_emails.add(email)

            career_start_year = rnd.randint(2008, 2023)
            grad_year = career_start_year - rnd.choice([0, 0, 1])
            p = Person(first_name=first, last_name=last, email=email, location=rnd.choice(CITIES))
            db.add(p)

            # education
            p.educations.append(Education(
                school=rnd.choice(schools), degree="BSc",
                field_of_study=rnd.choice(FIELDS), start_year=grad_year - 4, end_year=grad_year,
            ))
            if rnd.random() < 0.25:
                p.educations.append(Education(
                    school=rnd.choice(schools), degree="MSc", field_of_study=rnd.choice(FIELDS),
                    start_year=grad_year, end_year=min(grad_year + 2, 2026),
                ))

            # career: consecutive jobs until today
            cursor = date(career_start_year, rnd.randint(1, 12), 1)
            step = 0
            companies = rnd.sample(employers, k=len(employers))
            while cursor < date(2026, 6, 1):
                months = rnd.randint(14, 54)
                y, m = divmod(cursor.month - 1 + months, 12)
                end = date(cursor.year + y, m + 1, 1)
                current = end >= date(2026, 11, 1)
                title = ladder[min(step, len(ladder) - 1)]
                p.employments.append(Employment(
                    employer=companies[step % len(companies)], title=title, start_date=cursor,
                    end_date=None if current else end,
                    description=f"{title} on the {rnd.choice(['platform', 'core product', 'integrations', 'mobile app', 'internal tools'])} team.",
                ))
                if current:
                    break
                cursor = date(end.year, end.month, 1)
                step += 1
            years_total = 2026 - career_start_year
            p.headline = f"{p.employments[-1].title} · {years_total}+ years of experience"
            p.summary = f"Focused on {role}. Into clean code, solid processes and teamwork."

            chosen = core + rnd.sample(optional, k=min(len(optional), rnd.randint(3, 6)))
            for name in dict.fromkeys(chosen):
                lvl = max(1, min(5, round(rnd.gauss(1.6 + years_total / 6, 1.0))))
                p.skills.append(PersonSkill(skill=skill(name), level=lvl, years=rnd.randint(1, max(1, years_total))))

        db.commit()
        print(f"Seeded {db.scalar(select(func.count()).select_from(Person))} people, "
              f"{len(employers)} employers, {len(schools)} schools, {len(skills)} skills.")


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
