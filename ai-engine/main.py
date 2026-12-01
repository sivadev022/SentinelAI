
import os
import re
import joblib
import tempfile
import shutil
import subprocess
import json
import math
import logging

from typing import Optional
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, field_validator

from clean_urls import URLValidationError, normalize_url


logger = logging.getLogger(__name__)


# ============================================================
# 1. PATHS AND MODEL CONFIGURATION
# ============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models")

TEXT_MODEL_PATH = os.path.join(MODEL_DIR, "text_model.joblib")
URL_MODEL_PATH = os.path.join(MODEL_DIR, "url_model.joblib")
MAX_IMAGE_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_AUDIO_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_VIDEO_UPLOAD_BYTES = 100 * 1024 * 1024


# ============================================================
# 2. FASTAPI APPLICATION
# ============================================================

app = FastAPI(
    title="SentinelAI - AI Fraud Detection Engine",
    description=(
        "AI-powered multimodal fraud detection and risk assessment "
        "using text, URL, and OCR-based image analysis."
    ),
    version="2.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    # The browser calls Spring Boot, not this internal service, and the API
    # has no cookie/session authentication. Do not advertise credentialed CORS.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ============================================================
# 3. MODEL STATUS
# ============================================================

text_artifact = None
url_artifact = None

text_model_status = "Text model has not been loaded."

url_model_status = (
    "URL model is unavailable: it has not been trained from both "
    "separately labelled phishing and legitimate URL datasets."
)

# Audio transcription model is loaded only when the audio endpoint is used.
audio_model = None
audio_model_status = "Offline speech model has not been downloaded or loaded."


# ============================================================
# 4. URL MODEL ARTIFACT VALIDATION
# ============================================================

def _valid_url_artifact(artifact):
    """Validate the expected locally trained URL model artifact."""

    if not isinstance(artifact, dict):
        return False

    estimator = artifact.get("estimator")
    metadata = artifact.get("metadata")

    try:
        threshold = float(artifact.get("threshold"))
    except (TypeError, ValueError):
        return False

    return (
        hasattr(estimator, "predict_proba")
        and set(getattr(estimator, "classes_", ())) == {0, 1}
        and isinstance(metadata, dict)
        and metadata.get("task") == "URL phishing classification"
        and metadata.get("training_status") == "validated_labelled_sources"
        and isinstance(metadata.get("dataset_sources"), dict)
        and 0.0 <= threshold <= 1.0
    )


def _valid_text_artifact(artifact):
    """Ensure a text artifact can produce binary spam probabilities.

    Text artifacts created by the first project version were bare estimators,
    so those remain supported.  A malformed or incompatible artifact is kept
    out of the request path instead of causing a 500 on the first analysis.
    """

    estimator = artifact
    threshold = 0.5
    if isinstance(artifact, dict):
        estimator = artifact.get("estimator")
        threshold = artifact.get("threshold", 0.5)

    try:
        threshold = float(threshold)
    except (TypeError, ValueError):
        return False

    return (
        hasattr(estimator, "predict_proba")
        and set(getattr(estimator, "classes_", ())) == {0, 1}
        and 0.0 <= threshold <= 1.0
    )


# ============================================================
# 5. LOAD MACHINE LEARNING MODELS
# ============================================================

@app.on_event("startup")
def load_models():

    global text_artifact
    global url_artifact
    global text_model_status
    global url_model_status

    text_artifact = None
    url_artifact = None

    # Load text model
    if os.path.exists(TEXT_MODEL_PATH):

        try:
            loaded = joblib.load(TEXT_MODEL_PATH)
            if not _valid_text_artifact(loaded):
                raise ValueError("Text model artifact failed validation")
            text_artifact = loaded
            text_model_status = "Text model loaded."

        except Exception:
            text_model_status = (
                "Text model is unavailable because its local artifact is "
                "missing, corrupt, or incompatible."
            )

    else:
        text_model_status = "Text model has not been trained."

    # Load URL model
    if not os.path.exists(URL_MODEL_PATH):

        url_model_status = (
            "URL model is unavailable: both separately labelled "
            "phishing and legitimate URL datasets must pass "
            "validation before training."
        )

        return

    try:
        loaded = joblib.load(URL_MODEL_PATH)

    except Exception:
        url_model_status = (
            "URL model is unavailable because its local "
            "artifact could not be loaded."
        )
        return

    if _valid_url_artifact(loaded):

        url_artifact = loaded

        url_model_status = (
            "URL model loaded from a validated labelled-source artifact."
        )

    else:

        url_model_status = (
            "URL model is unavailable because the local artifact "
            "is legacy, incomplete, or lacks validated "
            "labelled-source metadata."
        )


# ============================================================
# 6. REQUEST SCHEMAS
# ============================================================

class TextRequest(BaseModel):

    text: str = Field(
        min_length=3,
        max_length=10000
    )

    @field_validator("text", mode="before")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value


class URLRequest(BaseModel):

    url: str = Field(
        min_length=4,
        max_length=2048
    )

    @field_validator("url", mode="before")
    @classmethod
    def strip_url(cls, value):
        return value.strip() if isinstance(value, str) else value


class MultimodalRequest(BaseModel):

    text: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=10000
    )

    url: Optional[str] = Field(
        default=None,
        min_length=4,
        max_length=2048
    )

    @field_validator("text", "url", mode="before")
    @classmethod
    def strip_optional_strings(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value



class BehaviorRequest(BaseModel):
    """Optional account/session signals for transparent behavior-risk screening."""
    model_config = ConfigDict(allow_inf_nan=False)
    failed_login_attempts: Optional[int] = Field(default=None, ge=0, le=100)
    transactions_last_hour: Optional[int] = Field(default=None, ge=0, le=1000)
    transaction_amount: Optional[float] = Field(default=None, ge=0)
    average_transaction_amount: Optional[float] = Field(default=None, ge=0)
    new_device: Optional[bool] = None
    new_location: Optional[bool] = None
    impossible_travel: Optional[bool] = None
    password_reset_recent: Optional[bool] = None
    account_age_days: Optional[int] = Field(default=None, ge=0, le=36500)


# ============================================================
# 7. COMMON MODEL UTILITIES
# ============================================================

def unpack_artifact(artifact):

    if isinstance(artifact, dict) and "estimator" in artifact:

        return (
            artifact["estimator"],
            float(artifact.get("threshold", 0.5)),
            artifact.get("metadata", {})
        )

    # Backward compatibility with the original text model.
    return artifact, 0.5, {}


def predict_positive_probability(artifact, samples, unavailable_message):
    """Return a bounded positive-class probability from a validated model.

    The helper also uses the estimator's class labels rather than assuming the
    positive label is always in column one.  Any later incompatibility between
    a serialized artifact and its runtime dependencies becomes a safe 503
    response instead of a leaked traceback or an invalid risk score.
    """

    model, threshold, metadata = unpack_artifact(artifact)
    try:
        classes = list(model.classes_)
        positive_index = classes.index(1)
        probability = float(model.predict_proba(samples)[0][positive_index])
    except Exception as exc:
        raise HTTPException(status_code=503, detail=unavailable_message) from exc

    if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
        raise HTTPException(status_code=503, detail=unavailable_message)

    return probability, model, threshold, metadata


def score_from_probability(probability):
    """Convert a validated model output to the shared 0–100 display scale."""

    return round(min(1.0, max(0.0, probability)) * 100)


def content_type_of(upload: UploadFile) -> str:
    """Normalise a browser-supplied media type before allow-list checking."""

    return (upload.content_type or "").split(";", 1)[0].strip().lower()


def validate_media_upload(
    upload: UploadFile,
    *,
    allowed_types: set[str],
    allowed_extensions: set[str],
    label: str,
    supported_formats: str,
) -> str:
    """Reject a mismatched filename or explicit MIME type before reading media.

    The browser may omit a MIME type for local files, in which case the
    extension remains the compatibility check. An explicit MIME type must,
    however, agree with the route's allow-list; accepting ``text/plain`` just
    because a filename ends in ``.mp3`` defeats MIME validation and delays a
    useful response until a downstream decoder fails.
    """

    extension = os.path.splitext(upload.filename or "")[1].lower()
    media_type = content_type_of(upload)
    if (
        extension not in allowed_extensions
        or (media_type and media_type not in allowed_types)
    ):
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported {label} format. Upload {supported_formats}.",
        )
    return extension


