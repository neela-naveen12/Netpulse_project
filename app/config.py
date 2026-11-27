import os
from dataclasses import dataclass
from urllib.parse import quote_plus

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    device_repository: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    database_url: str


def get_settings() -> Settings:
    device_repository = os.getenv("DEVICE_REPOSITORY", "memory").lower()
    if device_repository not in {"memory", "mysql"}:
        raise ValueError("DEVICE_REPOSITORY must be 'memory' or 'mysql'")
    host = os.getenv("DB_HOST", "localhost")
    port = int(os.getenv("DB_PORT", "3306"))
    name = os.getenv("DB_NAME", "netpulse")
    user = os.getenv("DB_USER", "root")
    password = os.getenv("DB_PASSWORD", "")
    database_url = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://"
        f"{quote_plus(user)}:{quote_plus(password)}@{host}:{port}/{name}",
    )
    return Settings(
        device_repository=device_repository,
        db_host=host,
        db_port=port,
        db_name=name,
        db_user=user,
        db_password=password,
        database_url=database_url,
    )


settings = get_settings()
