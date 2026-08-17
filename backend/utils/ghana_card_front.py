"""
EconShield – Ghana Card front-side OCR.

Extracts the Ghana Card number from the **front** of the card image.

GHANA CARD NUMBER FORMAT
════════════════════════
The number printed on the front of every Ghana Card follows the pattern:

    GHA-XXXXXXXXX-X

Where X is a digit (0-9).  Example: GHA-012345678-9

This module runs OCR on the front image, then searches the extracted
text for this pattern using a regex.  Because card photos vary in
quality and angle, OCR may not always succeed — the function returns
a clear result dict rather than raising.

IMPORTANT: The raw image bytes are processed in memory only and are
never persisted to disk.
"""

from __future__ import annotations

import re
from typing import TypedDict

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


# ── Regexes for the Ghana Card number format: GHA-XXXXXXXXX-X ──
# OCR often drops hyphens/spaces or reads digits as letters, so we
# search cleaned text rather than relying on one exact printed shape.
_GHANA_CARD_RE = re.compile(r"G[HNM][A4][-.\s:]*([A-Z0-9]{9})[-.\s:]*([A-Z0-9])")
_LOOSE_DIGIT_RE = re.compile(r"([A-Z0-9]{9})[-.\s:]*([A-Z0-9])")

_OCR_DIGIT_FIXES = str.maketrans({
    "O": "0",
    "Q": "0",
    "D": "0",
    "I": "1",
    "L": "1",
    "Z": "2",
    "S": "5",
    "B": "8",
})

_OCR_PREFIX_FIXES = str.maketrans({
    "6": "G",
    "9": "G",
    "4": "A",
    "0": "O",
})
_DIGIT_LIKE_CHARS = set("0123456789OQILZSB")


class CardNumberResult(TypedDict):
    found: bool
    card_number: str
    reason: str


def _ensure_text(value: bytes | str | dict[str, bytes | str]) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="ignore")
    if isinstance(value, dict):
        return " ".join(
            item.decode("utf-8", errors="ignore") if isinstance(item, bytes) else item
            for item in value.values()
        )
    return value


def _normalise_card_number(raw_prefix: str, raw_body: str, raw_check: str) -> str | None:
    """Convert a fuzzy OCR hit into the canonical GHA-XXXXXXXXX-X form."""
    prefix = re.sub(r"[^A-Z]", "", raw_prefix.upper())
    if "GHA" not in prefix:
        return None

    body = re.sub(r"[^A-Z0-9]", "", raw_body.upper()).translate(_OCR_DIGIT_FIXES)
    check = re.sub(r"[^A-Z0-9]", "", raw_check.upper()).translate(_OCR_DIGIT_FIXES)
    if len(body) == 9 and len(check) == 1 and body.isdigit() and check.isdigit():
        return f"GHA-{body}-{check}"
    return None


