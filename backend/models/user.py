"""
EconShield – User model.

Stores registered users who have been verified via Ghana Card MRZ.
The Ghana Card is Ghana's national biometric ID — its back side contains
a machine-readable zone (MRZ) in TD1 format (3 lines × 30 characters)
that encodes document number, date of birth, sex, expiry date, and
nationality.  During registration the MRZ is OCR-scanned and validated
before a user record is created.

MySQL doesn't have a native UUID column type, so `id` is stored as
CHAR(36) with a Python-side uuid4 default.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Literal

from sqlalchemy import CHAR, Date, DateTime, Enum, String
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

VerificationStatus = Literal["pending", "verified", "rejected"]


class User(Base):
    """Registered EconShield user — verified via Ghana Card MRZ."""

    __tablename__: str = "users"

    # ── Primary key ──────────────────────────────────────────────
    id: Mapped[str] = mapped_column(
        CHAR(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
        comment="UUID stored as CHAR(36) — MySQL has no native UUID type",
    )

    # ── Credentials ──────────────────────────────────────────────
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    # ── Identity fields (populated from MRZ + front-card OCR) ───
    full_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Full name — taken from user input (MRZ truncates names)",
    )
    ghana_card_number: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        nullable=False,
        comment="Format: GHA-XXXXXXXXX-X — extracted from card front via OCR",
    )
    document_number: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        nullable=False,
        comment="MRZ document number — parsed from back-of-card MRZ block",
    )
    date_of_birth: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        comment="Parsed from MRZ line 2, positions 1-6 (YYMMDD)",
    )
    sex: Mapped[str] = mapped_column(
        String(1),
        nullable=False,
        comment="M or F — parsed from MRZ line 2, position 7",
    )
    card_expiry_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        comment="Parsed from MRZ line 2, positions 8-13 (YYMMDD)",
    )

    # ── Verification status ──────────────────────────────────────
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum("pending", "verified", "rejected", name="verification_status_enum"),
        nullable=False,
        default="pending",
        server_default="pending",
        comment="Set to 'verified' on successful MRZ validation at signup",
    )
    rejection_reason: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="Populated only when verification_status is 'rejected'",
    )

    # ── Timestamps ───────────────────────────────────────────────
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        comment="Record creation timestamp (UTC)",
    )

    def __repr__(self) -> str:
        return (
            f"<User id={self.id!r} email={self.email!r} "
            f"status={self.verification_status!r}>"
        )
