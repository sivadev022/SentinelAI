# SentinelAI

SentinelAI is a final-year academic prototype for multimodal fraud-risk screening. It has a React user interface, a Java/Spring Boot API layer, and a Python/FastAPI analysis engine. Its scores and indicators are screening aids, not proof that content is fraudulent, safe, authentic, or manipulated.

## Architecture

```text
React + Vite frontend
        |
        | HTTP requests to /api
        v
Spring Boot backend (port 8081)
        |
        | validated proxy request with timeouts
        v
FastAPI AI engine (port 8000)
        |
        +-- scikit-learn text and URL models
        +-- Tesseract OCR / FFmpeg media processing
        +-- optional Faster-Whisper speech-to-text
        +-- optional Hugging Face + PyTorch deepfake classifier
```

The browser never calls FastAPI directly. In local development it calls Spring Boot at `http://127.0.0.1:8081/api`; in Docker, Nginx forwards `/api` to Spring Boot.

## Implemented modules

| Module | Implementation | Important limit |
| --- | --- | --- |
| Text analysis | Scikit-learn TF-IDF classifier trained from the UCI SMS Spam Collection | A spam signal is not a fraud diagnosis. |
| URL analysis | Calibrated lexical URL classifier | Uses locally stored, separately labelled PhishTank and UCI data. URLs are parsed offline and never visited. |
| Multimodal analysis | Combines available text and URL model scores | Reports unavailable modalities instead of treating them as safe. |
| Image analysis | Tesseract OCR followed by the text classifier | Checks extracted text only; it is not image-manipulation detection. |
| Audio analysis | Local Faster-Whisper transcription plus text/rule screening | Requires a downloaded Whisper `base` model and FFmpeg. |
| Video analysis | Sampled-frame OCR and optional audio transcription | Limited to 100 MB and three minutes; it is not deepfake detection. |
| Behavior analysis | Transparent, caller-supplied risk rules | It is rule-based, not a behavioural ML model. |
| Deepfake image/video | Optional Hugging Face/PyTorch face-image classifier; video samples frames | Experimental screening only. |
| Analysis history | PostgreSQL summary history, with browser-local results retained for the current browser | No raw submitted evidence is persisted. |

## Technologies actually used

- Frontend: React 19, Vite, Lucide
- API layer: Java 21, Spring Boot 4, Spring MVC, Spring Security, Spring Data JPA
- AI engine: Python, FastAPI, scikit-learn, Pillow, pytesseract, faster-whisper, Hugging Face Transformers, PyTorch
- Processing: Tesseract OCR and FFmpeg/FFprobe
- Optional persistence: PostgreSQL
- Deployment: Dockerfiles and Docker Compose

OpenCV is not used in the current implementation; FFmpeg, Pillow, and Tesseract cover the media operations that are implemented. Google SynthID verification is **not** implemented: no supported verification integration or credentials are included in this project.

## API

All public analysis endpoints are served by Spring Boot under `/api` and proxied to FastAPI except the backend health endpoint and optional history endpoint.

See [the API reference](docs/API.md) for the exact request fields, response
fields, media formats, error payloads, and history contract.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Spring Boot health response |
| GET | `/api/health/ai-engine` | FastAPI health through Spring Boot |
| POST | `/api/analyze/text` | JSON `{ "text": "..." }` text screening |
| POST | `/api/analyze/url` | JSON `{ "url": "https://..." }` URL screening |
| POST | `/api/analyze/multimodal` | JSON text, URL, or both for combined screening |
| POST | `/api/analyze/behavior` | JSON behavioural signal fields for rule-based assessment |
| POST | `/api/analyze/image` | Multipart `file` OCR + text screening |
| POST | `/api/analyze/audio` | Multipart `file` transcription + screening |
| POST | `/api/analyze/video` | Multipart `file` visual-text/audio screening |
| POST | `/api/analyze/deepfake/image` | Multipart `file` experimental face-image screening |
| POST | `/api/analyze/deepfake/video` | Multipart `file` experimental sampled-frame screening |
| GET | `/api/history` | Last 100 summary records; available only with the `postgres` profile |

Media types and limits are enforced by both the Java layer and the AI engine: images are limited to 8 MB, audio to 20 MB, and video to 100 MB. Video duration is limited to three minutes after inspection.

## Database design

The default profile is `postgres`, so PostgreSQL backs accounts and persistent result summaries in normal runs. JPA creates or updates the tables on first local run (`DB_DDL_AUTO=update` by default). The `no-database` profile remains available only for an explicit analysis-only run.

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | generated bigint | Record identifier |
| `module` | varchar(80) | Analysis module, for example `TEXT_ANALYSIS` |
| `outcome` | varchar(80) | Classification or assessment |
| `risk_score` | integer, nullable | Bounded display score when supplied by the module |
| `risk_level` | varchar(16), nullable | Risk category |
| `created_at` | timestamp with time zone | Completion time |

