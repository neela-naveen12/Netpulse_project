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
    mongodb_uri: str
    mongodb_db_name: str
    devices_collection: str
    alerts_collection: str


def get_settings() -> Settings:
    device_repository = os.getenv("DEVICE_REPOSITORY", "memory").lower()
    if device_repository not in {"memory", "mysql", "mongo"}:
        raise ValueError("DEVICE_REPOSITORY must be 'memory', 'mysql', or 'mongo'")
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
        mongodb_uri=os.getenv("MONGODB_URI", "mongodb://localhost:27017"),
        mongodb_db_name=os.getenv("MONGODB_DB_NAME", "netpulse_db"),
        devices_collection=os.getenv("DEVICES_COLLECTION", "devices"),
        alerts_collection=os.getenv("ALERTS_COLLECTION", "alerts"),
    )


settings = get_settings()
