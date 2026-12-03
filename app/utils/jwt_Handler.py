import os
import time as time_module
import jwt
from dotenv import load_dotenv

load_dotenv()


def _get_secret_key() -> str:
    secret = os.getenv("SECRET_KEY")
    if not secret:
        raise RuntimeError("SECRET_KEY environment variable is not configured")
    return secret


def _get_algorithm() -> str:
    return os.getenv("ALGORITHM", "HS256")


def _get_expire_minutes() -> int:
    return int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 1440))


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    if not to_encode.get("role"):
        to_encode["role"] = "FARMER"
    now = int(time_module.time())
    expire = now + (_get_expire_minutes() * 60)
    to_encode.update({"iat": now, "exp": expire})
    return jwt.encode(to_encode, _get_secret_key(), algorithm=_get_algorithm())


def verify_access_token(token: str):
    try:
        payload = jwt.decode(token, _get_secret_key(), algorithms=[_get_algorithm()])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.PyJWTError:
        return None
