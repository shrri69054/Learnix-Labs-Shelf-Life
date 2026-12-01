"""OCR with OpenCV preprocessing. Tries Tesseract first, then EasyOCR."""
import io
from typing import Optional


class OCRUnavailable(RuntimeError):
    """Raised when no OCR engine is installed."""


def _decode_and_preprocess(data: bytes):
    """Return (gray, binarised) numpy arrays, or None if OpenCV is unavailable."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not read the image. Upload a JPG, PNG or WebP file.")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    longest = max(gray.shape)
    if longest < 1200:
        scale = 1200 / longest
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    elif longest > 3000:
        scale = 3000 / longest
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    gray = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)
    binary = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    return gray, binary


def _tesseract(image) -> Optional[str]:
    try:
        import pytesseract
    except ImportError:
        return None
    try:
        return pytesseract.image_to_string(image, config="--psm 6")
    except pytesseract.TesseractNotFoundError:
        return None


def _easyocr(image) -> Optional[str]:
    try:
        import easyocr
    except ImportError:
        return None
    reader = easyocr.Reader(["en"], gpu=False, verbose=False)
    return "\n".join(reader.readtext(image, detail=0, paragraph=False))


def extract_text(data: bytes) -> str:
    processed = _decode_and_preprocess(data)
    if processed is not None:
        gray, binary = processed
        tess_input, easy_input = binary, gray
    else:
        try:
            from PIL import Image
        except ImportError as exc:
            raise OCRUnavailable("Install opencv-python-headless or pillow.") from exc
        try:
            tess_input = easy_input = Image.open(io.BytesIO(data)).convert("L")
        except Exception as exc:
            raise ValueError("Could not read the image.") from exc

    text = _tesseract(tess_input)
    if text is None:
        text = _easyocr(easy_input)
    if text is None:
        raise OCRUnavailable(
            "No OCR engine found. Install Tesseract (and pytesseract) or EasyOCR, "
            "or paste the receipt text instead.")
    return text