async def read_upload_limited(upload: UploadFile, maximum_bytes: int, label: str) -> bytes:
    """Read at most one byte past a route-specific upload limit."""

    content = await upload.read(maximum_bytes + 1)
    if not content:
        raise HTTPException(status_code=400, detail=f"The uploaded {label} file is empty.")
    if len(content) > maximum_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                f"{label.capitalize()} is too large. Maximum supported size is "
                f"{maximum_bytes // (1024 * 1024)} MB."
            ),
        )
    return content


def get_offline_speech_model():
    """Load only an already-downloaded Whisper model; never download at request time."""

    global audio_model, audio_model_status

    if audio_model is not None:
        return audio_model

    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        audio_model_status = "Offline speech analysis is unavailable because faster-whisper is not installed."
        raise HTTPException(status_code=503, detail=audio_model_status) from exc

    try:
        audio_model = WhisperModel(
            "base",
            device="cpu",
            compute_type="int8",
            local_files_only=True,
        )
        audio_model_status = "Offline Whisper base model loaded on CPU."
        return audio_model
    except Exception as exc:
        audio_model_status = (
            "Offline speech analysis is unavailable because the local Whisper "
            "base model could not be loaded. Download it during setup, then retry."
        )
        raise HTTPException(status_code=503, detail=audio_model_status) from exc


def risk_level(score):

    if score >= 70:
        return "HIGH"

    if score >= 35:
        return "MEDIUM"

    return "LOW"


def multimodal_risk_level(score):

    if score >= 85:
        return "CRITICAL"

    if score >= 70:
        return "HIGH"

    if score >= 35:
        return "MEDIUM"

    return "LOW"


# ============================================================
# 8. TEXT FEATURE AND INDICATOR EXTRACTION
# ============================================================

def text_indicators(text):
    """Return explainable warning indicators found in message text."""
    normalized = " ".join((text or "").lower().split())

    checks = {
        "OTP or password request": [
            "otp", "password", "pin", "one time password",
            "security code", "verification code"
        ],
        "Urgency or pressure": [
            "urgent", "immediately", "act now", "today only",
            "without delay", "right away"
        ],
        "Account suspension threat": [
            "blocked", "locked", "suspended", "deactivated",
            "account will be closed", "account has been locked",
            "account is locked", "will be blocked"
        ],
        "Payment request": [
            "pay now", "transfer money", "send money", "upi",
            "make a payment", "payment required"
        ],
        "Account verification": [
            "verify now", "verify your identity", "verify identity",
            "confirm your identity", "click here", "update your account",
            "identity verification", "validate your account"
        ],
        "Suspicious activity alert": [
            "suspicious activity", "unusual activity",
            "unusual sign in", "unauthorized activity",
            "security alert", "security concern"
        ],
        "Request to contact or call": [
            "call us", "call now", "contact us immediately",
            "call this number", "speak to an agent"
        ]
    }

    return [
        name
        for name, terms in checks.items()
        if any(term in normalized for term in terms)
    ]


# ============================================================
# 9. URL FEATURE EXTRACTION
# ============================================================

def extract_url_features(url):

    candidate = url
    parsed = urlsplit(candidate)

    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    full = candidate.lower()

    words = [
        "login",
        "verify",
        "secure",
        "account",
        "update",
        "bank",
        "wallet",
        "payment",
        "confirm",
        "signin",
        "password",
        "support"
    ]

    try:
        port_flag = int(parsed.port is not None)

    except ValueError:
        port_flag = 1

    return [[

        len(full),
        len(host),
        len(path),
        full.count("."),
        full.count("-"),
        full.count("@"),
        full.count("?"),
        full.count("="),
        full.count("%"),

        sum(c.isdigit() for c in host),

        int(parsed.scheme.lower() != "https"),

        int(
            bool(
                re.search(
                    r"^(?:\d{1,3}\.){3}\d{1,3}$",
                    host
                )
            )
        ),

        int("xn--" in host),

        sum(word in full for word in words),

        len(host.split(".")) if host else 0,

        int("//" in parsed.path),

        int(port_flag),

        int(bool(parsed.query)),

        int(bool(parsed.fragment))

    ]]