def _find_card_number(ocr_text: str) -> str | None:
    """Find a Ghana Card number in noisy OCR output."""
    upper = ocr_text.upper()

    for match in _GHANA_CARD_RE.finditer(upper):
        found = _normalise_card_number("GHA", match.group(1), match.group(2))
        if found:
            return found

    compact = re.sub(r"[^A-Z0-9]", "", upper)
    prefix_normalised = compact.translate(_OCR_PREFIX_FIXES)
    for marker in ("GHAANA", "GHANA", "GHA"):
        marker_index = compact.find(marker)
        if marker_index == -1:
            marker_index = prefix_normalised.find(marker)
        if marker_index == -1:
            continue

        tail = compact[marker_index + len(marker): marker_index + len(marker) + 18]
        # The card number is commonly printed close to a GHA/Ghana marker.
        for match in _LOOSE_DIGIT_RE.finditer(tail):
            found = _normalise_card_number("GHA", match.group(1), match.group(2))
            if found:
                return found

        translated_tail = tail.translate(_OCR_DIGIT_FIXES)
        digit_run = re.search(r"\d{10}", translated_tail)
        raw_run = tail[digit_run.start(): digit_run.end()] if digit_run else ""
        if digit_run and all(ch in _DIGIT_LIKE_CHARS for ch in raw_run):
            digits = digit_run.group(0)
            return f"GHA-{digits[:9]}-{digits[9]}"

    translated = compact.translate(_OCR_DIGIT_FIXES)
    fallback = re.search(r"G[HNM][A4](\d{10})", translated)
    if fallback:
        digits = fallback.group(1)
        return f"GHA-{digits[:9]}-{digits[9]}"

    # Final fallback for close-up photos where OCR only sees the numeric part.
    for raw_line in upper.splitlines():
        compact_line = re.sub(r"[^A-Z0-9]", "", raw_line)
        raw_digit_like = re.search(r"[0-9OQILZSB]{10}", compact_line)
        if raw_digit_like and any(token in raw_line for token in ("GHA", "GHANA", "CARD", "NIA")):
            digits = raw_digit_like.group(0).translate(_OCR_DIGIT_FIXES)
            return f"GHA-{digits[:9]}-{digits[9]}"

        translated_line = compact_line.translate(_OCR_DIGIT_FIXES)
        digit_run = re.search(r"\d{10}", translated_line)
        raw_run = compact_line[digit_run.start(): digit_run.end()] if digit_run else ""
        if (
            digit_run
            and all(ch in _DIGIT_LIKE_CHARS for ch in raw_run)
            and any(token in raw_line for token in ("GHA", "GHANA", "CARD", "NIA"))
        ):
            digits = digit_run.group(0)
            return f"GHA-{digits[:9]}-{digits[9]}"

    return None


def _rotate_bound(image, angle: float):
    """Rotate without clipping so OCR still sees edge text after deskew attempts."""
    assert cv2 is not None
    assert np is not None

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


def _enhance_for_ocr(grey):
    """Improve contrast while preserving printed card-number strokes."""
    assert cv2 is not None

    clahe = cv2.createCLAHE(clipLimit=2.4, tileGridSize=(8, 8))
    enhanced = clahe.apply(grey)
    denoised = cv2.fastNlMeansDenoising(enhanced, None, h=14)
    sharp = cv2.GaussianBlur(denoised, (0, 0), 3)
    return cv2.addWeighted(denoised, 1.8, sharp, -0.8, 0)


