# SentinelAI API reference

The React application calls the Spring Boot API at `/api`. Spring Boot validates
uploads and proxies analysis requests to the FastAPI engine. Do not call the AI
engine directly from the browser.

All JSON requests use `Content-Type: application/json`. All media requests use
`multipart/form-data` with a part named `file`.

## Health

### `GET /api/health`

Returns the Spring Boot service status.

```json
{"project":"SentinelAI","backend":"Spring Boot","status":"UP"}
```

### `GET /api/health/ai-engine`

Returns the FastAPI status and local-model availability. `status` is `healthy`
only when the text and URL artifacts loaded successfully. Audio and deepfake
models are loaded only when needed.

```json
{
  "status":"healthy",
  "text_model_loaded":true,
  "url_model_loaded":true,
  "audio_model_loaded":false,
  "audio_model_note":"Offline speech model has not been downloaded or loaded."
}
```

## Account endpoints

Account registration and login are available only when Spring Boot runs with
the `postgres` profile. Passwords are BCrypt-hashed before storage and are
never returned by the API.

### `POST /api/auth/register`

Request:

```json
{"fullName":"Security Analyst","email":"analyst@example.com","password":"SecurePassword9"}
```

The password must be 12–72 UTF-8 bytes and include uppercase, lowercase, and
numeric characters. A duplicate email returns `409`; unavailable persistence
returns `503` with a configuration message.

### `POST /api/auth/login`

Request:

```json
{"email":"analyst@example.com","password":"SecurePassword9"}
```

Valid credentials return the safe profile fields `id`, `fullName`, `email`, and
`createdAt`. Invalid credentials return `401` with the same generic message
whether the account is unknown or the password is incorrect. This endpoint
does not issue a session or token, so it must not be treated as persistent API
authentication.

## JSON analysis endpoints

### `POST /api/analyze/text`

Request: `{"text":"..."}`. Text must contain 3–10,000 characters.

Response fields: `module` (`text_analysis`), `classification` (`SPAM` or
`HAM`), `risk_score` (0–100), `risk_level`, `spam_probability`,
`decision_threshold`, `indicators`, `model`, and `notice`.

### `POST /api/analyze/url`

Request: `{"url":"https://example.org"}`. The URL must be 4–2,048
characters and use HTTP or HTTPS with a hostname. SentinelAI parses the URL
locally; it does not open or visit it.

Response fields: `module` (`url_analysis`), `classification` (`SUSPICIOUS` or
`LOW_SIGNAL`), `risk_score`, `risk_level`, `phishing_probability`,
`decision_threshold`, `indicators`, `model`, `dataset`, and `notice`.

### `POST /api/analyze/multimodal`

Request: `{"text":"optional message","url":"optional URL"}`. At least
one non-empty value is required.

Response fields: `module` (`multimodal_analysis`), `combined_risk_score`,
`combined_risk_level`, `recommendation`, `analyses` (the available text and/or
URL results), `indicators`, `analysis_coverage`, `unavailable_modalities`, and
`notice`. Missing models are reported in `unavailable_modalities`; this is not
a safe result for that evidence.

### `POST /api/analyze/behavior`

Request contains one or more of these caller-supplied signals:

| Field | Type and accepted range |
| --- | --- |
| `failed_login_attempts` | integer, 0–100 |
| `transactions_last_hour` | integer, 0–1,000 |
| `transaction_amount` | non-negative number |
| `average_transaction_amount` | non-negative number |
| `new_device`, `new_location`, `impossible_travel`, `password_reset_recent` | boolean |
| `account_age_days` | integer, 0–36,500 |

Response fields: `module` (`behavior_analysis`), `classification`,
`risk_score`, `risk_level`, `indicators`, `signals_received`,
`recommendation`, and `notice`. This is transparent rule-based screening, not
a trained behaviour model.

## Media endpoints

Spring Boot checks the filename extension, supplied MIME type, and upload size
before it forwards a file. FastAPI repeats these checks and then decodes the
media. An allowed filename is not treated as proof that binary content is safe.

| Endpoint | Formats and size | Response fields |
| --- | --- | --- |
| `POST /api/analyze/image` | JPG, PNG, WEBP, BMP, TIFF; 8 MB | `module`, `filename`, `extracted_text`, text classification and score fields, `ocr_engine`, `notice` |
| `POST /api/analyze/audio` | WAV, MP3, M4A, WEBM, OGG, FLAC; 20 MB | `module`, `filename`, `transcript`, `detected_language`, classification and score fields, `audio_rule_risk_score`, `recommendation`, `speech_model`, `notice` |
| `POST /api/analyze/video` | MP4, MOV, MKV, WEBM, AVI; 100 MB and a decoded duration up to 3 minutes | `module`, `filename`, classification and score fields, `transcript`, `extracted_text`, `sampled_frame_count`, `analysis_coverage`, `unavailable_modalities`, `modality_risk_scores`, `indicators`, `notice` |
| `POST /api/analyze/deepfake/image` | JPG, PNG, WEBP, BMP, TIFF; 8 MB | `module`, `filename`, `assessment`, `predicted_label`, `confidence`, `fake_score`, `real_score`, `model`, `notice` |
| `POST /api/analyze/deepfake/video` | MP4, MOV, MKV, WEBM, AVI; 100 MB and a decoded duration up to 3 minutes | `module`, `filename`, `assessment`, `average_fake_score`, `frames_analysed`, `suspicious_frames`, `inconclusive_frames`, `frame_results`, `notice` |

Image and video screening extract text or sample frames; they do not make a
guarantee about media authenticity. The deepfake routes use an experimental
third-party face-image classifier. Their scores are model outputs, not proof
that media is authentic or manipulated.

Audio needs a locally available Faster-Whisper `base` model and FFmpeg.
Image/video OCR needs the Tesseract executable. A missing optional dependency
or model returns a `503` with an explanation instead of a fabricated result.

Example upload:

```bash
curl -X POST http://127.0.0.1:8081/api/analyze/image \
  -F 'file=@./message.png;type=image/png'
```

## Optional history

### `GET /api/history`

Available when Spring Boot runs with its default `postgres` profile (or when
`SPRING_PROFILES_ACTIVE=postgres` is set explicitly).
It returns up to 100 newest summary records:

```json
[
  {
    "id": 1,
    "module": "TEXT_ANALYSIS",
    "outcome": "SPAM",
    "riskScore": 91,
    "riskLevel": "HIGH",
    "createdAt": "2026-11-25T12:00:00Z"
  }
]
```

Only the module, outcome, bounded score, risk level, and completion time are
stored. Submitted text, URLs, OCR text, audio transcripts, filenames, and
uploaded media are not stored.

## Errors

FastAPI validation and processing errors are relayed as:

```json
{"detail":"A clear explanation of the problem."}
```

Spring Boot upload/request errors use:

```json
{"error":"Upload rejected","message":"A clear explanation of the problem."}
```

Typical status codes are `400` for an empty/invalid request, `413` for a size
limit, `415` for an unsupported media type, `422` for content that cannot be
validated or decoded, and `503` when the AI engine or an optional local model
is unavailable.
