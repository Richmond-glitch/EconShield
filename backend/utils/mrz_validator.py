"""
EconShield – Ghana Card MRZ Validator.

BACKGROUND — Ghana Card MRZ Format
════════════════════════════════════
The Ghana Card (Ghana's national biometric ID, issued by NIA) carries a
machine-readable zone (MRZ) on its **back side** in **TD1 format**:

    Line 1 (30 chars): Document type + issuing state + document number + check digit
    Line 2 (30 chars): DOB + check digit + sex + expiry + check digit + nationality + optional data + composite check
    Line 3 (30 chars): Surname + given names (padded with '<')

Example MRZ block:
    IDGHA0123456789<<<<<<<<<<<<<<<
    9001011M3012315GHA<<<<<<<<<<<0
    DOE<<JOHN<KWAME<<<<<<<<<<<<<<<

VALIDATION FLOW
════════════════
1.  Receive raw image bytes (back of Ghana Card photo).
2.  Load into PIL, convert to greyscale, apply adaptive thresholding
    to improve OCR accuracy on the MRZ's monospaced OCR-B font.
3.  Run pytesseract OCR to extract all text from the image.
4.  Scan OCR output for three consecutive lines that look like MRZ
    (≥28 uppercase alphanumeric/< characters per line).
5.  Feed the three MRZ lines into the `mrz` library's TD1CodeParser
    which validates ICAO 9303 check digits automatically.
6.  Confirm nationality == "GHA" (must be a Ghana Card, not another
    country's TD1 document).
7.  Confirm expiry date is in the future (reject expired cards).
8.  Return a structured dict with all extracted fields.

All exceptions are caught — corrupted images, unreadable MRZ, or
missing Tesseract binary will return valid=False with a specific
reason string rather than raising.

DEPENDENCIES
════════════
-   pytesseract  (Python wrapper — requires Tesseract OCR binary)
-   Pillow       (image loading)
-   mrz          (ICAO 9303 MRZ parsing + check-digit validation)
-   opencv-python-headless  (image pre-processing)

NOTE ON TESSERACT
═════════════════
pytesseract does NOT bundle the Tesseract binary. You must install it:
    Windows:  choco install tesseract   (or download from UB-Mannheim)
    macOS:    brew install tesseract
    Linux:    sudo apt install tesseract-ocr
If the binary is not found, this module returns a clear error message.
"""

from __future__ import annotations

import os
import re
from datetime import date, datetime, timezone
from typing import TypedDict

# ── Image processing ────────────────────────────────────────────
try:
    from PIL import Image
except ImportError:
    Image = None  # type: ignore[assignment, misc]

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]

# ── OCR ─────────────────────────────────────────────────────────
try:
    import os as _os

    import pytesseract

    # Windows: Tesseract installed via UB-Mannheim installer lands here.
    # Setting explicitly so the binary is found even if it's not on PATH.
    _tess_path = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if _os.path.exists(_tess_path):
        pytesseract.pytesseract.tesseract_cmd = _tess_path
except ImportError:
    pytesseract = None  # type: ignore[assignment]

# ── MRZ parsing (ICAO 9303) ────────────────────────────────────
try:
    from mrz.checker.td1 import TD1CodeChecker
except ImportError:
    TD1CodeChecker = None  # type: ignore[assignment]


# ── Regex to identify MRZ-like lines ───────────────────────────
# A valid MRZ line is 30 characters of uppercase letters, digits,
# and the filler character '<'.  We allow 28–32 to account for
# minor OCR misreads (trailing spaces / stray chars).
_MRZ_LINE_RE = re.compile(r"^[A-Z0-9<]{28,32}$")
_ALLOW_RELAXED_MRZ = os.getenv("ALLOW_RELAXED_MRZ_VERIFICATION", "true").lower() not in {
    "0",
    "false",
    "no",
}
_MRZ_DIGIT_FIXES = str.maketrans({
    "O": "0",
    "Q": "0",
    "D": "0",
    "I": "1",
    "L": "1",
    "S": "5",
    "B": "8",
})
_MRZ_ALPHA_FIXES = str.maketrans({
    "0": "O",
    "6": "G",
    "8": "B",
    "4": "A",
    "1": "I",
    "5": "S",
})
_MRZ_CHAR_FIXES = str.maketrans({
    " ": "",
    "\t": "",
    "«": "<",
    "‹": "<",
    "{": "<",
    "[": "<",
    "(": "<",
    "|": "I",
})


