"""Value lists. Stored as VARCHAR + CHECK constraint (simpler Alembic migrations than PG ENUM)."""

DATA_SOURCE = ("PUBLIC_ALIMS", "PUBLIC_CTGOV", "PUBLIC_MKB10", "CRO", "DEMO")
STAFF_ROLE = ("PI", "SUB_I", "CRC", "STUDY_NURSE", "PHARMACIST")
USER_ROLE = ("APP_ADMIN", "CRO_ADMIN")
ORG_KIND = ("CRO",)
EMPLOYER_KIND = ("HEALTHCARE_INSTITUTION", "COMPANY", "OTHER")
AVAILABILITY = ("AVAILABLE", "LIMITED", "NOT_AVAILABLE")
CONSENT_BASIS = ("CONSENT", "LEGITIMATE_INTEREST")
INDICATION_SOURCE = ("SELF_REPORTED", "VERIFIED")
QUALIFICATION_TYPE = ("GCP", "LICENSE", "IATA", "OTHER")
IMPORT_SOURCE = ("ALIMS", "CTGOV", "MKB10")


def check_in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"
