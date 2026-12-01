# SentinelAI 🛡️

**An AI-powered security platform for analyzing phishing URLs, suspicious text messages, manipulated media, and potentially anomalous video content.**

SentinelAI is a full-stack application combining a React frontend, Java Spring Boot backend, and Python FastAPI AI engine to provide security analysis through multiple detection pipelines.

## 🚀 Features

- **URL & Phishing Detection** — Analyze URLs and suspicious link patterns to identify potentially malicious or phishing websites.
- **Text & SMS Analysis** — Classify suspicious messages and identify potential spam, scams, or social-engineering content.
- **Deepfake Detection** — Analyze uploaded images for signs of manipulated or synthetic media.
- **Video Analysis** — Process video content through detection pipelines to identify suspicious media characteristics.
- **Analysis History** — Backend support for storing and retrieving analysis records.
- **Authentication** — User registration and login functionality.
- **Model Evaluation** — Evaluation reports, metrics, comparison results, and testing artifacts are included.
- **Containerized Architecture** — Docker and Docker Compose configurations for running services.

## 🏗️ Architecture

```text
┌────────────────────────────┐
│     React + Vite UI       │
│         Frontend          │
└─────────────┬──────────────┘
              │
              ▼
┌────────────────────────────┐
│    Java Spring Boot       │
│       Main Backend        │
│                           │
│ Authentication            │
│ API Validation            │
│ Request Routing            │
│ Analysis History           │
└─────────────┬──────────────┘
              │
              ▼
┌────────────────────────────┐
│       FastAPI AI Engine    │
│                            │
│ URL / Phishing Detection   │
│ Text / SMS Classification  │
│ Image Analysis             │
│ Deepfake Detection         │
│ Video Analysis             │
└────────────────────────────┘
```

### Service Responsibilities

| Service | Technology | Responsibility |
|---|---|---|
| Frontend | React, Vite, JavaScript | User interface and scan result presentation |
| Main Backend | Java, Spring Boot, Maven | Authentication, API handling, validation, orchestration, and history |
| AI Engine | Python, FastAPI | AI/ML inference and detection pipelines |
| Infrastructure | Docker, Docker Compose | Containerized service setup |

## 🧰 Tech Stack

### Frontend
- React
- Vite
- JavaScript
- CSS

### Backend
- Java
- Spring Boot
- Spring Security
- Maven
- REST APIs

### AI / Machine Learning
- Python
- FastAPI
- scikit-learn
- Machine Learning classification models
- Model evaluation and testing pipelines

### DevOps & Testing
- Docker
- Docker Compose
- Git & GitHub
- JUnit
- pytest

## 📂 Project Structure

```text
SentinelAI/
├── frontend/                    # React + Vite frontend
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── Dockerfile
│
├── main-backend/                 # Java Spring Boot backend
│   ├── src/
│   ├── pom.xml
│   ├── mvnw
│   └── Dockerfile
│
├── ai-engine/                    # FastAPI AI inference service
│   ├── models/
│   ├── deepfake/
│   ├── tests/
│   ├── main.py
│   ├── requirements.txt
│   └── Dockerfile
│
├── SentinelAI_Model_Evaluation/   # Model reports and evaluation results
│   ├── graphs/
│   ├── individual_models/
│   ├── testing/
│   └── scripts/
│
├── docs/
│   └── API.md
│
├── docker-compose.yml
├── .env.example
└── README.md
```

## ⚙️ Running Locally

### Prerequisites

- Git
- Docker and Docker Compose *(for containerized execution)*
- Python
- Java
- Node.js and npm *(for manual frontend execution)*

### Option 1: Docker Compose

Clone the repository:

```bash
git clone https://github.com/sivadev022/SentinelAI.git
cd SentinelAI
```

Configure environment variables using the provided example:

```bash
cp .env.example .env
```

Edit `.env` and configure values for your local environment.

Build and start the services:

```bash
docker compose up --build
```

To stop the services:

```bash
docker compose down
```

### Option 2: Run Services Individually

#### 1️⃣ AI Engine — FastAPI

```bash
cd ai-engine

python -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the AI engine:

```bash
uvicorn main:app --reload --port 8000
```

#### 2️⃣ Main Backend — Spring Boot

Open another terminal:

```bash
cd main-backend
```

Run the backend using Maven Wrapper:

```bash
./mvnw spring-boot:run
```

#### 3️⃣ Frontend — React + Vite

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

## 🧪 Testing

### AI Engine

From the `ai-engine/` directory:

```bash
pytest
```

### Spring Boot Backend

From the `main-backend/` directory:

```bash
./mvnw test
```

## 📊 Model Evaluation

SentinelAI includes model evaluation and testing artifacts in:

```text
SentinelAI_Model_Evaluation/
```

This directory contains:

- Model comparison reports
- Classification metrics
- Accuracy, precision, recall, and F1-score comparisons
- Confusion matrices
- Inference-time comparisons
- Functional testing results
- Individual model evaluation reports

Explore the evaluation reports to understand the performance and limitations of the implemented models.

## 📖 API Documentation

API documentation is available in:

```text
docs/API.md
```

## 🔒 Security & Limitations

SentinelAI is an AI-assisted security analysis platform.

Detection results are predictions and may contain false positives or false negatives. A flagged URL, message, image, or video should not automatically be considered definitive proof of malicious activity or manipulation.

Do not upload sensitive, confidential, or personally identifiable media unless you understand how it is processed and stored.

## 🗺️ Future Improvements

- Cloud deployment
- Improved detection models
- Expanded real-world evaluation datasets
- Additional end-to-end integration testing
- Enhanced security monitoring
- Improved user experience and reporting

## 👨‍💻 Author

**Siva Rama Krishna Medekunda**

GitHub: [@sivadev022](https://github.com/sivadev022)

## ⭐ Support

If you find SentinelAI interesting, consider starring the repository!

[**View SentinelAI on GitHub →**](https://github.com/sivadev022/SentinelAI)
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
