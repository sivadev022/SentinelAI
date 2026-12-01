# Functional test cases

The test cases are executed through the FastAPI public routes. They test successful local paths or explicit dependency-unavailable handling; they do not provide classification accuracy without a labelled dataset.

- **Text/SMS — OTP/urgency text request**: HTTP 200 with a bounded text_analysis score and thresholded SPAM/HAM classification
- **URL phishing — Lexically suspicious URL**: HTTP 200 with SUSPICIOUS url_analysis and bounded score/probability
- **Multimodal — Text and URL combined**: HTTP 200 with text_analysis and url_analysis coverage; combiner score follows documented maximum/boost rule
- **Account behavior — Low-signal rules**: HTTP 200; LOW_SIGNAL, zero score, and no indicators
- **Account behavior — High-risk rules**: HTTP 200; SUSPICIOUS, score capped at 100, and failed-login/impossible-travel indicators
- **Image OCR + text — OCR-readable screenshot**: HTTP 200 with Tesseract OCR text containing URGENT and OTP plus bounded text-model score
- **Audio transcription + text/rules — Valid silent WAV with offline-only model loading**: HTTP 422 with 'No clear speech was detected' when local Whisper is available; otherwise clear HTTP 503
- **Video OCR + optional audio — Generated one-second OCR-readable video without audio**: HTTP 200 with visual_text-only coverage, OCR text containing URGENT and OTP, and bounded score
- **Deepfake image — Repository face-image fixture in offline mode**: HTTP 200 with a valid deepfake assessment and bounded output scores if cached third-party weights are available; otherwise clear HTTP 503
- **Deepfake video — Repository video fixture in offline mode**: HTTP 200 with a valid frame-sampled assessment and bounded score if cached third-party weights are available; otherwise clear HTTP 503
