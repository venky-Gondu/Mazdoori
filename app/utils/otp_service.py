import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv
from sqlalchemy.orm import Session

from app.models.otp import OTPRecord

load_dotenv()

logger = logging.getLogger(__name__)

OTP_LENGTH = int(os.getenv("OTP_LENGTH", 6))
OTP_EXPIRY_SECONDS = int(os.getenv("OTP_EXPIRY_MINUTES", 5)) * 60
MAX_OTP_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_RATE_LIMIT_WINDOW_SECONDS = 900  # 15 minutes
OTP_MAX_SENDS_PER_WINDOW = 5


def _mask_phone(phone: str) -> str:
    cleaned = phone.strip()
    if len(cleaned) <= 4:
        return "****"
    return f"{'*' * (len(cleaned) - 4)}{cleaned[-4:]}"


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _get_hmac_key() -> bytes:
    secret = os.getenv("SECRET_KEY") or "mazdoori-otp-fallback-key"
    return secret.encode("utf-8")


def _hash_otp(phone: str, otp: str) -> str:
    msg = f"{phone.strip()}:{otp.strip()}".encode("utf-8")
    return hmac.new(_get_hmac_key(), msg, hashlib.sha256).hexdigest()


def generateotp(length: int = OTP_LENGTH) -> str:
    """Generate a cryptographically secure numeric OTP."""
    return "".join(secrets.choice("0123456789") for _ in range(length))


class OTPRateLimitError(Exception):
    def __init__(self, message: str, retry_after: int = OTP_RESEND_COOLDOWN_SECONDS):
        super().__init__(message)
        self.retry_after = retry_after


def sendotp(phonenumber: str, db: Session) -> str:
    """
    Generate a cryptographically secure OTP, persist its HMAC hash in the database,
    enforce cooldown/window rate limits, and dispatch via TextBee SMS gateway.
    """
    phone = phonenumber.strip()
    now = datetime.now(timezone.utc)

    record = db.query(OTPRecord).filter(OTPRecord.phone == phone).first()

    if record is not None:
        last_sent = _ensure_utc(record.last_sent_at)
        window_start = _ensure_utc(record.window_start)

        cooldown_elapsed = (now - last_sent).total_seconds()
        if cooldown_elapsed < OTP_RESEND_COOLDOWN_SECONDS:
            retry_after = int(OTP_RESEND_COOLDOWN_SECONDS - cooldown_elapsed) + 1
            raise OTPRateLimitError(
                f"Please wait {retry_after} seconds before requesting another OTP.",
                retry_after=retry_after,
            )

        window_elapsed = (now - window_start).total_seconds()
        if window_elapsed < OTP_RATE_LIMIT_WINDOW_SECONDS:
            if record.send_count >= OTP_MAX_SENDS_PER_WINDOW:
                retry_after = int(OTP_RATE_LIMIT_WINDOW_SECONDS - window_elapsed) + 1
                raise OTPRateLimitError(
                    "Too many OTP requests. Please try again later.",
                    retry_after=retry_after,
                )
            record.send_count += 1
        else:
            record.send_count = 1
            record.window_start = now
    else:
        record = OTPRecord(
            phone=phone,
            otp_hash="",
            expires_at=now,
            attempts=0,
            send_count=1,
            window_start=now,
            last_sent_at=now,
        )
        db.add(record)

    otp = generateotp()
    record.otp_hash = _hash_otp(phone, otp)
    record.expires_at = now + timedelta(seconds=OTP_EXPIRY_SECONDS)
    record.attempts = 0
    record.last_sent_at = now
    db.commit()

    textbee_api_key = os.getenv("TEXTBEE_API_KEY")
    textbee_device_id = os.getenv("TEXTBEE_DEVICE_ID")

    if not textbee_api_key or not textbee_device_id:
        logger.error("SMS gateway credentials are not configured")
        return "failed"

    base_url = "https://api.textbee.dev/api/v1"
    url = f"{base_url}/gateway/devices/{textbee_device_id}/send-sms"
    payload = {
        "recipients": [phone],
        "message": f"Your Mazdoori OTP is {otp}. Valid for {OTP_EXPIRY_SECONDS // 60} minutes.",
    }
    headers = {"x-api-key": textbee_api_key}

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=10)
        if response.status_code not in (200, 201):
            logger.warning(
                "SMS gateway returned HTTP %s for recipient %s",
                response.status_code,
                _mask_phone(phone),
            )
            return "failed"

        response_data = response.json()
        if response_data.get("data", {}).get("success") or response_data.get("success"):
            logger.info("OTP dispatched to %s", _mask_phone(phone))
            return "success"

        logger.warning("SMS gateway rejected dispatch for %s", _mask_phone(phone))
        return "failed"
    except Exception:
        logger.exception("SMS gateway request failed for %s", _mask_phone(phone))
        return "failed"


def verify(phone: str, otp: str, db: Session) -> str:
    """
    Verify OTP against the database-persisted HMAC hash.
    Enforces expiry and maximum verification attempts.
    """
    cleaned_phone = phone.strip()
    cleaned_otp = otp.strip()

    record = db.query(OTPRecord).filter(OTPRecord.phone == cleaned_phone).first()
    if record is None or not record.otp_hash:
        return "otp not found"

    now = datetime.now(timezone.utc)
    if now > _ensure_utc(record.expires_at):
        record.otp_hash = ""
        db.commit()
        return "otp expired"

    if record.attempts >= MAX_OTP_ATTEMPTS:
        record.otp_hash = ""
        db.commit()
        return "too many attempts"

    expected_hash = _hash_otp(cleaned_phone, cleaned_otp)
    if not hmac.compare_digest(expected_hash, record.otp_hash):
        record.attempts += 1
        if record.attempts >= MAX_OTP_ATTEMPTS:
            record.otp_hash = ""
            db.commit()
            return "too many attempts"
        db.commit()
        return "otp incorrect"

    # Single-use OTP: clear hash after successful verification
    record.otp_hash = ""
    record.attempts = 0
    db.commit()
    return "otp valid"