def get_url_indicators(candidate):

    parsed = urlsplit(candidate)

    indicators = []

    if parsed.scheme != "https":
        indicators.append("URL does not use HTTPS")

    if re.search(
        r"^(?:\d{1,3}\.){3}\d{1,3}$",
        parsed.hostname or ""
    ):
        indicators.append("IP address used as hostname")

    if "xn--" in (parsed.hostname or ""):
        indicators.append(
            "Internationalized domain requires additional inspection"
        )

    if "@" in parsed.netloc:
        indicators.append("Contains user information before the hostname")

    try:
        if parsed.port is not None:
            indicators.append("Uses a non-default explicit port")
    except ValueError:
        # normalize_url rejects invalid ports before this function is reached.
        pass

    if any(
        word in candidate.lower()
        for word in [
            "login",
            "verify",
            "bank",
            "payment"
        ]
    ):
        indicators.append(
            "Contains account or payment-related keywords"
        )

    return indicators


# ============================================================
# 10. BASIC APPLICATION ENDPOINTS
# ============================================================

@app.get("/")
def home():

    return {
        "application": "SentinelAI",
        "status": "online",
        "service": "AI Fraud Detection Engine",
        "version": "2.0.0"
    }


@app.get("/health")
def health():

    return {

        "status": "healthy" if text_artifact is not None and url_artifact is not None else "degraded",

        "text_model_loaded": text_artifact is not None,

        "url_model_loaded": url_artifact is not None,

        "text_model_note": text_model_status,

        "url_model_note": url_model_status,

        "audio_model_loaded": audio_model is not None,

        "audio_model_note": audio_model_status

    }


# ============================================================
# 11. TEXT FRAUD ANALYSIS
# ============================================================

@app.post("/analyze/text")
def analyze_text(request: TextRequest):

    if text_artifact is None:

        raise HTTPException(
            status_code=503,
            detail=text_model_status
        )

    probability, _, threshold, metadata = predict_positive_probability(
        text_artifact,
        [request.text],
        "Text analysis is temporarily unavailable because the local model could not make a prediction.",
    )

    prediction = int(probability >= threshold)

    score = score_from_probability(probability)

    return {

        "module": "text_analysis",

        "classification": (
            "SPAM" if prediction else "HAM"
        ),

        "risk_score": score,

        "risk_level": risk_level(score),

        "spam_probability": round(probability, 4),

        "decision_threshold": round(threshold, 4),

        "indicators": text_indicators(request.text),

        "model": metadata.get(
            "selected_model",
            "TF-IDF model"
        ),

        "notice": (
            "Spam probability is not a calibrated probability "
            "of fraud; interpret as a dataset-specific model score."
        )

    }




# ============================================================
# 12. IMAGE SCREENSHOT ANALYSIS (OCR + TEXT CLASSIFIER)
# ============================================================

@app.post("/analyze/image")
async def analyze_image(file: UploadFile = File(...)):
    """
    Extract visible text from an uploaded image using OCR,
    then evaluate the extracted text with the existing text model.
    Images are processed in memory and are not saved to disk.
    """

    allowed_types = {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/bmp",
        "image/tiff"
    }
    allowed_extensions = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
    validate_media_upload(
        file,
        allowed_types=allowed_types,
        allowed_extensions=allowed_extensions,
        label="image",
        supported_formats="JPG, PNG, WEBP, BMP, or TIFF",
    )

    image_bytes = await read_upload_limited(file, MAX_IMAGE_UPLOAD_BYTES, "image")

    try:
        from PIL import Image
        import pytesseract
        from io import BytesIO

        try:
            pytesseract.get_tesseract_version()
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail="Image OCR is unavailable because the local Tesseract executable could not be started.",
            ) from exc

        with Image.open(BytesIO(image_bytes)) as image:
            if image.width * image.height > 40_000_000:
                raise HTTPException(
                    status_code=413,
                    detail="Image dimensions are too large. Maximum supported size is 40 megapixels.",
                )
            image.verify()

        with Image.open(BytesIO(image_bytes)) as image:
            extracted_text = pytesseract.image_to_string(image.convert("RGB"), timeout=30)

    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "Image OCR dependencies are missing. Install Pillow and "
                "pytesseract, and ensure the Tesseract OCR engine is installed."
            )
        ) from exc
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(
            status_code=422,
            detail="Image OCR timed out. Try a smaller or clearer image.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail="The uploaded file could not be read as a valid image."
        ) from exc

    extracted_text = extracted_text.strip()

    if len(extracted_text) < 3:
        raise HTTPException(
            status_code=422,
            detail="No readable text was detected. Try a clearer image."
        )

    if text_artifact is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "OCR extracted text, but the text classifier is unavailable: "
                + text_model_status
            )
        )

    probability, _, threshold, metadata = predict_positive_probability(
        text_artifact,
        [extracted_text],
        "Image text was extracted, but the local text model could not make a prediction.",
    )
    prediction = int(probability >= threshold)
    score = score_from_probability(probability)

    return {
        "module": "image_analysis",
        "filename": file.filename,
        "extracted_text": extracted_text,
        "classification": "SPAM" if prediction else "HAM",
        "risk_score": score,
        "risk_level": risk_level(score),
        "spam_probability": round(probability, 4),
        "decision_threshold": round(threshold, 4),
        "indicators": text_indicators(extracted_text),
        "model": metadata.get("selected_model", "TF-IDF text classifier"),
        "ocr_engine": "Tesseract OCR",
        "notice": (
            "This result evaluates text extracted from the image. "
            "It does not detect visual image manipulation or guarantee "
            "that an image is safe."
        )
    }


