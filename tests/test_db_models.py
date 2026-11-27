from sqlalchemy import ForeignKeyConstraint

from app.db.models import Alert, Device
from app.db.session import Base


def test_orm_models_define_device_and_alert_schema() -> None:
    assert Device.__tablename__ == "devices"
    assert Alert.__tablename__ == "alerts"
    assert any(
        index.name == "ix_devices_device_id"
        and index.unique
        and "device_id" in index.columns
        for index in Device.__table__.indexes
    )
    assert any(
        index.name == "ix_alerts_device_id" for index in Alert.__table__.indexes
    )
    assert any(
        isinstance(constraint, ForeignKeyConstraint)
        and constraint.elements[0].target_fullname == "devices.device_id"
        for constraint in Alert.__table__.constraints
    )
    assert {"devices", "alerts"} <= set(Base.metadata.tables)
    assert Device.__table__.c.location.nullable is True
    assert Device.__mapper__.relationships["alerts"].back_populates == "device"
    assert Alert.__mapper__.relationships["device"].back_populates == "alerts"
