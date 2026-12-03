import logging
import time
from datetime import datetime, timedelta, timezone

import pytest

from app.models.otp import OTPRecord
from app.routes.JobMatchingLogic import compute_bounding_box, haversine
from app.utils.jwt_Handler import create_access_token, verify_access_token
from app.utils.otp_service import (
    MAX_OTP_ATTEMPTS,
    OTPRateLimitError,
    generateotp,
    sendotp,
    verify,
)


def test_generateotp_uses_cryptographic_digits():
    otps = {generateotp() for _ in range(50)}
    for code in otps:
        assert len(code) == 6
        assert code.isdigit()
    assert len(otps) > 40


def test_otp_send_and_verify_single_use(db_session, mock_sms):
    phone = "9876543210"
    result = sendotp(phone, db_session)
    assert result == "success"
    otp_code = mock_sms[phone]

    # Stored OTP must be hashed, never plaintext
    record = db_session.query(OTPRecord).filter(OTPRecord.phone == phone).first()
    assert record is not None
    assert record.otp_hash != otp_code
    assert len(record.otp_hash) == 64

    assert verify(phone, otp_code, db_session) == "otp valid"
    # Second use of the same OTP must fail
    assert verify(phone, otp_code, db_session) == "otp not found"


def test_otp_expiry(db_session, mock_sms):
    phone = "9876543211"
    sendotp(phone, db_session)
    otp_code = mock_sms[phone]

    record = db_session.query(OTPRecord).filter(OTPRecord.phone == phone).first()
    record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db_session.commit()

    assert verify(phone, otp_code, db_session) == "otp expired"


def test_otp_attempt_limit_locks_after_5_failures(db_session, mock_sms):
    phone = "9876543212"
    sendotp(phone, db_session)
    valid_otp = mock_sms[phone]
    wrong_otp = "000000" if valid_otp != "000000" else "999999"

    for _ in range(MAX_OTP_ATTEMPTS - 1):
        assert verify(phone, wrong_otp, db_session) == "otp incorrect"

    assert verify(phone, wrong_otp, db_session) == "too many attempts"
    # Even the valid OTP is now invalidated
    assert verify(phone, valid_otp, db_session) == "otp not found"


def test_otp_rate_limit_cooldown_and_window(db_session, mock_sms):
    phone = "9876543213"
    assert sendotp(phone, db_session) == "success"

    with pytest.raises(OTPRateLimitError):
        sendotp(phone, db_session)


def test_otp_logs_do_not_expose_full_phone_or_otp(db_session, mock_sms, caplog):
    phone = "9876501234"
    with caplog.at_level(logging.INFO):
        sendotp(phone, db_session)
    otp_code = mock_sms[phone]
    assert phone not in caplog.text
    assert otp_code not in caplog.text


def test_haversine_and_bounding_box():
    lat, lon = 17.385044, 78.486671
    # Same point distance is 0
    assert haversine(lat, lon, lat, lon) == 0.0

    # ~1.11 km north
    dist = haversine(lat, lon, lat + 0.01, lon)
    assert 1.0 < dist < 1.2

    min_lat, max_lat, min_lon, max_lon = compute_bounding_box(lat, lon, 5.0)
    assert min_lat < lat < max_lat
    assert min_lon < lon < max_lon
    assert haversine(lat, lon, max_lat, lon) >= 4.9


def test_jwt_create_and_verify(monkeypatch):
    token = create_access_token({"sub": "user-123", "role": "FARMER"})
    payload = verify_access_token(token)
    assert payload is not None
    assert payload["sub"] == "user-123"
    assert payload["role"] == "FARMER"
    assert "exp" in payload
    assert "iat" in payload

    # Tampered token rejected
    assert verify_access_token(token + "tamper") is None

    # Expired token rejected
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "-1")
    expired_token = create_access_token({"sub": "user-123", "role": "FARMER"})
    assert verify_access_token(expired_token) is None