# ============================================================
# 13. URL PHISHING ANALYSIS
# ============================================================

@app.post("/analyze/url")
def analyze_url(request: URLRequest):

    try:
        candidate = normalize_url(request.url)

    except URLValidationError as exc:

        raise HTTPException(
            status_code=422,
            detail=f"Invalid URL: {exc}"
        ) from exc

    if url_artifact is None:

        raise HTTPException(
            status_code=503,
            detail=url_model_status
        )

    probability, _, threshold, metadata = predict_positive_probability(
        url_artifact,
        extract_url_features(candidate),
        "URL analysis is temporarily unavailable because the local model could not make a prediction.",
    )

    prediction = int(probability >= threshold)

    score = score_from_probability(probability)

    indicators = get_url_indicators(candidate)

    return {

        "module": "url_analysis",

        "classification": (
            "SUSPICIOUS" if prediction else "LOW_SIGNAL"
        ),

        "risk_score": score,

        "risk_level": risk_level(score),

        "phishing_probability": round(probability, 4),

        "decision_threshold": round(threshold, 4),

        "indicators": indicators,

        "model": metadata.get(
            "selected_model",
            "Calibrated URL classifier"
        ),

        "dataset": metadata.get(
            "dataset",
            "Labelled URL dataset"
        ),

        "notice": (
            "This is a model score, not a guarantee "
            "that a URL is safe or malicious."
        )

    }


# ============================================================
# 14. MULTIMODAL FRAUD RISK ASSESSMENT
# ============================================================

@app.post("/analyze/multimodal")
def analyze_multimodal(request: MultimodalRequest):

    text = request.text.strip() if request.text else ""

    supplied_url = request.url.strip() if request.url else ""

    # At least one input is required.
    if not text and not supplied_url:

        raise HTTPException(
            status_code=422,
            detail="Provide at least a text message or a URL."
        )

    # Validate a supplied URL even if the URL model is temporarily unavailable.
    # Invalid evidence must not be silently represented as an unavailable or safe
    # modality when the text model can still run.
    candidate = None
    if supplied_url:
        try:
            candidate = normalize_url(supplied_url)
        except URLValidationError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid URL: {exc}",
            ) from exc

    results = {}

    unavailable_modalities = []

    all_indicators = []

    # --------------------------------------------------------
    # TEXT MODEL
    # --------------------------------------------------------

    if text:

        if text_artifact is None:

            unavailable_modalities.append({

                "module": "text_analysis",

                "reason": text_model_status

            })

        else:

            probability, _, threshold, metadata = predict_positive_probability(
                text_artifact,
                [text],
                "Text analysis is temporarily unavailable because the local model could not make a prediction.",
            )

            flagged = probability >= threshold

            indicators = text_indicators(text)

            results["text_analysis"] = {

                "classification": (
                    "SPAM" if flagged else "HAM"
                ),

                "risk_score": score_from_probability(probability),

                "decision_threshold": round(threshold, 4),

                "indicators": indicators,

                "model": metadata.get(
                    "selected_model",
                    "TF-IDF model"
                )

            }

            all_indicators.extend(indicators)

    # --------------------------------------------------------
    # URL MODEL
    # --------------------------------------------------------

    if supplied_url:

        if url_artifact is None:

            unavailable_modalities.append({

                "module": "url_analysis",

                "reason": url_model_status

            })

        else:

            probability, _, threshold, metadata = predict_positive_probability(
                url_artifact,
                extract_url_features(candidate),
                "URL analysis is temporarily unavailable because the local model could not make a prediction.",
            )

            flagged = probability >= threshold

            indicators = get_url_indicators(candidate)

            results["url_analysis"] = {

                "classification": (
                    "SUSPICIOUS" if flagged else "LOW_SIGNAL"
                ),

                "risk_score": score_from_probability(probability),

                "decision_threshold": round(threshold, 4),

                "indicators": indicators,

                "model": metadata.get(
                    "selected_model",
                    "Calibrated URL classifier"
                )

            }

            all_indicators.extend(indicators)

    # --------------------------------------------------------
    # CHECK MODEL AVAILABILITY
    # --------------------------------------------------------

    if not results:

        raise HTTPException(

            status_code=503,

            detail={

                "message": (
                    "No requested analysis model is currently available."
                ),

                "unavailable_modalities": unavailable_modalities

            }

        )

    # --------------------------------------------------------
    # COMBINE MODEL SCORES
    # --------------------------------------------------------

    scores = [

        item["risk_score"]

        for item in results.values()

    ]

    # Use the highest available model score.
    combined_score = max(scores)

    text_flagged = (

        results.get(
            "text_analysis", {}
        ).get("classification") == "SPAM"

    )

    url_flagged = (

        results.get(
            "url_analysis", {}
        ).get("classification") == "SUSPICIOUS"

    )

    # Small heuristic boost if both models flag risk.
    if text_flagged and url_flagged:

        combined_score = min(
            100,
            combined_score + 10
        )

    combined_level = multimodal_risk_level(
        combined_score
    )

    # --------------------------------------------------------
    # RECOMMENDATION
    # --------------------------------------------------------

    if text_flagged and url_flagged:

        recommendation = (
            "High caution: both text and URL models "
            "detected suspicious signals."
        )

    elif combined_score >= 70:
        recommendation = (
            "High caution: an available model produced a high-risk signal. "
            "Verify the request independently before taking action."
        )

    elif text_flagged or url_flagged:

        recommendation = (
            "Caution: at least one model detected "
            "suspicious signals."
        )

    else:

        recommendation = (
            "No strong suspicious signal detected by the "
            "available models. Remain cautious."
        )

    # --------------------------------------------------------
    # FINAL RESPONSE
    # --------------------------------------------------------

    return {

        "module": "multimodal_analysis",

        "combined_risk_score": combined_score,

        "combined_risk_level": combined_level,

        "recommendation": recommendation,

        "analyses": results,

        "indicators": list(
            dict.fromkeys(all_indicators)
        ),

        "unavailable_modalities": unavailable_modalities,

        "analysis_coverage": list(
            results.keys()
        ),

        "notice": (
            "The combined score is a heuristic risk indicator, "
            "not a calibrated probability of fraud. Text and URL "
            "models use separate datasets and their scores should "
            "not be interpreted as directly comparable fraud "
            "probabilities. An unavailable modality is reported "
            "separately and does not make the submitted evidence safe."
        )

    }

