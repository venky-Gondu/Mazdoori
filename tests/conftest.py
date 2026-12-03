import json
import os
import sys
import uuid
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import ARRAY, TypeDecorator, create_engine, event
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure test environment variables are configured before importing app modules
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-unit-and-integration-tests-only")
os.environ.setdefault("ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
os.environ.setdefault("TEXTBEE_API_KEY", "test-textbee-key")
os.environ.setdefault("TEXTBEE_DEVICE_ID", "test-device-id")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:5173")

from app.core.db_config import Base, get_db  # noqa: E402
from app.models import job_applications, jobs, otp, user, worker_availability  # noqa: E402, F401
from main import app  # noqa: E402


# Enable PostgreSQL UUID and ARRAY(String) types on SQLite for fast isolated tests
@compiles(PG_UUID, "sqlite")
def compile_pg_uuid_sqlite(type_, compiler, **kw):
    return "CHAR(36)"


@compiles(ARRAY, "sqlite")
def compile_array_sqlite(type_, compiler, **kw):
    return "TEXT"


# Patch ARRAY bind/result processors for SQLite so Python lists serialize cleanly as JSON
_orig_array_bind = ARRAY.bind_processor
_orig_array_result = ARRAY.result_processor


def _sqlite_array_bind_processor(self, dialect):
    if dialect.name == "sqlite":
        return lambda value: json.dumps(value) if value is not None else None
    return _orig_array_bind(self, dialect)


def _sqlite_array_result_processor(self, dialect, coltype):
    if dialect.name == "sqlite":
        return lambda value: json.loads(value) if value is not None else None
    return _orig_array_result(self, dialect, coltype)


ARRAY.bind_processor = _sqlite_array_bind_processor
ARRAY.result_processor = _sqlite_array_result_processor

_orig_uuid_bind = PG_UUID.bind_processor
_orig_uuid_result = PG_UUID.result_processor


def _sqlite_uuid_bind_processor(self, dialect):
    if dialect.name == "sqlite":
        return lambda value: str(value) if value is not None else None
    return _orig_uuid_bind(self, dialect)


def _sqlite_uuid_result_processor(self, dialect, coltype):
    if dialect.name == "sqlite":
        return lambda value: uuid.UUID(value) if value is not None and not isinstance(value, uuid.UUID) else value
    return _orig_uuid_result(self, dialect, coltype)


PG_UUID.bind_processor = _sqlite_uuid_bind_processor
PG_UUID.result_processor = _sqlite_uuid_result_processor


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def mock_sms(monkeypatch):
    """Mock requests.post for TextBee SMS gateway and capture the sent OTP."""
    sent_otps = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        phone = json["recipients"][0]
        message = json["message"]
        # Extract 6-digit OTP from "Your Mazdoori OTP is 123456. ..."
        otp_code = message.split("is ")[1].split(".")[0].strip()
        sent_otps[phone] = otp_code

        resp = MagicMock()
        resp.status_code = 201
        resp.json.return_value = {"data": {"success": True}}
        return resp

    monkeypatch.setattr("app.utils.otp_service.requests.post", fake_post)
    return sent_otps
