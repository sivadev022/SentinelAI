# SentinelAI model evaluation

This folder contains the reproducible evaluation evidence for SentinelAI. The evaluation script is deliberately separate from the application source and never retrains or overwrites an application model artifact.

## Exact reproduction command

Run this from the SentinelAI repository root:

```bash
./ai-engine/venv/bin/python SentinelAI_Model_Evaluation/scripts/evaluate_all_models.py
```

The command reconstructs the saved held-out splits, loads the existing model artifacts, reruns local functional route checks, and regenerates the contents of this folder. It does **not** call a training function.

## Required local inputs

- `ai-engine/models/text_model.joblib`
- `ai-engine/models/url_model.joblib`
- `ai-engine/datasets/SMSSpamCollection`
- `ai-engine/datasets/phishing_urls.csv`
- `ai-engine/datasets/legitimate_urls.csv`
- The existing `ai-engine/venv` environment, including FastAPI, scikit-learn, Pillow, and the application dependencies.

Tesseract enables the image and video OCR checks. FFmpeg and FFprobe enable the generated video fixture check. Faster-Whisper is exercised with a silent WAV; if it is unavailable the result is recorded as `DEPENDENCY_UNAVAILABLE`, not as a classifier score. Deepfake routes run with `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`; no model is downloaded. They return a functional result only when the third-party weights are already cached locally.

## What is measured

Only the two locally trained classifiers receive quantitative metrics:

- Text/SMS: a deterministic stratified 80/20 held-out split (`random_state=42`).
- URL phishing: a deterministic hostname-disjoint `StratifiedGroupKFold` held-out fold (`random_state=42`).

Their artifacts, thresholds, confusion matrices, class reports, ROC-AUC, PR-AUC, and estimator-only inference timings are recorded under `individual_models/`.

## What is only functionally checked

The image, audio, video, deepfake, account-behaviour, and multimodal routes are tested through their public FastAPI interfaces. These checks validate expected response contracts and explicit dependency-unavailable paths, but do not provide accuracy, AUC, F1, or confusion matrices. The audio fixture deliberately verifies the expected rejection of a decoded silent recording; it is not a labelled audio-scam evaluation.

## Outputs

- `FINAL_MODEL_EVALUATION_REPORT.md` — scope, method, results, limits, and conclusions.
- `MODEL_COMPARISON.csv` and `MODEL_COMPARISON.json` — quantitative metrics alongside explicitly marked functional-only modules.
- `individual_models/text_sms/` and `individual_models/url_phishing/` — metric JSON, reports, CSV/PNG confusion matrices, and evaluation details.
- `testing/functional_test_results.csv` and `.json` — expected and observed route outcomes.
- `graphs/` — comparison charts for the two quantitatively evaluated classifiers only.

Generated timing values can vary slightly between runs. Dataset metrics and route contracts should reproduce as long as the supplied artifacts, local data, and dependency state are unchanged.
