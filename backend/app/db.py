import logging
import secrets
from collections.abc import Generator

from pydantic_settings import BaseSettings
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

log = logging.getLogger("talentbook")


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/talent"
    cors_origins: str = "http://localhost:5173"
    # Secrets come only from the environment (NFR-10). When JWT_SECRET is missing a random
    # key is generated per process: fine for a local PoC, but logins do not survive a restart.
    jwt_secret: str = ""
    jwt_hours: int = 8
    seed_password: str = ""


settings = Settings()
if not settings.jwt_secret:
    settings.jwt_secret = secrets.token_urlsafe(48)
    log.warning("JWT_SECRET is not set: using a random key, tokens are invalid after restart.")

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