def _preprocess_variants(img):
    """Yield several OCR-ready PIL images tuned for card-number text."""
    assert Image is not None
    assert cv2 is not None
    assert np is not None

    for rotated in (img, _rotate_bound(img, -3), _rotate_bound(img, 3), _rotate_bound(img, -6), _rotate_bound(img, 6)):
        grey = cv2.cvtColor(rotated, cv2.COLOR_BGR2GRAY)
        h, w = grey.shape[:2]
        scale = 3 if max(h, w) < 1400 else 2
        enlarged = cv2.resize(grey, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

        # The number is usually in the lower half, but Ghana Card layouts/photos vary.
        eh, ew = enlarged.shape[:2]
        crops = [
            enlarged,
            enlarged[int(eh * 0.28): int(eh * 0.90), :],
            enlarged[int(eh * 0.35): int(eh * 0.88), : int(ew * 0.85)],
            enlarged[int(eh * 0.35): int(eh * 0.88), int(ew * 0.15):],
            enlarged[int(eh * 0.48):, :],
            enlarged[int(eh * 0.15): int(eh * 0.72), :],
        ]

        for crop in crops:
            if crop.size == 0:
                continue

            sharp = _enhance_for_ocr(crop)
            yield Image.fromarray(sharp)

            _, otsu = cv2.threshold(sharp, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            yield Image.fromarray(otsu)

            inverted = cv2.bitwise_not(otsu)
            yield Image.fromarray(inverted)

            adaptive = cv2.adaptiveThreshold(
                sharp,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                blockSize=41,
                C=9,
            )
            yield Image.fromarray(adaptive)

            morph = cv2.morphologyEx(adaptive, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
            yield Image.fromarray(morph)


def _ocr_image_to_data(pil_image, config: str) -> str:
    """Use both plain OCR and word-level OCR; either may preserve useful fragments."""
    assert pytesseract is not None

    text = _ensure_text(pytesseract.image_to_string(pil_image, config=config))
    try:
        data = pytesseract.image_to_data(
            pil_image,
            config=config,
            output_type=pytesseract.Output.DICT,
        )
    except (OSError, RuntimeError, TypeError, ValueError):
        return text

    words = []
    for value in data.get("text", []):
        value = _ensure_text(value).strip()
        if value:
            words.append(value)
    return text + "\n" + " ".join(words)


def _preprocess_variants_legacy(img):
    """Kept only for compatibility with older imports; new code uses _preprocess_variants."""
    assert Image is not None
    assert cv2 is not None

    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = grey.shape[:2]
    scale = 3 if max(h, w) < 1400 else 2
    enlarged = cv2.resize(grey, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    eh, ew = enlarged.shape[:2]
    crops = [
        enlarged,
        enlarged[int(eh * 0.35): int(eh * 0.88), : int(ew * 0.75)],
        enlarged[int(eh * 0.45):, :],
    ]

    for crop in crops:
        if crop.size == 0:
            continue

        denoised = cv2.fastNlMeansDenoising(crop, None, h=18)
        yield Image.fromarray(denoised)

        sharp = cv2.GaussianBlur(denoised, (0, 0), 3)
        sharp = cv2.addWeighted(denoised, 1.7, sharp, -0.7, 0)
        yield Image.fromarray(sharp)

        _, otsu = cv2.threshold(sharp, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        yield Image.fromarray(otsu)

        adaptive = cv2.adaptiveThreshold(
            sharp,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            blockSize=41,
            C=9,
        )
        yield Image.fromarray(adaptive)


def extract_card_number(image_bytes: bytes) -> CardNumberResult:
    """
    OCR the front of a Ghana Card to extract the card number.

    Parameters
    ----------
    image_bytes : bytes
        Raw bytes of the front-of-card image (JPEG/PNG).
        Processed in memory only — never written to disk.

    Returns
    -------
    dict with keys:
        found       : bool  — True if GHA-XXXXXXXXX-X was found
        card_number : str   — The extracted card number (empty on failure)
        reason      : str   — Human-readable status / failure reason
    """

    # ── Guard: missing dependencies ─────────────────────────────
    if Image is None:
        return _fail("Pillow (PIL) is not installed")

    if cv2 is None or np is None:
        return _fail("OpenCV is not installed")

    if pytesseract is None:
        return _fail("pytesseract is not installed")

    assert Image is not None
    assert cv2 is not None
    assert np is not None
    assert pytesseract is not None

    try:
        _ = pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError:
        return _fail("Tesseract OCR binary not found — install Tesseract first")

    # ── Decode image ────────────────────────────────────────────
    try:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return _fail("Could not decode front image — file may be corrupted")
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return _fail(f"Image decoding failed: {exc}")

    # ── Run OCR ─────────────────────────────────────────────────
    configs = [
        "--psm 6",
        "--psm 11",
        "--psm 12",
        "--psm 13",
        "--psm 6 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-: ",
        "--psm 11 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-: ",
        "--psm 13 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-:.",
    ]
    collected_text: list[str] = []
    try:
        for pil_image in _preprocess_variants(img):
            for config in configs:
                ocr_text = _ocr_image_to_data(pil_image, config=config)
                collected_text.append(ocr_text)
                card_number = _find_card_number(ocr_text)
                if card_number:
                    return {
                        "found": True,
                        "card_number": card_number,
                        "reason": "Ghana Card number extracted successfully",
                    }
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return _fail(f"OCR failed: {exc}")

    # Last pass over combined OCR output catches split lines/fragments.
    card_number = _find_card_number("\n".join(collected_text))
    if card_number:
        return {
            "found": True,
            "card_number": card_number,
            "reason": "Ghana Card number extracted successfully",
        }

    # ── Pattern not found — provide helpful feedback ────────────
    return _fail(
        "Could not find a Ghana Card number (GHA-XXXXXXXXX-X) in the "
        "front image. Please ensure the photo clearly shows the front "
        "of the Ghana Card with the card number visible."
    )


def _fail(reason: str) -> CardNumberResult:
    """Return a standardised failure dict."""
    return {
        "found": False,
        "card_number": "",
        "reason": reason,
    }
