from fastapi import Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import get_db
from app.repositories.mongo_device_repository import MongoDeviceRepository
from app.repositories.mysql_device_repository import MySqlDeviceRepository
from app.services.device_service import DeviceService, device_service

if settings.device_repository == "mysql":

    def get_device_service(db: Session = Depends(get_db)) -> DeviceService:
        return DeviceService(MySqlDeviceRepository(db))

elif settings.device_repository == "mongo":

    def get_device_service() -> DeviceService:
        return DeviceService(MongoDeviceRepository())

else:

    def get_device_service() -> DeviceService:
        return device_service
