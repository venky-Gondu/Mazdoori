from enum import Enum
from uuid import UUID
from pydantic import BaseModel, Field, field_validator


class UserRole(str, Enum):
    FARMER = "FARMER"
    WORKER = "WORKER"


class PhoneRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        cleaned = v.strip()
        digits = cleaned.lstrip("+")
        if not digits.isdigit() or not (10 <= len(digits) <= 15):
            raise ValueError("Phone number must contain 10 to 15 digits")
        return cleaned


class OTPVerify(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15)
    otp: str = Field(..., min_length=4, max_length=8)


class OTPRegisterRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15)
    otp: str = Field(..., min_length=4, max_length=8)
    role: UserRole
    latitude: float = Field(..., ge=-90.0, le=90.0, description="User's latitude (required)")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="User's longitude (required)")


class CheckPhoneResponse(BaseModel):
    message: str
    phone: str
    is_registered: bool


class UserOut(BaseModel):
    id: UUID
    phone: str
    name: str | None = None
    role: UserRole | None
    latitude: float
    longitude: float

    model_config = {
        "from_attributes": True
    }


class UserLoginResponse(BaseModel):
    message: str
    access_token: str
    redirect_to: str
    user: UserOut