# ============================================================
# 15. OFFLINE AUDIO ANALYSIS (LOCAL SPEECH-TO-TEXT + CLASSIFIER)
# ============================================================



def audio_fraud_indicators(transcript):
    """Detect common spoken social-engineering patterns; these are warnings, not proof."""
    text = " ".join((transcript or "").lower().split())
    checks = {
        "Request for payment card or account details": [
            "account number", "account numbers", "card number", "card numbers",
            "card details", "confirm your card", "credit card", "debit card",
            "card holder", "cardholder"
        ],
        "Request for security credentials": [
            "tell me your security code", "provide your security code",
            "share your security code", "read me your security code",
            "what is your security code", "tell me your otp",
            "provide your otp", "share your otp", "read me your otp",
            "tell me your pin", "provide your pin", "share your pin",
            "tell me your password", "provide your password",
            "share your password", "what is your cvv"
        ],
        "Claim of financial or security authority": [
            "fraud department", "fraud watch", "security division",
            "card security department", "bank security", "visa",
            "mastercard", "card services"
        ],
        "Promise of fraud protection or coverage": [
            "fraud protection", "providing protection", "protect all",
            "protect your", "cover any fraud", "fraud charge",
            "underwrite", "security protection"
        ],
        "Urgency or pressure": [
            "urgent", "immediately", "right away", "without delay",
            "act now", "today only"
        ]
    }
    return [
        label for label, phrases in checks.items()
        if any(phrase in text for phrase in phrases)
    ]


def audio_rule_risk_score(indicators):
    """Conservative rule-based risk score; never presented as a probability."""
    found = set(indicators)
    has_financial_details = "Request for payment card or account details" in found
    has_authority = "Claim of financial or security authority" in found
    has_protection_pitch = "Promise of fraud protection or coverage" in found
    has_credentials = "Request for security credentials" in found

    if has_credentials:
        return 90
    if has_financial_details and (has_authority or has_protection_pitch):
        return 85
    if has_financial_details:
        return 65
    if has_authority and has_protection_pitch:
        return 55
    if found:
        return 40
    return 0


@app.post("/analyze/audio")
async def analyze_audio(file: UploadFile = File(...)):
    """Transcribe an audio upload locally, then classify its transcript."""

    allowed_types = {
        "audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp3",
        "audio/mp4", "audio/x-m4a", "audio/m4a", "audio/webm",
        "audio/ogg", "audio/flac", "audio/x-flac"
    }
    allowed_extensions = {".wav", ".mp3", ".m4a", ".mp4", ".webm", ".ogg", ".flac"}
    extension = validate_media_upload(
        file,
        allowed_types=allowed_types,
        allowed_extensions=allowed_extensions,
        label="audio",
        supported_formats="WAV, MP3, M4A, WEBM, OGG, or FLAC",
    )

    audio_bytes = await read_upload_limited(file, MAX_AUDIO_UPLOAD_BYTES, "audio")

    if text_artifact is None:
        raise HTTPException(status_code=503, detail="Audio was received, but the text classifier is unavailable: " + text_model_status)

    speech_model = get_offline_speech_model()

    temp_path = None
    try:
        suffix = extension if extension in allowed_extensions else ".audio"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            temp_file.write(audio_bytes)
            temp_path = temp_file.name
        segments, info = speech_model.transcribe(temp_path, beam_size=5, vad_filter=True)
        transcript = " ".join(segment.text.strip() for segment in segments).strip()
    except Exception as exc:
        raise HTTPException(status_code=422, detail="The audio could not be decoded or transcribed. Check that FFmpeg is installed and the file is valid.") from exc
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

    if len(transcript) < 3:
        raise HTTPException(status_code=422, detail="No clear speech was detected in the audio.")

    probability, _, threshold, metadata = predict_positive_probability(
        text_artifact,
        [transcript],
        "Audio was transcribed, but the local text model could not make a prediction.",
    )
    model_prediction = int(probability >= threshold)
    model_score = score_from_probability(probability)

    # Combine the SMS-trained model signal with explainable audio-specific
    # social-engineering rules. This score is a heuristic, not a probability.
    indicators = list(dict.fromkeys(
        text_indicators(transcript) + audio_fraud_indicators(transcript)
    ))
    rule_score = audio_rule_risk_score(indicators)
    score = max(model_score, rule_score)

    if rule_score >= 40 or model_prediction:
        classification = "SUSPICIOUS"
    else:
        classification = "LOW_SIGNAL"

    if score >= 70:
        recommendation = (
            "High caution: do not share card numbers, account details, PINs, "
            "CVVs, passwords, or verification codes. Contact the institution "
            "using a phone number from its official website or your card."
        )
    elif score >= 35:
        recommendation = (
            "Use caution. Independently verify the caller before sharing "
            "personal or financial information."
        )
    else:
        recommendation = (
            "No strong warning pattern was detected. This does not prove "
            "that the recording or caller is safe."
        )

    return {
        "module": "audio_analysis",
        "filename": file.filename,
        "transcript": transcript,
        "detected_language": getattr(info, "language", None),
        "classification": classification,
        "model_classification": "SPAM" if model_prediction else "HAM",
        "risk_score": score,
        "risk_level": risk_level(score),
        "spam_probability": round(probability, 4),
        "model_risk_score": model_score,
        "audio_rule_risk_score": rule_score,
        "decision_threshold": round(threshold, 4),
        "indicators": indicators,
        "recommendation": recommendation,
        "model": metadata.get("selected_model", "TF-IDF text classifier"),
        "speech_model": "Faster-Whisper base (local CPU)",
        "notice": (
            "The risk score combines an SMS-trained text model with "
            "explainable audio-specific warning rules. It is a heuristic, "
            "not a calibrated probability or proof of fraud. Transcription "
            "and analysis evaluate spoken words only; they do not identify "
            "speakers, detect voice cloning, or guarantee that audio is safe."
        )
    }



