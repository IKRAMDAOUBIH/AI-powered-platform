from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, SECRET_KEY

# bcrypt ne traite que les 72 premiers octets : on refuse au-delà au lieu de tronquer.
BCRYPT_MAX_BYTES = 72

# Hash factice : permet de dépenser le même temps de calcul quand l'e-mail est
# inconnu (réduit l'énumération de comptes par mesure de temps).
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > BCRYPT_MAX_BYTES:
        raise ValueError("Mot de passe trop long (72 octets maximum).")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode()


def verify_password(plain_password: str, hashed_password: str | None) -> bool:
    raw = plain_password.encode("utf-8")
    target = (hashed_password or _DUMMY_HASH).encode()
    if len(raw) > BCRYPT_MAX_BYTES:
        return False
    try:
        result = bcrypt.checkpw(raw, target)
    except ValueError:
        return False
    return result and hashed_password is not None


def create_access_token(data: dict) -> str:
    now = datetime.now(timezone.utc)
    payload = data.copy()
    payload.update(
        {
            "iat": now,
            "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        }
    )
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError:
        return None
