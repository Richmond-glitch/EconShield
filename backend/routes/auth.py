"""
EconShield – Authentication routes.

Provides two endpoints:

POST /auth/register  (multipart/form-data)
    — Upload front + back Ghana Card images, email, password, full name.
    — Front image is OCR-scanned to extract the Ghana Card number.
    — Back image is OCR-scanned to extract + validate the MRZ block.
    — On success: user is created with verification_status = "verified".

POST /auth/login  (JSON)
    — Email + password authentication.
    — Returns a JWT access token on success.
    — Rejects unverified accounts with 403.

SECURITY NOTES
══════════════
- Passwords are hashed with bcrypt via passlib (never stored in plain text).
- JWTs are signed with HS256 using the JWT_SECRET from .env.
- Card images are processed in memory only — never saved to disk.
- Duplicate email / Ghana Card number returns 409 Conflict.
"""

from __future__ import annotations

import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import TypedDict

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile, status
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from utils.ghana_card_front import extract_card_number
from utils.mrz_validator import validate_ghana_card


# ── Router ──────────────────────────────────────────────────────
router = APIRouter()


# ── Password hashing config ────────────────────────────────────
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ── JWT config (read from .env — already loaded by database.py) ─
JWT_SECRET = os.getenv("JWT_SECRET", "change-this-to-something-random-later")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))


# ═══════════════════════════════════════════════════════════════
#  POST /auth/register
# ═══════════════════════════════════════════════════════════════
@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    email: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(...),
    front_image: UploadFile = File(...),
    back_image: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """
    Register a new user with Ghana Card MRZ verification.

    Flow:
    1. Read front image → OCR → extract Ghana Card number (GHA-XXXXXXXXX-X)
    2. Read back image  → OCR → extract + validate MRZ (TD1 format)
    3. Check for duplicate email / card number (→ 409)
    4. Hash password, create user, return 201

    Card images are processed in memory only — never written to disk.
    """

    # ── Step 1: OCR the front image to get Ghana Card number ────
    # Read image bytes entirely into memory (no disk write)
    front_bytes = await front_image.read()
    front_result = extract_card_number(front_bytes)

    if not front_result["found"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Front card OCR failed: {front_result['reason']}",
        )

    ghana_card_number = front_result["card_number"]

    # Validate format with regex as an extra safeguard
    if not re.match(r"^GHA-\d{9}-\d$", ghana_card_number):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Extracted card number '{ghana_card_number}' does not match "
                "the expected format GHA-XXXXXXXXX-X."
            ),
        )

    # ── Step 2: OCR the back image to validate MRZ ──────────────
    # Read image bytes entirely into memory (no disk write)
    back_bytes = await back_image.read()

    # validate_ghana_card() handles all OCR, parsing, and check-digit
    # validation internally.  It returns a dict with valid=True/False
    # and a human-readable reason.  It never raises.
    mrz_result = validate_ghana_card(back_bytes)

    if not mrz_result["valid"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"MRZ validation failed: {mrz_result['reason']}",
        )

    # ── Step 3: Check for duplicate email or card number ────────
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    if db.query(User).filter(User.ghana_card_number == ghana_card_number).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A Ghana Card with this number is already registered.",
        )

    document_number = mrz_result["document_number"]
    if db.query(User).filter(User.document_number == document_number).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This document number (from MRZ) is already registered.",
        )

    # ── Step 4: Create user ─────────────────────────────────────
    user_id = str(uuid.uuid4())
    user = User(
        id=user_id,
        email=email,
        password_hash=pwd_context.hash(password),
        full_name=full_name,
        ghana_card_number=ghana_card_number,
        document_number=document_number,
        date_of_birth=mrz_result["date_of_birth"],
        sex=mrz_result["sex"],
        card_expiry_date=mrz_result["expiry_date"],
        verification_status="verified",  # MRZ passed → auto-verify
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "message": "Registration successful — Ghana Card verified via MRZ.",
        "user_id": user_id,
    }


# ═══════════════════════════════════════════════════════════════
#  POST /auth/login
# ═══════════════════════════════════════════════════════════════
class LoginRequest(BaseModel):
    """JSON body for login — email + password."""
    email: str
    password: str


class PasswordChangeRequest(BaseModel):
    """JSON body for changing a password."""
    current_password: str
    new_password: str


class DeleteAccountRequest(BaseModel):
    """JSON body for account deletion confirmation."""
    password: str


class PublicUserPayload(TypedDict):
    id: str
    email: str
    full_name: str
    ghana_card_number: str
    document_number: str
    date_of_birth: str | None
    sex: str
    card_expiry_date: str | None
    verification_status: str
    created_at: str | None


def _public_user(user: User) -> PublicUserPayload:
    """Return only fields that are safe for the frontend account page."""
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "ghana_card_number": user.ghana_card_number,
        "document_number": user.document_number,
        "date_of_birth": user.date_of_birth.isoformat() if user.date_of_birth else None,
        "sex": user.sex,
        "card_expiry_date": user.card_expiry_date.isoformat() if user.card_expiry_date else None,
        "verification_status": user.verification_status,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """Resolve the bearer token created by /auth/login into a User."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please sign in again.",
        )

    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account no longer exists.",
        )
    return user


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    """
    Authenticate a user and return a JWT access token.

    Checks:
    1. User exists and password hash matches (→ 401 if not).
    2. User's verification_status is "verified" (→ 403 if not).
    3. Returns a signed JWT containing user_id and email.
    """

    # ── Find user by email ──────────────────────────────────────
    user = db.query(User).filter(User.email == body.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # ── Verify password hash ────────────────────────────────────
    if not pwd_context.verify(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # ── Check verification status ───────────────────────────────
    if user.verification_status != "verified":
        reason_map = {
            "pending": "Your account is pending verification. Please wait for approval.",
            "rejected": f"Your account was rejected: {user.rejection_reason or 'No reason given.'}",
        }
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=reason_map.get(
                user.verification_status,
                "Your account is not verified.",
            ),
        )

    # ── Create JWT access token ─────────────────────────────────
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "exp": expire,
    }
    access_token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "verification_status": user.verification_status,
        },
    }


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    """Return the active user's account profile."""
    return {"user": _public_user(current_user)}


@router.patch("/password")
def change_password(
    body: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change the active user's password after verifying the current password."""
    if not pwd_context.verify(body.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )

    if len(body.new_password) < 8:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password must be at least 8 characters.",
        )

    current_user.password_hash = pwd_context.hash(body.new_password)
    db.add(current_user)
    db.commit()
    return {"message": "Password updated successfully."}


@router.delete("/account")
def delete_account(
    body: DeleteAccountRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete the active user's account after password confirmation."""
    if not pwd_context.verify(body.password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password is incorrect.",
        )

    db.delete(current_user)
    db.commit()
    return {"message": "Account deleted successfully."}
