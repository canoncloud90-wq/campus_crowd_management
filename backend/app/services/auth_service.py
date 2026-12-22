"""Password hashing (bcrypt) and JWT tokens."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User

ALGO = "HS256"
bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(username: str) -> str:
    s = get_settings()
    exp = datetime.now(timezone.utc) + timedelta(minutes=s.jwt_expire_minutes)
    return jwt.encode({"sub": username, "exp": exp}, s.jwt_secret, algorithm=ALGO)


def decode_token(token: str) -> str | None:
    try:
        return jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGO]).get("sub")
    except jwt.PyJWTError:
        return None


def ensure_admin(db: Session) -> None:
    s = get_settings()
    if not db.query(User).filter_by(username=s.admin_username).first():
        db.add(User(username=s.admin_username, password_hash=hash_password(s.admin_password), is_admin=True))
        db.commit()


def authenticate(db: Session, username: str, password: str) -> User | None:
    u = db.query(User).filter_by(username=username).first()
    return u if u and verify_password(password, u.password_hash) else None


def _user_from_token(token: str | None, db: Session) -> User:
    if not get_settings().auth_enabled:
        return db.query(User).first() or User(id=0, username="anonymous", is_admin=True, password_hash="")
    username = decode_token(token) if token else None
    user = db.query(User).filter_by(username=username).first() if username else None
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated or token expired",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    return _user_from_token(creds.credentials if creds else None, db)


def current_user_query(token: str | None = Query(None), creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                       db: Session = Depends(get_db)) -> User:
    """For <img src> MJPEG streams and downloads, which cannot send headers."""
    return _user_from_token(token or (creds.credentials if creds else None), db)