# ============================================================
# 16. VIDEO ANALYSIS (SAMPLED-FRAME OCR + OPTIONAL AUDIO TRANSCRIPTION)
# ============================================================

def video_fraud_indicators(content):
    """Explainable warning patterns for scam scripts found in video speech or OCR text."""
    text = " ".join((content or "").lower().split())
    checks = {
        "Government agency impersonation": [
            "hm revenue and customs", "her majesty's revenue and customs",
            "hmrc", "internal revenue service", "irs", "tax office",
            "revenue and customs", "government department"
        ],
        "Threat of legal action or penalties": [
            "legal action", "legal actions", "court action", "arrest warrant",
            "warrant for your arrest", "prosecution", "you will be prosecuted",
            "face prosecution", "penalty will be imposed", "legal proceedings"
        ],
        "Pressure to respond through a phone menu": [
            "press 1", "press one", "press 2", "press two",
            "press a number", "press the number"
        ],
        "Claim of an official notice or returned letter": [
            "official letter", "official notice", "letter sent to you",
            "returned back", "returned to sender", "documentation department"
        ],
        "Urgency or immediate consequences": [
            "shortly", "immediately", "within 24 hours", "without delay",
            "final warning", "act now"
        ]
    }
    return [
        label for label, phrases in checks.items()
        if any(phrase in text for phrase in phrases)
    ]


def video_rule_risk_score(indicators):
    """Map explainable video-script warnings to a conservative heuristic score."""

    found = set(indicators)
    if "Request for security credentials" in found:
        return 90
    if (
        "Government agency impersonation" in found
        and "Threat of legal action or penalties" in found
    ):
        return 85
    if "Request for payment card or account details" in found:
        return 75
    if "Threat of legal action or penalties" in found:
        return 65
    if "Government agency impersonation" in found:
        return 55
    if found:
        return 40
    return 0