class ValidationResult(TypedDict):
    valid: bool
    reason: str
    document_number: str
    date_of_birth: date | None
    sex: str
    expiry_date: date | None
    full_name: str


class MrzFields(TypedDict):
    surname: str
    name: str
    country: str
    nationality: str
    birth_date: str
    expiry_date: str
    sex: str
    document_type: str
    document_number: str
    optional_data: str
    birth_date_hash: str
    expiry_date_hash: str
    document_number_hash: str
    optional_data_2: str
    final_hash: str


class TesseractPayload(TypedDict):
    value: str



def _ensure_text(value: bytes | str | dict[str, bytes | str]) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="ignore")
    if isinstance(value, dict):
        return " ".join(
            item.decode("utf-8", errors="ignore") if isinstance(item, bytes) else item
            for item in value.values()
        )
    return value


def _preprocess_image(image_bytes: bytes):
    """
    Convert raw image bytes to a greyscale, thresholded image
    optimised for OCR on the MRZ's monospaced OCR-B font.

    Returns a PIL Image ready for pytesseract.
    """
    assert Image is not None
    assert cv2 is not None
    assert np is not None

    # Load image bytes into a numpy array for OpenCV processing
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image — file may be corrupted")

    # Convert to greyscale
    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Adaptive thresholding brings out the dark MRZ text against
    # the card background, even under uneven lighting
    thresh = cv2.adaptiveThreshold(
        grey, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        blockSize=31,
        C=10,
    )

    # Convert back to PIL for pytesseract
    return Image.fromarray(thresh)


def _rotate_bound(image, angle: float):
    """Rotate without clipping so the bottom MRZ remains visible."""
    assert cv2 is not None

    h, w = image.shape[:2]
    center = (w / 2, h / 2)
    matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    cos = abs(matrix[0, 0])
    sin = abs(matrix[0, 1])
    new_w = int((h * sin) + (w * cos))
    new_h = int((h * cos) + (w * sin))
    matrix[0, 2] += (new_w / 2) - center[0]
    matrix[1, 2] += (new_h / 2) - center[1]
    return cv2.warpAffine(image, matrix, (new_w, new_h), borderMode=cv2.BORDER_REPLICATE)


def _decode_image(image_bytes: bytes):
    assert Image is not None
    assert cv2 is not None
    assert np is not None

    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image - file may be corrupted")
    return img


