
from PIL import Image
from transformers import pipeline
import torch


MODEL_NAME = "desireemcv/vit-face-real-vs-fake"

_detector = None


def load_detector():
    """Load the pretrained deepfake classifier once."""
    global _detector

    if _detector is None:
        device = "mps" if torch.backends.mps.is_available() else "cpu"

        _detector = pipeline(
            "image-classification",
            model=MODEL_NAME,
            device=device
        )

    return _detector


def detect_image(image: Image.Image):
    """
    Analyse an image for signs of AI-generated facial imagery.

    The model is not proof that an image is authentic or fake.
    """

    if not isinstance(image, Image.Image):
        raise TypeError("Expected a PIL Image.")

    image = image.convert("RGB")

    predictions = load_detector()(image)

    scores = {
        item["label"].upper(): float(item["score"])
        for item in predictions
    }

    fake_score = scores.get("FAKE", 0.0)
    real_score = scores.get("REAL", 0.0)

    predicted_label = max(scores, key=scores.get)
    confidence = scores[predicted_label]

    if confidence < 0.70:
        assessment = "INCONCLUSIVE"
    elif predicted_label == "FAKE":
        assessment = "POTENTIALLY_AI_GENERATED"
    else:
        assessment = "LIKELY_AUTHENTIC"

    return {
        "assessment": assessment,
        "predicted_label": predicted_label,
        "confidence": round(confidence * 100, 2),
        "fake_score": round(fake_score * 100, 2),
        "real_score": round(real_score * 100, 2),
        "model": MODEL_NAME,
        "notice": (
            "Experimental AI-generated face image classifier. "
            "Scores are model outputs, not calibrated probabilities. "
            "It does not establish image authenticity or detect every "
            "type of face swap or manipulation."
        )
    }
