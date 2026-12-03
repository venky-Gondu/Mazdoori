import logging
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.core.db_config import get_db
from app.models.user import User
from app.schemas.user import (
    CheckPhoneResponse,
    OTPRegisterRequest,
    OTPVerify,
    PhoneRequest,
    UserLoginResponse,
    UserOut,
    UserRole,
)
from app.utils.jwt_Handler import create_access_token
from app.utils.otp_service import OTPRateLimitError, sendotp, verify

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/userauth", tags=["userauth"])


def get_redirect_path(role: UserRole) -> str:
    """Determine redirect path based on user role."""
    return "farmer_home" if role == UserRole.FARMER else "worker_home"


def _handle_otp_failure(otp_status: str) -> None:
    if otp_status == "too many attempts":
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed OTP attempts. Please request a new OTP.",
        )
    if otp_status == "otp expired":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP has expired. Please request a new OTP.",
        )
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid OTP.",
    )


@router.post("/check_phone", response_model=CheckPhoneResponse)
def check_phone(req: PhoneRequest, response: Response, db: Session = Depends(get_db)):
    """
    Initiate authentication by sending a one-time password (OTP) to the phone number.
    Never issues a JWT before OTP verification.
    """
    response.headers["Cache-Control"] = "no-store"
    user = db.query(User).filter(User.phone == req.phone).first()

    try:
        result = sendotp(req.phone, db)
    except OTPRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after)},
        )

    if result != "success":
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to send OTP. Please try again.",
        )

    return CheckPhoneResponse(
        message="OTP sent for verification",
        phone=req.phone,
        is_registered=user is not None,
    )


@router.post("/verify-login", response_model=UserLoginResponse)
def verify_login(req: OTPVerify, response: Response, db: Session = Depends(get_db)):
    """
    Verify OTP and issue a JWT for an already-registered user.
    """
    response.headers["Cache-Control"] = "no-store"
    otp_status = verify(req.phone, req.otp, db)
    if otp_status != "otp valid":
        _handle_otp_failure(otp_status)

    user = db.query(User).filter(User.phone == req.phone.strip()).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not registered. Please complete registration.",
        )

    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return UserLoginResponse(
        message="Login successful",
        access_token=token,
        redirect_to=get_redirect_path(user.role),
        user=UserOut.model_validate(user),
    )


@router.post("/verify-register", response_model=UserLoginResponse, status_code=status.HTTP_201_CREATED)
def verify_register(req: OTPRegisterRequest, response: Response, db: Session = Depends(get_db)):
    """
    Verify OTP and register a new user with role and coordinates.
    """
    response.headers["Cache-Control"] = "no-store"
    otp_status = verify(req.phone, req.otp, db)
    if otp_status != "otp valid":
        _handle_otp_failure(otp_status)

    existing_user = db.query(User).filter(User.phone == req.phone.strip()).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User already registered. Please log in.",
        )

    new_user = User(
        phone=req.phone.strip(),
        role=req.role,
        latitude=req.latitude,
        longitude=req.longitude,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    token = create_access_token({"sub": str(new_user.id), "role": new_user.role.value})
    return UserLoginResponse(
        message="User registered successfully",
        access_token=token,
        redirect_to=get_redirect_path(new_user.role),
        user=UserOut.model_validate(new_user),
    )