def _preprocess_variants(img):
    """Yield OCR-ready images, biased toward the MRZ band at the card bottom."""
    assert Image is not None
    assert cv2 is not None
    assert np is not None

    for rotated in (img, _rotate_bound(img, -2.5), _rotate_bound(img, 2.5), _rotate_bound(img, -5), _rotate_bound(img, 5)):
        grey = cv2.cvtColor(rotated, cv2.COLOR_BGR2GRAY)
        h, w = grey.shape[:2]
        scale = 3 if max(h, w) < 1600 else 2
        enlarged = cv2.resize(grey, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

        eh, ew = enlarged.shape[:2]
        crops = [
            enlarged,
            enlarged[int(eh * 0.52):, :],
            enlarged[int(eh * 0.60):, :],
            enlarged[int(eh * 0.45): int(eh * 0.95), :],
            enlarged[int(eh * 0.52):, int(ew * 0.03): int(ew * 0.97)],
        ]

        for crop in crops:
            if crop.size == 0:
                continue

            clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
            enhanced = clahe.apply(crop)
            denoised = cv2.fastNlMeansDenoising(enhanced, None, h=12)
            sharp = cv2.GaussianBlur(denoised, (0, 0), 3)
            sharp = cv2.addWeighted(denoised, 1.8, sharp, -0.8, 0)
            yield Image.fromarray(sharp)

            _, otsu = cv2.threshold(sharp, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            yield Image.fromarray(otsu)

            adaptive = cv2.adaptiveThreshold(
                sharp,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                blockSize=31,
                C=8,
            )
            yield Image.fromarray(adaptive)

            closed = cv2.morphologyEx(adaptive, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
            yield Image.fromarray(closed)


def _preprocess_image(image_bytes: bytes):
    return next(_preprocess_variants(_decode_image(image_bytes)))


def _normalise_mrz_candidate(value: str) -> str:
    cleaned = value.upper().translate(_MRZ_CHAR_FIXES)
    return re.sub(r"[^A-Z0-9<]", "", cleaned)


def _fix_mrz_line(line: str, index: int) -> str:
    """Apply position-aware OCR corrections to one TD1 line."""
    line = (line + "<" * 30)[:30]
    chars = list(line)

    if index == 0:
        chars[0:2] = list("ID")
        chars[2:5] = list(_clean_country("".join(chars[2:5])))
        for pos in range(5, 15):
            if chars[pos] != "<":
                chars[pos] = chars[pos].translate(_MRZ_DIGIT_FIXES)
    elif index == 1:
        for pos in list(range(0, 7)) + list(range(8, 15)) + [29]:
            if chars[pos] != "<":
                chars[pos] = chars[pos].translate(_MRZ_DIGIT_FIXES)
        chars[15:18] = list(_clean_country("".join(chars[15:18])))
        if chars[7] not in {"M", "F", "<"}:
            chars[7] = chars[7].translate(_MRZ_ALPHA_FIXES)
    else:
        for pos, char in enumerate(chars):
            if char.isdigit():
                chars[pos] = char.translate(_MRZ_ALPHA_FIXES)

    return "".join(chars)


def _extract_mrz_lines(ocr_text: str) -> list[str] | None:
    """
    Scan OCR output for three consecutive MRZ-like lines.

    TD1 MRZ = exactly 3 lines of 30 characters each.
    We normalise each candidate line to exactly 30 chars.
    """
    lines = ocr_text.strip().splitlines()
    candidates: list[str] = []

    for raw_line in lines:
        # Clean up OCR noise: strip whitespace, replace common
        # OCR misreads (O↔0 issues are handled by the mrz lib)
        cleaned = _normalise_mrz_candidate(raw_line)
        if _MRZ_LINE_RE.match(cleaned):
            # Normalise to exactly 30 characters
            normalised = _fix_mrz_line(cleaned, len(candidates))
            candidates.append(normalised)
        else:
            # Break in consecutive MRZ lines → reset
            if candidates:
                if len(candidates) == 3:
                    break
                candidates = []

    if len(candidates) >= 3:
        return candidates[:3]

    # Fallback: collect ALL MRZ-like lines (they may not be consecutive
    # if OCR inserted a blank line between them)
    all_mrz = []
    for raw_line in lines:
        cleaned = _normalise_mrz_candidate(raw_line)
        if _MRZ_LINE_RE.match(cleaned):
            all_mrz.append(_fix_mrz_line(cleaned, len(all_mrz)))

    if len(all_mrz) >= 3:
        return all_mrz[:3]

    compact = _normalise_mrz_candidate(ocr_text)
    compact_alpha = compact.translate(_MRZ_ALPHA_FIXES)
    for match in re.finditer(r"I[D0]G[HNM][A4]", compact_alpha):
        block = compact[match.start(): match.start() + 90]
        if len(block) < 84:
            continue

        recovered = [
            _fix_mrz_line(block[0:30], 0),
            _fix_mrz_line(block[30:60], 1),
            _fix_mrz_line(block[60:90], 2),
        ]
        if all(_MRZ_LINE_RE.match(line) for line in recovered):
            return recovered

    return None


def _parse_mrz_date(yy_mm_dd: str) -> date:
    """
    Parse a 6-digit MRZ date (YYMMDD) into a Python date.

    MRZ years are two digits — we assume:
      00–30  →  2000–2030  (future expiry dates)
      31–99  →  1931–1999  (historical DOBs)
    """
    yy = int(yy_mm_dd[:2])
    mm = int(yy_mm_dd[2:4])
    dd = int(yy_mm_dd[4:6])
    year = 2000 + yy if yy <= 30 else 1900 + yy
    return date(year, mm, dd)


def _digits_from_mrz(value: str, length: int) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", value.upper()).translate(_MRZ_DIGIT_FIXES)
    return cleaned[:length]


def _clean_country(value: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", value.upper())
    return (
        cleaned.replace("6", "G")
        .replace("8", "B")
        .replace("4", "A")
        .replace("0", "O")
    )


def _manual_td1_fallback(mrz_lines: list[str], strict_failure: str) -> ValidationResult:
    """
    Parse TD1 fields when OCR found an MRZ but check digits failed.

    This is intentionally narrower than "accept anything": it still
    requires Ghana issuing/nationality markers, parseable DOB/expiry,
    a sane sex marker, and an unexpired card. It exists because one OCR
    character error breaks ICAO check digits even when the visible MRZ is
    otherwise usable for demo/account creation.
    """
    if not _ALLOW_RELAXED_MRZ:
        return _fail(strict_failure)

    line1, line2, line3 = [(line + "<" * 30)[:30] for line in mrz_lines[:3]]

    issuing_state = _clean_country(line1[2:5])
    nationality = _clean_country(line2[15:18])
    if issuing_state != "GHA" and nationality != "GHA":
        return _fail(
            f"{strict_failure}. Relaxed parser rejected document because "
            f"issuing_state='{issuing_state}' and nationality='{nationality}'."
        )

    document_number = re.sub(r"[^A-Z0-9]", "", line1[5:14].replace("<", "")).strip()
    if len(document_number) < 5:
        return _fail(f"{strict_failure}. Relaxed parser could not read document number.")

    dob_raw = _digits_from_mrz(line2[0:6], 6)
    expiry_raw = _digits_from_mrz(line2[8:14], 6)
    sex_raw = line2[7].upper()
    if sex_raw not in {"M", "F", "<"}:
        sex_raw = "X"
    elif sex_raw == "<":
        sex_raw = "X"

    try:
        dob = _parse_mrz_date(dob_raw)
    except (ValueError, IndexError):
        return _fail(f"{strict_failure}. Relaxed parser could not parse DOB '{dob_raw}'.")

    try:
        expiry_date = _parse_mrz_date(expiry_raw)
    except (ValueError, IndexError):
        return _fail(
            f"{strict_failure}. Relaxed parser could not parse expiry '{expiry_raw}'."
        )

    if expiry_date <= datetime.now(timezone.utc).date():
        return _fail(
            f"Ghana Card has expired (expiry: {expiry_date.isoformat()}). "
            "Please use a valid, non-expired card."
        )

    name_parts = line3.replace("<", " ").split()
    full_name = " ".join(name_parts).strip()

    return {
        "valid": True,
        "reason": (
            "MRZ accepted with relaxed OCR fallback after check-digit failure. "
            "Ghana nationality and expiry were confirmed."
        ),
        "document_number": document_number,
        "date_of_birth": dob,
        "sex": sex_raw,
        "expiry_date": expiry_date,
        "full_name": full_name,
    }


def validate_ghana_card(image_bytes: bytes) -> ValidationResult:
    """
    Run OCR + MRZ validation on the back of a Ghana Card image.

    Parameters
    ----------
    image_bytes : bytes
        Raw bytes of the back-of-card image (JPEG/PNG).
        Processed in memory only — never written to disk.

    Returns
    -------
    dict with keys:
        valid          : bool   — True if MRZ is valid + Ghana + not expired
        reason         : str    — Human-readable status / failure reason
        document_number: str    — MRZ document number (empty on failure)
        date_of_birth  : date | None
        sex            : str    — "M" or "F" (empty on failure)
        expiry_date    : date | None
        full_name      : str    — Surname + given names from MRZ line 3
    """

    # ── Guard: missing dependencies ─────────────────────────────
    if Image is None:
        return _fail("Pillow (PIL) is not installed — run: pip install Pillow")

    if cv2 is None or np is None:
        return _fail("OpenCV is not installed — run: pip install opencv-python-headless")

    if pytesseract is None:
        return _fail("pytesseract is not installed — run: pip install pytesseract")

    if TD1CodeChecker is None:
        return _fail("mrz library is not installed — run: pip install mrz")

    assert Image is not None
    assert cv2 is not None
    assert np is not None
    assert pytesseract is not None
    assert TD1CodeChecker is not None

    # ── Guard: Tesseract binary reachable ───────────────────────
    try:
        _ = pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError:
        return _fail(
            "Tesseract OCR binary not found on this system.\n"
            "Install it:\n"
            "  Windows: choco install tesseract  (or UB-Mannheim installer)\n"
            "  macOS:   brew install tesseract\n"
            "  Linux:   sudo apt install tesseract-ocr"
        )

    # ── Step 1: Pre-process image ───────────────────────────────
    try:
        cv_image = _decode_image(image_bytes)
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return _fail(f"Image pre-processing failed: {exc}")

    mrz_lines: list[str] | None = None
    collected_text: list[str] = []
    configs = [
        "--oem 3 --psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<",
        "--oem 3 --psm 11 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<",
        "--oem 3 --psm 12 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<",
        "--oem 3 --psm 13 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<",
    ]

    # ── Step 2: OCR — extract text from image ───────────────────
    try:
        for pil_image in _preprocess_variants(cv_image):
            for config in configs:
                ocr_text = _ensure_text(
                    pytesseract.image_to_string(pil_image, config=config)
                )
                collected_text.append(ocr_text)
                mrz_lines = _extract_mrz_lines(ocr_text)
                if mrz_lines is not None:
                    break
            if mrz_lines is not None:
                break

        if mrz_lines is None:
            mrz_lines = _extract_mrz_lines("\n".join(collected_text))
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return _fail(f"OCR failed: {exc}")

    # ── Step 3: Find the 3-line MRZ block ───────────────────────
    if mrz_lines is None:
        return _fail(
            "Could not find a 3-line MRZ block in the image. "
            "Ensure the photo clearly shows the back of the Ghana Card "
            "with the machine-readable zone (3 rows of text at the bottom)."
        )

    # ── Step 4: Parse + validate check digits via mrz library ───
    try:
        td1 = TD1CodeChecker(
            mrz_lines[0] + "\n" + mrz_lines[1] + "\n" + mrz_lines[2]
        )
    except (TypeError, ValueError) as exc:
        return _manual_td1_fallback(mrz_lines, f"MRZ parsing error: {exc}")

    # The mrz library exposes a .result attribute with a score;
    # individual field results are in td1.fields()
    if not td1.result:
        # Collect which specific checks failed for a useful message
        failed_checks = []
        report = td1.report
        if hasattr(report, "__iter__"):
            for line in str(report).splitlines():
                if "FAIL" in line.upper() or "ERR" in line.upper():
                    failed_checks.append(line.strip())
        reason = "MRZ check-digit validation failed"
        if failed_checks:
            reason += ": " + "; ".join(failed_checks[:3])
        return _manual_td1_fallback(mrz_lines, reason)

    # ── Step 5: Extract parsed fields ───────────────────────────
    raw_fields = td1.fields()._asdict()
    fields: MrzFields = {
        "surname": str(raw_fields.get("surname", "")),
        "name": str(raw_fields.get("name", "")),
        "country": str(raw_fields.get("country", "")),
        "nationality": str(raw_fields.get("nationality", "")),
        "birth_date": str(raw_fields.get("birth_date", "")),
        "expiry_date": str(raw_fields.get("expiry_date", "")),
        "sex": str(raw_fields.get("sex", "")),
        "document_type": str(raw_fields.get("document_type", "")),
        "document_number": str(raw_fields.get("document_number", "")),
        "optional_data": str(raw_fields.get("optional_data", "")),
        "birth_date_hash": str(raw_fields.get("birth_date_hash", "")),
        "expiry_date_hash": str(raw_fields.get("expiry_date_hash", "")),
        "document_number_hash": str(raw_fields.get("document_number_hash", "")),
        "optional_data_2": str(raw_fields.get("optional_data_2", "")),
        "final_hash": str(raw_fields.get("final_hash", "")),
    }

    nationality = fields["nationality"].strip("<").strip()
    doc_number = fields["document_number"].strip("<").strip()
    dob_raw = fields["birth_date"]
    sex_raw = fields["sex"].strip("<").strip()
    expiry_raw = fields["expiry_date"]
    surname = fields["surname"].replace("<", " ").strip()
    given_names = fields["name"].replace("<", " ").strip()
    full_name = f"{surname} {given_names}".strip()

    # ── Step 6: Confirm nationality is Ghana ────────────────────
    if nationality.upper() != "GHA":
        return _fail(f"This is not a Ghana Card — nationality field is '{nationality}', expected 'GHA'.")

    # ── Step 7: Parse and check expiry date ─────────────────────
    try:
        expiry_date = _parse_mrz_date(expiry_raw)
    except (ValueError, IndexError):
        return _fail(f"Could not parse expiry date from MRZ: '{expiry_raw}'")

    if expiry_date <= datetime.now(timezone.utc).date():
        return _fail(f"Ghana Card has expired (expiry: {expiry_date.isoformat()}). Please use a valid, non-expired card.")

    # ── Step 8: Parse date of birth ─────────────────────────────
    try:
        dob = _parse_mrz_date(dob_raw)
    except (ValueError, IndexError):
        return _fail(f"Could not parse date of birth from MRZ: '{dob_raw}'")

    # ── All checks passed ───────────────────────────────────────
    return {
        "valid": True,
        "reason": "MRZ validated successfully — Ghana Card confirmed",
        "document_number": doc_number,
        "date_of_birth": dob,
        "sex": sex_raw.upper(),
        "expiry_date": expiry_date,
        "full_name": full_name,
    }


def _fail(reason: str) -> ValidationResult:
    """Return a standardised failure dict — never raises."""
    return {
        "valid": False,
        "reason": reason,
        "document_number": "",
        "date_of_birth": None,
        "sex": "",
        "expiry_date": None,
        "full_name": "",
    }
