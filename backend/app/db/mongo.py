from pymongo import MongoClient
from pymongo.database import Database

from app.config import settings

_mongo_client: MongoClient | None = None


def get_mongo_client() -> MongoClient:
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient(settings.mongodb_uri)
    return _mongo_client


def get_mongo_database() -> Database:
    return get_db()


def get_db() -> Database:
    return get_mongo_client()[settings.mongodb_db_name]


def close_mongo_client() -> None:
    global _mongo_client
    if _mongo_client is not None:
        _mongo_client.close()
        _mongo_client = None