Raw evidence is deliberately excluded: the table never stores submitted text, URLs, OCR text, audio transcripts, filenames, uploaded files, passwords, OTPs, or credentials. Set `DB_DDL_AUTO=validate` after the schema has been created in a controlled deployment.

## Run locally

Prerequisites: Java 21, Python 3.11, Node.js 22 or later, PostgreSQL, and for media analysis FFmpeg, FFprobe, and Tesseract.

Start each component in a separate terminal:

```bash
cd ai-engine
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
```

```bash
cd main-backend
./mvnw spring-boot:run
```

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. The default frontend API address is `http://127.0.0.1:8081/api`; override it in `frontend/.env.local` with `VITE_API_BASE_URL` when needed.

### Configure PostgreSQL locally

Create a PostgreSQL database and set credentials outside source control. The backend uses the `postgres` profile by default:

```bash
export DB_URL=jdbc:postgresql://127.0.0.1:5432/sentinelai
export DB_USERNAME=sentinelai
export DB_PASSWORD='choose-a-local-password'
cd main-backend
./mvnw spring-boot:run
```

`DB_PASSWORD` is required for native PostgreSQL runs. Docker Compose supplies it
from `POSTGRES_PASSWORD` in the root `.env` file.

The UI uses `/api/history` for PostgreSQL summary history and also retains browser-local result records.

## Run with Docker Compose

Docker Compose starts PostgreSQL, FastAPI, Spring Boot, and the Nginx-hosted frontend. Copy the template, set a real local password, then build and start:

```bash
cp .env.example .env
# Edit POSTGRES_PASSWORD in .env
docker compose up --build
```

Open `http://localhost:5173`. Spring Boot is also mapped to `http://localhost:8081` for API inspection.

The Compose AI engine intentionally runs Hugging Face in offline mode so requests never trigger an unexpected model download. Before using deepfake screening, preload the model into the named cache while explicitly allowing a one-time download:

```bash
docker compose run --rm -e HF_HUB_OFFLINE=0 -e TRANSFORMERS_OFFLINE=0 ai-engine \
  python -c "from transformers import pipeline; pipeline('image-classification', model='desireemcv/vit-face-real-vs-fake')"
```

Audio screening similarly needs the Whisper `base` weights in the same cache:

```bash
docker compose run --rm -e HF_HUB_OFFLINE=0 ai-engine \
  python -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu', compute_type='int8')"
```

Model download requires network access and enough disk space. If a required local model is absent, the affected endpoint returns `503` rather than inventing a result.

## Security and reliability

- Spring Security uses a stateless configuration; only `/api/**` is exposed and all other paths are denied.
- CORS is limited to `CORS_ALLOWED_ORIGINS` (local Vite origins by default), not a wildcard.
- Spring Boot and FastAPI validate requests, upload limits, extensions/MIME types, and return user-safe errors without stack traces.
- FastAPI reads uploads with route-specific limits and removes temporary audio/video workspaces in `finally` blocks.
- Spring Boot applies connection/read timeouts to FastAPI calls and returns a clear unavailable response.
- Database credentials and service addresses come from environment variables. No passwords are logged.

Registration and login are available only with the PostgreSQL profile. Login verifies BCrypt-hashed credentials and returns a safe account profile, but it deliberately does not issue a session or token; the workspace is still a local academic demonstration, not protected multi-user access. Public deployment would need persistent authentication, authorization, rate limiting, HTTPS termination, audit controls, and a privacy review.

## Testing

```bash
cd ai-engine && ./venv/bin/python -m unittest discover -s tests -v
cd ../main-backend && ./mvnw test
cd ../frontend && npm run lint && npm run build
```

The AI tests cover model health, text/URL/multimodal/behaviour contracts, media validation, upload bounds, OCR/video paths when system tools are present, and temporary-file cleanup. Java tests cover proxy request/response behaviour, file validation, and summary-history mapping. The frontend has lint and production-build validation; it does not yet have a browser automation test suite.

## Limitations and future scope

- The text model uses SMS spam data and should not be presented as a calibrated real-world fraud probability.
- URL scoring uses lexical features only and never fetches the destination.
- Whisper and deepfake weights are optional local resources and are not committed to this repository.
- Deepfake screening is a third-party experimental face-image classifier evaluated on individual images/sampled frames; it does not cover all face swaps, voice clones, lip-sync edits, or non-face manipulation.
- Media formats are validated by extension/MIME and decoded downstream; no uploaded binary should be trusted solely because it has an allowed filename.
- Persistent history has no accounts or ownership model. It is a shared local demonstration log, not multi-user case management.
- Future work could add authentication, role-based access, migrations, rate limiting, reviewed behavioural data/model, browser integration tests, and a properly evaluated deepfake model.