@app.post("/analyze/video")
async def analyze_video(file: UploadFile = File(...)):
    """
    Inspect a short video by sampling frames for visible text and, when
    present, transcribing its audio. This is not deepfake detection.
    """
    allowed_types = {
        "video/mp4", "video/quicktime", "video/x-matroska",
        "video/webm", "video/x-msvideo", "video/avi"
    }
    allowed_extensions = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
    extension = validate_media_upload(
        file,
        allowed_types=allowed_types,
        allowed_extensions=allowed_extensions,
        label="video",
        supported_formats="MP4, MOV, MKV, WEBM, or AVI",
    )

    video_bytes = await read_upload_limited(file, MAX_VIDEO_UPLOAD_BYTES, "video")

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise HTTPException(
            status_code=503,
            detail="Video processing requires both FFmpeg and FFprobe to be available on the server PATH."
        )

    if text_artifact is None:
        raise HTTPException(status_code=503, detail="The text classifier is unavailable: " + text_model_status)

    temp_dir = tempfile.mkdtemp(prefix="sentinelai_video_")
    video_path = os.path.join(temp_dir, "input" + (extension or ".mp4"))
    audio_path = os.path.join(temp_dir, "audio.wav")
    frames_dir = os.path.join(temp_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    try:
        with open(video_path, "wb") as temp_video:
            temp_video.write(video_bytes)

        probe = subprocess.run(
            [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", video_path],
            capture_output=True, text=True, timeout=30, check=True
        )
        media_info = json.loads(probe.stdout or "{}")
        streams = media_info.get("streams", [])
        video_stream = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
        audio_stream = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)

        if video_stream is None:
            raise HTTPException(status_code=422, detail="The uploaded file does not contain a video stream.")

        duration = float(media_info.get("format", {}).get("duration") or 0)
        if not math.isfinite(duration) or duration < 0:
            raise HTTPException(status_code=422, detail="The video duration could not be determined safely.")
        if duration and duration > 180:
            raise HTTPException(status_code=413, detail="Video is longer than the 3-minute analysis limit.")

        # Always inspect the initial frame, then sample at most one more frame
        # every five seconds.  Starting an fps filter alone skips clips shorter
        # than five seconds on some FFmpeg versions. PNG avoids platform-specific
        # MJPEG failures for non-full-range YUV input and keeps OCR frames lossless.
        subprocess.run(
            [
                ffmpeg, "-v", "error", "-i", video_path,
                "-vf", "scale=1280:-1:force_original_aspect_ratio=decrease",
                "-frames:v", "1", os.path.join(frames_dir, "frame_000.png")
            ],
            capture_output=True, text=True, timeout=60, check=True
        )
        subprocess.run(
            [
                ffmpeg, "-v", "error", "-ss", "5", "-i", video_path,
                "-vf", "fps=1/5,scale=1280:-1:force_original_aspect_ratio=decrease",
                "-frames:v", "11", os.path.join(frames_dir, "frame_%03d.png")
            ],
            capture_output=True, text=True, timeout=60, check=True
        )
        frame_files = sorted(
            os.path.join(frames_dir, name) for name in os.listdir(frames_dir)
            if name.lower().endswith(".png")
        )

        extracted_parts = []
        try:
            from PIL import Image
            import pytesseract
            try:
                pytesseract.get_tesseract_version()
            except Exception as exc:
                raise HTTPException(
                    status_code=503,
                    detail="Video OCR is unavailable because the local Tesseract executable could not be started.",
                ) from exc
            for frame_path in frame_files:
                with Image.open(frame_path) as frame:
                    visible_text = pytesseract.image_to_string(frame.convert("RGB"), timeout=30).strip()
                    if visible_text:
                        extracted_parts.append(visible_text)
        except ImportError as exc:
            raise HTTPException(
                status_code=503,
                detail="Video frame OCR requires Pillow and pytesseract. Install them in the ai-engine environment."
            ) from exc
        except HTTPException:
            raise
        except RuntimeError as exc:
            raise HTTPException(
                status_code=422,
                detail="Video frame OCR timed out. Try a shorter or lower-resolution video.",
            ) from exc
        except Exception as exc:
            raise HTTPException(status_code=422, detail="Could not read sampled video frames for OCR.") from exc

        extracted_text = "\n".join(dict.fromkeys(extracted_parts)).strip()

        transcript = ""
        detected_language = None
        unavailable_modalities = []
        if audio_stream is not None:
            try:
                speech_model = get_offline_speech_model()
            except HTTPException as exc:
                unavailable_modalities.append({"module": "audio", "reason": exc.detail})
            else:
                subprocess.run(
                    [ffmpeg, "-v", "error", "-i", video_path, "-vn", "-ac", "1", "-ar", "16000", "-t", "180", "-y", audio_path],
                    capture_output=True, text=True, timeout=90, check=True
                )
                segments, info = speech_model.transcribe(audio_path, beam_size=5, vad_filter=True)
                transcript = " ".join(segment.text.strip() for segment in segments).strip()
                detected_language = getattr(info, "language", None)

        if len(transcript) < 3 and len(extracted_text) < 3:
            if unavailable_modalities:
                raise HTTPException(status_code=503, detail=unavailable_modalities[0]["reason"])
            raise HTTPException(
                status_code=422,
                detail="No readable text or clear speech was detected in the sampled video."
            )

        _, _, metadata = unpack_artifact(text_artifact)
        indicators = []
        modality_scores = {}

        if len(transcript) >= 3:
            audio_probability, _, _, _ = predict_positive_probability(
                text_artifact,
                [transcript],
                "Video audio was transcribed, but the local text model could not make a prediction.",
            )
            audio_model_score = score_from_probability(audio_probability)
            audio_indicators = list(dict.fromkeys(
                text_indicators(transcript)
                + audio_fraud_indicators(transcript)
                + video_fraud_indicators(transcript)
            ))
            audio_rules = max(
                audio_rule_risk_score(audio_indicators),
                video_rule_risk_score(audio_indicators),
            )
            modality_scores["audio"] = max(audio_model_score, audio_rules)
            indicators.extend(audio_indicators)

        if len(extracted_text) >= 3:
            image_probability, _, _, _ = predict_positive_probability(
                text_artifact,
                [extracted_text],
                "Video text was extracted, but the local text model could not make a prediction.",
            )
            image_score = score_from_probability(image_probability)
            image_indicators = list(dict.fromkeys(
                text_indicators(extracted_text)
                + video_fraud_indicators(extracted_text)
            ))
            visual_rules = video_rule_risk_score(image_indicators)
            modality_scores["visual_text"] = max(image_score, visual_rules)
            indicators.extend(image_indicators)

        score = max(modality_scores.values()) if modality_scores else 0
        flagged = score >= 35
        recommendation = (
            "High caution: do not share financial details or verification codes. Verify any claims independently using official contact details."
            if score >= 70 else
            "Use caution and independently verify requests for personal or financial information."
            if flagged else
            "No strong warning pattern was detected in the sampled content. This does not prove the video is safe."
        )

        return {
            "module": "video_analysis",
            "filename": file.filename,
            "risk_score": score,
            "risk_level": risk_level(score),
            "classification": "SUSPICIOUS" if flagged else "LOW_SIGNAL",
            "recommendation": recommendation,
            "transcript": transcript,
            "detected_language": detected_language,
            "extracted_text": extracted_text,
            "sampled_frame_count": len(frame_files),
            "analysis_coverage": list(modality_scores.keys()),
            "unavailable_modalities": unavailable_modalities,
            "modality_risk_scores": modality_scores,
            "indicators": list(dict.fromkeys(indicators)),
            "model": metadata.get("selected_model", "TF-IDF text classifier"),
            "speech_model": "Faster-Whisper base (local CPU)" if transcript else None,
            "notice": (
                "Video analysis samples up to 12 frames and checks visible text with OCR; "
                "if audio is present, it transcribes speech and checks the transcript. "
                "An unavailable modality is reported separately and does not make the video safe. "
                "The risk score is a heuristic, not a calibrated probability or proof of fraud. "
                "This endpoint does not detect deepfakes, visual manipulation, speaker identity, "
                "or guarantee that a video is safe."
            )
        }

    except HTTPException:
        raise
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=422, detail="Video processing timed out. Try a shorter video.") from exc
    except subprocess.CalledProcessError as exc:
        raise HTTPException(status_code=422, detail="FFmpeg could not process this video. Check that the file is valid.") from exc
    except Exception as exc:
        logger.exception("Unexpected video analysis failure")
        raise HTTPException(status_code=422, detail="The video could not be analyzed. Check the file format and try another clip.") from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


# ============================================================
# DEEPFAKE IMAGE DETECTION
# ============================================================

@app.post("/analyze/deepfake/image")
async def analyze_deepfake_image(file: UploadFile = File(...)):
    """
    Analyse an uploaded image using the experimental
    AI-generated face image classifier.
    """

    allowed_types = {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/bmp",
        "image/tiff"
    }

    allowed_extensions = {
        ".jpg", ".jpeg", ".png", ".webp",
        ".bmp", ".tif", ".tiff"
    }

    validate_media_upload(
        file,
        allowed_types=allowed_types,
        allowed_extensions=allowed_extensions,
        label="image",
        supported_formats="JPG, PNG, WEBP, BMP, or TIFF",
    )

    image_bytes = await read_upload_limited(
        file, MAX_IMAGE_UPLOAD_BYTES, "image"
    )

    try:
        from io import BytesIO
        from PIL import Image

        with Image.open(BytesIO(image_bytes)) as image:
            if image.width * image.height > 40_000_000:
                raise HTTPException(
                    status_code=413,
                    detail="Image dimensions exceed the 40-megapixel limit."
                )
            image.verify()

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail="The uploaded file is not a valid image."
        ) from exc

    try:
        from deepfake.detector import detect_image

        with Image.open(BytesIO(image_bytes)) as image:
            result = detect_image(image.copy())

    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Deepfake detection dependencies are unavailable."
        ) from exc
    except Exception as exc:
        logger.exception("Deepfake image detection failed")
        raise HTTPException(
            status_code=503,
            detail="The deepfake image detector could not complete the analysis."
        ) from exc

    return {
        "module": "deepfake_image_analysis",
        "filename": file.filename,
        **result
    }                                                                          
