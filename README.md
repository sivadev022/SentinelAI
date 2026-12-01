```markdown
# SentinelAI

SentinelAI is a full-stack AI security platform built to detect phishing links, malicious SMS/text messages, and manipulated media (deepfakes and video anomalies). It pairs a React + Vite interface with a Java Spring Boot backend and a FastAPI inference service.

## What It Detects

* **URL & Phishing Detection:** Analyzes links and domain/content signals to flag suspicious or phishing URLs.
* **Text & SMS Classification:** Classifies incoming messages or text snippets for spam, scams, and social engineering.
* **Deepfake & Video Analysis:** Runs media checks on uploaded images and video frames to spot synthetic manipulation or tampering.
* **Evaluation & Metrics:** Includes scripts and reports tracking model accuracy, precision/recall, and validation results.

## Architecture

```text
[React + Vite Frontend]
          │
          ▼
[Java Spring Boot Backend] ───► Auth, request routing, history/persistence, validation
          │
          ▼
  [FastAPI AI Engine]      ───► Phishing, text/SMS, deepfake & video inference pipelines

```

* **Frontend (`frontend/`):** React + Vite single-page app for submitting URLs, text, or media and viewing scan results.
* **Core Backend (`backend/`):** Spring Boot service handling API orchestration, business logic, and client requests.
* **AI Engine (`ai-engine/`):** FastAPI service serving the detection models and returning structured scores and classifications.

## Tech Stack

* **Frontend:** React, Vite, JavaScript/TypeScript, CSS
* **Backend:** Java, Spring Boot, Maven/Gradle
* **AI & Data:** Python, FastAPI, PyTorch, scikit-learn
* **DevOps & Tooling:** Docker, Docker Compose, Git, JUnit, pytest

## Screenshots & Demo

* **Dashboard / Scan View:** `docs/screenshots/dashboard.png`
* **Phishing & Text Analysis Result:** `docs/screenshots/text-url-scan.png`
* **Deepfake / Video Check:** `docs/screenshots/video-analysis.png`

## Project Structure

```text
SentinelAI/
├── frontend/          # React + Vite web client
├── backend/           # Spring Boot REST API
├── ai-engine/         # FastAPI inference service & model modules
├── docker-compose.yml # Multi-service local setup
└── README.md

```

## Running Locally

### Option 1: Docker Compose

Make sure Docker and Docker Compose are installed, then run:

```bash
git clone [https://github.com/](https://github.com/)<your-username>/SentinelAI.git
cd SentinelAI
docker compose up --build

```

### Option 2: Run Services Individually

**1. AI Engine (FastAPI)**

```bash
cd ai-engine
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

```

**2. Main Backend (Spring Boot)**

```bash
cd backend
./mvnw spring-boot:run

```

**3. Frontend (React + Vite)**

```bash
cd frontend
npm install
npm run dev

```

## Environment Variables

Configure environment variables before running in production or custom ports:

* **Frontend:** API base URL pointing to the Spring Boot backend (`VITE_API_BASE_URL`)
* **Backend:** AI Engine service URL, database/security settings in `application.properties` or `application.yml`
* **AI Engine:** Model paths, upload limits, and CORS origins

## Testing & Model Evaluation

* **Backend & API Tests:** Run `./mvnw test` inside `backend/` and `pytest` inside `ai-engine/`.
* **Model Metrics:** Evaluation scripts and reports are included in the repository to inspect classification performance and trade-offs across test splits.

## Current Status & Next Steps

* Core multi-service structure, detection modules, Docker setup, and initial tests are in place (`v1.0.0`).
* Next up: cloud deployment, tighter end-to-end integration tests, and expanding model benchmarks on harder real-world edge cases.

```

```