# ============================================================
# DEEPFAKE VIDEO DETECTION
# ============================================================

@app.post("/analyze/deepfake/video")
async def analyze_deepfake_video(file: UploadFile = File(...)):
    """
    Analyse sampled video frames using the experimental
    AI-generated face image classifier.
    """

    allowed_types = {
        "video/mp4", "video/quicktime", "video/x-matroska",
        "video/webm", "video/x-msvideo", "video/avi"
    }
    allowed_extensions = {".mp4", ".mov", ".mkv", ".webm", ".avi"}

    extension = validate_media_upload(
        file,
        allowed_types=allowed_types,
        allowed_extensions=allowed_extensions,
        label="video",
        supported_formats="MP4, MOV, MKV, WEBM, or AVI",
    )

    video_bytes = await read_upload_limited(
        file, MAX_VIDEO_UPLOAD_BYTES, "video"
    )

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")

    if not ffmpeg or not ffprobe:
        raise HTTPException(
            status_code=503,
            detail="Video processing requires FFmpeg and FFprobe."
        )

    temp_dir = tempfile.mkdtemp(prefix="sentinelai_deepfake_")
    video_path = os.path.join(temp_dir, "input" + extension)

    try:
        with open(video_path, "wb") as temp_video:
            temp_video.write(video_bytes)

        probe = subprocess.run(
            [
                ffprobe, "-v", "error",
                "-show_streams", "-show_format",
                "-of", "json", video_path
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=True
        )

        media_info = json.loads(probe.stdout or "{}")
        streams = media_info.get("streams", [])

        video_stream = next(
            (
                stream for stream in streams
                if stream.get("codec_type") == "video"
            ),
            None
        )

        if video_stream is None:
            raise HTTPException(
                status_code=422,
                detail="The uploaded file does not contain a video stream."
            )

        duration = float(
            media_info.get("format", {}).get("duration") or 0
        )

        if not math.isfinite(duration) or duration < 0:
            raise HTTPException(
                status_code=422,
                detail="Video duration could not be determined."
            )

        if duration and duration > 180:
            raise HTTPException(
                status_code=413,
                detail="Video is longer than the 3-minute analysis limit."
            )

        from deepfake.video_detector import detect_video

        result = detect_video(video_path)

        return {
            "module": "deepfake_video_analysis",
            "filename": file.filename,
            **result
        }

    except HTTPException:
        raise

    except subprocess.TimeoutExpired as exc:
        raise HTTPException(
            status_code=422,
            detail="Video processing timed out."
        ) from exc

    except subprocess.CalledProcessError as exc:
        raise HTTPException(
            status_code=422,
            detail="FFmpeg could not process this video."
        ) from exc

    except Exception as exc:
        logger.exception("Deepfake video detection failed")
        raise HTTPException(
            status_code=503,
            detail="Deepfake video analysis could not be completed."
        ) from exc

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)



# ============================================================
# 17. BEHAVIOR-BASED ACCOUNT RISK SCREENING
# ============================================================

@app.post("/analyze/behavior")
def analyze_behavior(request: BehaviorRequest):
    """
    Screen supplied account/session signals using transparent rules.
    This is a heuristic baseline, not a trained behavioral ML model.
    """
    data = request.model_dump(exclude_none=True)
    if not data:
        raise HTTPException(
            status_code=422,
            detail="Provide at least one behavioral signal to analyze."
        )

    score = 0
    indicators = []

    failed = request.failed_login_attempts
    if failed is not None:
        if failed >= 5:
            score += 35
            indicators.append("Repeated failed login attempts")
        elif failed >= 3:
            score += 25
            indicators.append("Multiple failed login attempts")

    velocity = request.transactions_last_hour
    if velocity is not None:
        if velocity >= 10:
            score += 30
            indicators.append("Very high transaction velocity")
        elif velocity >= 5:
            score += 20
            indicators.append("Elevated transaction velocity")

    amount = request.transaction_amount
    average = request.average_transaction_amount
    if amount is not None and average is not None:
        if average == 0 and amount > 0:
            score += 25
            indicators.append("Transaction amount differs from zero historical average")
        elif average > 0 and amount >= 3 * average:
            score += 25
            indicators.append("Transaction amount is at least three times the supplied average")
        elif average > 0 and amount >= 2 * average:
            score += 15
            indicators.append("Transaction amount is at least twice the supplied average")

    if request.new_device is True:
        score += 15
        indicators.append("Login from a new device")
    if request.new_location is True:
        score += 15
        indicators.append("Login from a new location")
    if request.impossible_travel is True:
        score += 35
        indicators.append("Impossible-travel signal reported")
    if request.password_reset_recent is True:
        score += 10
        indicators.append("Recent password reset")
    if request.account_age_days is not None and request.account_age_days <= 7:
        score += 10
        indicators.append("Recently created account")

    score = min(score, 100)
    flagged = score >= 35

    if score >= 70:
        recommendation = (
            "High caution: step up identity verification and review the "
            "session and transaction before approving activity."
        )
    elif flagged:
        recommendation = (
            "Review this activity and consider additional verification "
            "before approving sensitive actions."
        )
    else:
        recommendation = (
            "No strong warning pattern was identified in the supplied "
            "signals. This does not establish that the activity is safe."
        )

    return {
        "module": "behavior_analysis",
        "risk_score": score,
        "risk_level": risk_level(score),
        "classification": "SUSPICIOUS" if flagged else "LOW_SIGNAL",
        "indicators": indicators,
        "signals_received": sorted(data.keys()),
        "recommendation": recommendation,
        "notice": (
            "This endpoint uses transparent, manually defined rules over "
            "the behavioral signals supplied by the caller. It is not a "
            "trained behavioral machine-learning model, does not verify "
            "the accuracy of the inputs, and its score is not a calibrated "
            "probability of fraud. Missing signals are not treated as safe."
        )
    }
