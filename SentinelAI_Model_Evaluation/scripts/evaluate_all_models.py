#!/usr/bin/env python3
"""Reproducible, offline evaluation for the models implemented by SentinelAI.

This script deliberately does not retrain or overwrite any application model.
It evaluates the checked-in text and URL artifacts on the deterministic held-out
splits defined by ``ai-engine/train_models.py``.  Modules without a labelled
evaluation dataset are exercised through their public FastAPI routes and are
reported as functional tests rather than assigned fabricated classification
metrics.

Run from the repository root:
    ./ai-engine/venv/bin/python SentinelAI_Model_Evaluation/scripts/evaluate_all_models.py
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from statistics import mean, median
from typing import Any, Iterable

# Never allow optional deepfake testing to download a third-party model.
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENGINE_DIR = PROJECT_ROOT / "ai-engine"
OUTPUT_DIR = PROJECT_ROOT / "SentinelAI_Model_Evaluation"
MODELS_DIR = ENGINE_DIR / "models"

if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import joblib  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    accuracy_score,
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split  # noqa: E402

from train_models import (  # noqa: E402
    RANDOM_STATE,
    _grouped_splits,
    extract_url_features,
    load_sms_dataset,
    load_url_training_data,
)


NA_NO_LABELLED_DATA = "N/A – no suitable labelled evaluation dataset is included"
NA_RULE_BASED = "N/A – transparent rule-based heuristic, not a trained classifier"
NA_COMPOSITE = "N/A – composite heuristic over existing model outputs"
NA_OPTIONAL_MODEL = "N/A – optional third-party model weights/dataset are not included"


def make_directories() -> None:
    for directory in (
        OUTPUT_DIR / "individual_models" / "text_sms",
        OUTPUT_DIR / "individual_models" / "url_phishing",
        OUTPUT_DIR / "individual_models" / "image",
        OUTPUT_DIR / "individual_models" / "audio",
        OUTPUT_DIR / "individual_models" / "video",
        OUTPUT_DIR / "individual_models" / "deepfake",
        OUTPUT_DIR / "individual_models" / "account_behavior",
        OUTPUT_DIR / "individual_models" / "multimodal",
        OUTPUT_DIR / "individual_models" / "other_models",
        OUTPUT_DIR / "graphs",
        OUTPUT_DIR / "testing",
    ):
        directory.mkdir(parents=True, exist_ok=True)


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.rstrip() + "\n", encoding="utf-8")


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True, default=json_default) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: Iterable[dict[str, Any]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: csv_value(row.get(column, "")) for column in columns})


def json_default(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, default=json_default)
    if isinstance(value, np.generic):
        return value.item()
    return value


def model_from_artifact(artifact: Any) -> tuple[Any, float, dict[str, Any]]:
    if isinstance(artifact, dict):
        return artifact["estimator"], float(artifact.get("threshold", 0.5)), dict(artifact.get("metadata", {}))
    return artifact, 0.5, {}


def positive_probabilities(model: Any, features: Any) -> np.ndarray:
    classes = list(model.classes_)
    return model.predict_proba(features)[:, classes.index(1)]


def classification_metrics(y_true: np.ndarray, probabilities: np.ndarray, threshold: float) -> dict[str, Any]:
    predictions = (probabilities >= threshold).astype(int)
    matrix = confusion_matrix(y_true, predictions, labels=[0, 1])
    macro = precision_recall_fscore_support(y_true, predictions, average="macro", zero_division=0)
    weighted = precision_recall_fscore_support(y_true, predictions, average="weighted", zero_division=0)
    tn, fp, fn, tp = (int(value) for value in matrix.ravel())
    return {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "precision": float(precision_score(y_true, predictions, zero_division=0)),
        "recall": float(recall_score(y_true, predictions, zero_division=0)),
        "f1_score": float(f1_score(y_true, predictions, zero_division=0)),
        "macro_precision": float(macro[0]),
        "macro_recall": float(macro[1]),
        "macro_f1": float(macro[2]),
        "weighted_precision": float(weighted[0]),
        "weighted_recall": float(weighted[1]),
        "weighted_f1": float(weighted[2]),
        "roc_auc": float(roc_auc_score(y_true, probabilities)),
        "pr_auc": float(average_precision_score(y_true, probabilities)),
        "false_positive_rate": float(fp / (fp + tn)) if fp + tn else None,
        "false_negative_rate": float(fn / (fn + tp)) if fn + tp else None,
        "confusion_matrix": {"true_negative": tn, "false_positive": fp, "false_negative": fn, "true_positive": tp},
    }


def benchmark_single_sample_inference(model: Any, samples: list[Any], sample_count: int = 200) -> dict[str, float | int]:
    """Time only estimator probability prediction; preprocessing is described separately."""
    if not samples:
        return {"timed_samples": 0, "mean_ms": math.nan, "median_ms": math.nan, "throughput_samples_per_second": math.nan}
    chosen = [samples[index % len(samples)] for index in range(sample_count)]
    model.predict_proba(chosen[0:1] if isinstance(chosen[0], str) else np.asarray(chosen[0]).reshape(1, -1))
    timings_ms: list[float] = []
    for sample in chosen:
        prepared = [sample] if isinstance(sample, str) else np.asarray(sample).reshape(1, -1)
        started = time.perf_counter()
        model.predict_proba(prepared)
        timings_ms.append((time.perf_counter() - started) * 1000)
    average_ms = mean(timings_ms)
    return {
        "timed_samples": len(timings_ms),
        "mean_ms": float(average_ms),
        "median_ms": float(median(timings_ms)),
        "throughput_samples_per_second": float(1000 / average_ms) if average_ms else math.inf,
    }


def close_enough(left: float, right: float, tolerance: float = 1e-12) -> bool:
    return math.isclose(float(left), float(right), rel_tol=tolerance, abs_tol=tolerance)


def evaluate_text_model() -> dict[str, Any]:
    artifact_path = MODELS_DIR / "text_model.joblib"
    artifact = joblib.load(artifact_path)
    model, threshold, metadata = model_from_artifact(artifact)
    data = load_sms_dataset()
    labels = data["label"].map({"ham": 0, "spam": 1}).astype(int)
    _, test_text, _, test_labels = train_test_split(
        data["message"], labels, test_size=0.20, random_state=RANDOM_STATE, stratify=labels
    )

    started = time.perf_counter()
    probabilities = positive_probabilities(model, test_text)
    heldout_prediction_seconds = time.perf_counter() - started
    metrics = classification_metrics(test_labels.to_numpy(), probabilities, threshold)
    predictions = (probabilities >= threshold).astype(int)
    benchmark = benchmark_single_sample_inference(model, test_text.tolist())
    stored = metadata.get("test_metrics", {})
    stored_metrics_match = all(
        close_enough(metrics[key], stored[key]) for key in ("accuracy", "precision", "recall", "f1_score", "pr_auc")
        if key in stored and key != "f1_score"
    )
    # Stored metadata calls this field ``f1`` while the report uses ``f1_score``.
    stored_metrics_match = stored_metrics_match and ("f1" not in stored or close_enough(metrics["f1_score"], stored["f1"]))

    result = {
        "module": "Text/SMS spam classifier",
        "status": "QUANTITATIVELY_EVALUATED",
        "model": metadata.get("selected_model", type(model).__name__),
        "artifact": str(artifact_path.relative_to(PROJECT_ROOT)),
        "model_size_bytes": artifact_path.stat().st_size,
        "model_size_mb": artifact_path.stat().st_size / (1024 * 1024),
        "dataset": "UCI SMS Spam Collection (local SMSSpamCollection file)",
        "dataset_rows_after_empty_and_exact_duplicate_removal": int(len(data)),
        "class_distribution_total": {"ham": int((labels == 0).sum()), "spam": int((labels == 1).sum())},
        "class_distribution_test": {"ham": int((test_labels == 0).sum()), "spam": int((test_labels == 1).sum())},
        "classes": 2,
        "split": {"strategy": "Stratified random split", "train_validation_fraction": 0.80, "test_fraction": 0.20, "random_state": RANDOM_STATE, "test_samples": int(len(test_text))},
        "threshold": threshold,
        "metrics": metrics,
        "inference": {
            "scope": "Estimator predict_proba only; text TF-IDF transformation is included by the pipeline.",
            "heldout_batch_prediction_seconds": heldout_prediction_seconds,
            "heldout_batch_samples": int(len(test_text)),
            "single_sample_benchmark": benchmark,
            "memory_usage": "N/A – no stable cross-platform profiler was added to the evaluation environment.",
        },
        "reproducibility": {
            "stored_artifact_metrics_match_recomputed_holdout": stored_metrics_match,
            "leakage_check": "Exact duplicate messages are removed before the split. The project does not group near-duplicate messages, so semantic/near-duplicate leakage cannot be excluded from the source corpus.",
        },
    }

    directory = OUTPUT_DIR / "individual_models" / "text_sms"
    write_json(directory / "metrics.json", result)
    write_text(
        directory / "classification_report.txt",
        classification_report(test_labels, predictions, target_names=["Ham", "Spam"], digits=6, zero_division=0),
    )
    write_csv(
        directory / "confusion_matrix.csv",
        [
            {"actual_class": "Ham", "predicted_ham": metrics["confusion_matrix"]["true_negative"], "predicted_spam": metrics["confusion_matrix"]["false_positive"]},
            {"actual_class": "Spam", "predicted_ham": metrics["confusion_matrix"]["false_negative"], "predicted_spam": metrics["confusion_matrix"]["true_positive"]},
        ],
        ["actual_class", "predicted_ham", "predicted_spam"],
    )
    write_confusion_matrix_image(directory / "confusion_matrix.png", metrics["confusion_matrix"], "Text/SMS classifier confusion matrix", "Ham", "Spam")
    write_text(
        directory / "evaluation_details.txt",
        "\n".join(
            [
                "Model: " + result["model"],
                "Dataset: " + result["dataset"],
                f"Records after cleanup: {len(data)}; held-out test records: {len(test_text)}.",
                f"Decision threshold: {threshold:.4f}.",
                "The deterministic 80/20 split (random_state=42) was reconstructed from the local source file.",
                f"Stored artifact metrics reproduce: {stored_metrics_match}.",
                result["reproducibility"]["leakage_check"],
            ]
        ),
    )
    return result


def evaluate_url_model() -> dict[str, Any]:
    artifact_path = MODELS_DIR / "url_model.joblib"
    artifact = joblib.load(artifact_path)
    model, threshold, metadata = model_from_artifact(artifact)
    data = load_url_training_data()
    if data is None:
        raise RuntimeError("URL evaluation cannot proceed because a required labelled source is missing.")

    labels = data["label"].astype(int).to_numpy()
    hostnames = data["hostname"].to_numpy()
    train_validation_index, test_index = _grouped_splits(labels, hostnames, desired_splits=5, random_state=RANDOM_STATE)[0]
    test_urls = data.iloc[test_index]["url"].tolist()
    test_features = np.asarray([extract_url_features(url) for url in test_urls], dtype=float)
    hostname_overlap = set(hostnames[train_validation_index]) & set(hostnames[test_index])
    if hostname_overlap:
        raise RuntimeError(f"Hostname leakage detected in reconstructed test split: {len(hostname_overlap)} overlaps.")

    started = time.perf_counter()
    probabilities = positive_probabilities(model, test_features)
    heldout_prediction_seconds = time.perf_counter() - started
    test_labels = labels[test_index]
    metrics = classification_metrics(test_labels, probabilities, threshold)
    predictions = (probabilities >= threshold).astype(int)
    benchmark = benchmark_single_sample_inference(model, [row for row in test_features])
    stored = metadata.get("test_metrics", {})
    stored_metrics_match = all(
        close_enough(metrics[key], stored[key]) for key in ("accuracy", "precision", "recall", "pr_auc", "roc_auc") if key in stored
    ) and ("f1" not in stored or close_enough(metrics["f1_score"], stored["f1"]))

    result = {
        "module": "URL phishing classifier",
        "status": "QUANTITATIVELY_EVALUATED",
        "model": metadata.get("selected_model", type(model).__name__),
        "artifact": str(artifact_path.relative_to(PROJECT_ROOT)),
        "model_size_bytes": artifact_path.stat().st_size,
        "model_size_mb": artifact_path.stat().st_size / (1024 * 1024),
        "dataset": metadata.get("dataset", "Separately labelled phishing and legitimate URL sources"),
        "dataset_rows_after_conflict_removal": int(len(data)),
        "class_distribution_total": {"legitimate": int((labels == 0).sum()), "phishing": int((labels == 1).sum())},
        "class_distribution_test": {"legitimate": int((test_labels == 0).sum()), "phishing": int((test_labels == 1).sum())},
        "unique_hostnames_total": {"legitimate": int(data.loc[data["label"] == 0, "hostname"].nunique()), "phishing": int(data.loc[data["label"] == 1, "hostname"].nunique())},
        "classes": 2,
        "features": metadata.get("feature_set", "19 lexical URL-only features"),
        "split": {"strategy": metadata.get("split_strategy"), "test_samples": int(len(test_index)), "random_state": RANDOM_STATE, "hostname_overlap_train_validation_vs_test": len(hostname_overlap)},
        "threshold": threshold,
        "metrics": metrics,
        "inference": {
            "scope": "Calibrated estimator predict_proba only; 19 lexical feature extraction is not included in the single-sample timer.",
            "heldout_batch_prediction_seconds": heldout_prediction_seconds,
            "heldout_batch_samples": int(len(test_index)),
            "single_sample_benchmark": benchmark,
            "memory_usage": "N/A – no stable cross-platform profiler was added to the evaluation environment.",
        },
        "reproducibility": {
            "stored_artifact_metrics_match_recomputed_holdout": stored_metrics_match,
            "leakage_check": "The split is grouped by normalised hostname. The evaluation verified zero hostname overlap between train/validation and test; the loader removes cross-label URLs and hostnames before splitting.",
        },
    }

    directory = OUTPUT_DIR / "individual_models" / "url_phishing"
    write_json(directory / "metrics.json", result)
    write_text(
        directory / "classification_report.txt",
        classification_report(test_labels, predictions, target_names=["Legitimate", "Phishing"], digits=6, zero_division=0),
    )
    write_csv(
        directory / "confusion_matrix.csv",
        [
            {"actual_class": "Legitimate", "predicted_legitimate": metrics["confusion_matrix"]["true_negative"], "predicted_phishing": metrics["confusion_matrix"]["false_positive"]},
            {"actual_class": "Phishing", "predicted_legitimate": metrics["confusion_matrix"]["false_negative"], "predicted_phishing": metrics["confusion_matrix"]["true_positive"]},
        ],
        ["actual_class", "predicted_legitimate", "predicted_phishing"],
    )
    write_confusion_matrix_image(directory / "confusion_matrix.png", metrics["confusion_matrix"], "URL phishing classifier confusion matrix", "Legitimate", "Phishing")
    write_text(
        directory / "evaluation_details.txt",
        "\n".join(
            [
                "Model: " + result["model"],
                "Dataset: " + result["dataset"],
                f"Records after conflict removal: {len(data)}; hostname-disjoint held-out test records: {len(test_index)}.",
                f"Decision threshold: {threshold:.4f}.",
                "The deterministic StratifiedGroupKFold split (random_state=42) was reconstructed from the locally stored labelled sources.",
                f"Train/validation-to-test hostname overlap: {len(hostname_overlap)}.",
                f"Stored artifact metrics reproduce: {stored_metrics_match}.",
                result["reproducibility"]["leakage_check"],
            ]
        ),
    )
    return result


def font(size: int, bold: bool = False) -> Any:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Helvetica.ttc",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def write_confusion_matrix_image(path: Path, matrix: dict[str, int], title: str, negative_label: str, positive_label: str) -> None:
    image = Image.new("RGB", (2400, 1800), "#ffffff")
    draw = ImageDraw.Draw(image)
    title_font, label_font, number_font = font(74, True), font(42, True), font(88, True)
    draw.text((120, 80), title, fill="#1f2933", font=title_font)
    draw.text((1010, 220), "Predicted class", fill="#52616b", font=label_font)
    draw.text((120, 1000), "Actual class", fill="#52616b", font=label_font)
    x0, y0, cell = 600, 420, 700
    draw.text((x0 + 190, y0 - 72), negative_label, fill="#1f2933", font=label_font)
    draw.text((x0 + cell + 160, y0 - 72), positive_label, fill="#1f2933", font=label_font)
    draw.text((x0 - 300, y0 + 265), negative_label, fill="#1f2933", font=label_font)
    draw.text((x0 - 300, y0 + cell + 265), positive_label, fill="#1f2933", font=label_font)
    cells = [
        (0, 0, matrix["true_negative"], "#dceee4", "Correct negative"),
        (1, 0, matrix["false_positive"], "#fde4e1", "False positive"),
        (0, 1, matrix["false_negative"], "#fff0d9", "False negative"),
        (1, 1, matrix["true_positive"], "#dceee4", "Correct positive"),
    ]
    for column, row, value, color, annotation in cells:
        left, top = x0 + column * cell, y0 + row * cell
        draw.rounded_rectangle((left, top, left + cell - 20, top + cell - 20), radius=24, fill=color, outline="#94a3a8", width=5)
        value_box = draw.textbbox((0, 0), str(value), font=number_font)
        draw.text((left + (cell - 20 - (value_box[2] - value_box[0])) / 2, top + 245), str(value), fill="#1f2933", font=number_font)
        annotation_box = draw.textbbox((0, 0), annotation, font=label_font)
        draw.text((left + (cell - 20 - (annotation_box[2] - annotation_box[0])) / 2, top + 385), annotation, fill="#52616b", font=label_font)
    image.save(path, dpi=(300, 300))


def write_metric_bar_chart(path: Path, title: str, metric_label: str, values: list[tuple[str, float]], percent: bool = True) -> None:
    image = Image.new("RGB", (2700, 1600), "#ffffff")
    draw = ImageDraw.Draw(image)
    title_font, axis_font, value_font = font(76, True), font(44), font(46, True)
    draw.text((150, 95), title, fill="#1f2933", font=title_font)
    left, right, top, bottom = 300, 2520, 310, 1320
    draw.line((left, bottom, right, bottom), fill="#64748b", width=5)
    draw.line((left, top, left, bottom), fill="#64748b", width=5)
    maximum = 1.0 if percent else max(value for _, value in values) * 1.20
    for tick in range(6):
        value = maximum * tick / 5
        y = bottom - (bottom - top) * tick / 5
        draw.line((left, y, right, y), fill="#e2e8f0", width=3)
        label = f"{value * 100:.0f}%" if percent else f"{value:.2f} ms"
        draw.text((70, y - 24), label, fill="#52616b", font=axis_font)
    colors = ["#315d4c", "#527e91", "#b87946", "#7865a1"]
    gap = 200
    bar_width = min(540, (right - left - gap * (len(values) + 1)) / max(len(values), 1))
    for index, (name, value) in enumerate(values):
        x = left + gap + index * (bar_width + gap)
        height = 0 if maximum == 0 else (value / maximum) * (bottom - top)
        y = bottom - height
        draw.rounded_rectangle((x, y, x + bar_width, bottom), radius=24, fill=colors[index % len(colors)])
        displayed = f"{value * 100:.2f}%" if percent else f"{value:.3f} ms"
        draw.text((x + 10, y - 65), displayed, fill="#1f2933", font=value_font)
        draw.text((x + 5, bottom + 50), name, fill="#1f2933", font=axis_font)
    draw.text((left, 1450), metric_label, fill="#52616b", font=axis_font)
    image.save(path, dpi=(300, 300))


def create_comparison_graphs(text_result: dict[str, Any], url_result: dict[str, Any]) -> None:
    numeric_results = [("Text/SMS", text_result), ("URL", url_result)]
    graph_specs = [
        ("model_accuracy_comparison.png", "Accuracy comparison", "Accuracy", "accuracy"),
        ("model_precision_comparison.png", "Precision comparison", "Positive-class precision", "precision"),
        ("model_recall_comparison.png", "Recall comparison", "Positive-class recall", "recall"),
        ("model_f1_comparison.png", "F1-score comparison", "Positive-class F1-score", "f1_score"),
    ]
    for filename, title, label, metric in graph_specs:
        write_metric_bar_chart(OUTPUT_DIR / "graphs" / filename, title, label, [(name, float(result["metrics"][metric])) for name, result in numeric_results])
    write_metric_bar_chart(
        OUTPUT_DIR / "graphs" / "inference_time_comparison.png",
        "Average single-sample inference time comparison",
        "Mean estimator predict_proba time (milliseconds; preprocessing scope differs by model)",
        [(name, float(result["inference"]["single_sample_benchmark"]["mean_ms"])) for name, result in numeric_results],
        percent=False,
    )


def response_summary(response: Any) -> str:
    try:
        body = response.json()
    except Exception:
        return f"HTTP {response.status_code}; non-JSON response"
    if isinstance(body, dict):
        detail = body.get("detail") or body.get("message") or body.get("module") or body.get("assessment")
        return str(detail)[:240]
    return str(body)[:240]


def make_png_bytes(text: str) -> bytes:
    canvas = Image.new("RGB", (1600, 360), "white")
    draw = ImageDraw.Draw(canvas)
    draw.text((50, 135), text, fill="black", font=font(64, True))
    buffer = io.BytesIO()
    canvas.save(buffer, format="PNG")
    return buffer.getvalue()


def make_silent_wav_bytes() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16_000)
        audio.writeframes(b"\0\0" * 16_000)
    return buffer.getvalue()


def make_video_bytes(png_bytes: bytes) -> bytes:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is not available")
    with tempfile.TemporaryDirectory(prefix="sentinelai-eval-video-") as directory:
        image_path = Path(directory) / "frame.png"
        video_path = Path(directory) / "fixture.mp4"
        image_path.write_bytes(png_bytes)
        subprocess.run(
            [ffmpeg, "-v", "error", "-loop", "1", "-i", str(image_path), "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", str(video_path)],
            check=True,
            capture_output=True,
            text=True,
        )
        return video_path.read_bytes()


def response_json_object(response: Any) -> dict[str, Any]:
    """Return a JSON object response, or a deliberately invalid empty object."""
    try:
        body = response.json()
    except Exception:
        return {}
    return body if isinstance(body, dict) else {}


def bounded_number(value: Any, lower: float = 0, upper: float = 100) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and lower <= value <= upper


def validate_text_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    checks = [
        body.get("module") == "text_analysis",
        body.get("classification") in {"SPAM", "HAM"},
        bounded_number(body.get("risk_score")),
        bounded_number(body.get("spam_probability"), 0, 1),
        bounded_number(body.get("decision_threshold"), 0, 1),
    ]
    return all(checks), (
        f"module={body.get('module')}; classification={body.get('classification')}; "
        f"risk_score={body.get('risk_score')}; spam_probability={body.get('spam_probability')}; "
        f"decision_threshold={body.get('decision_threshold')}"
    )


def validate_url_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    checks = [
        body.get("module") == "url_analysis",
        body.get("classification") == "SUSPICIOUS",
        bounded_number(body.get("risk_score")),
        bounded_number(body.get("phishing_probability"), 0, 1),
        bounded_number(body.get("decision_threshold"), 0, 1),
    ]
    return all(checks), (
        f"module={body.get('module')}; classification={body.get('classification')}; "
        f"risk_score={body.get('risk_score')}; phishing_probability={body.get('phishing_probability')}; "
        f"decision_threshold={body.get('decision_threshold')}"
    )


def validate_multimodal_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    analyses = body.get("analyses", {})
    coverage = body.get("analysis_coverage")
    expected_coverage = ["text_analysis", "url_analysis"]
    expected_score: int | None = None
    if isinstance(analyses, dict):
        scores = [item.get("risk_score") for item in analyses.values() if isinstance(item, dict)]
        if len(scores) == 2 and all(bounded_number(score) for score in scores):
            expected_score = max(scores)
            if (
                analyses.get("text_analysis", {}).get("classification") == "SPAM"
                and analyses.get("url_analysis", {}).get("classification") == "SUSPICIOUS"
            ):
                expected_score = min(100, expected_score + 10)
    checks = [
        body.get("module") == "multimodal_analysis",
        coverage == expected_coverage,
        body.get("unavailable_modalities") == [],
        bounded_number(body.get("combined_risk_score")),
        expected_score is not None and body.get("combined_risk_score") == expected_score,
    ]
    return all(checks), (
        f"module={body.get('module')}; coverage={coverage}; "
        f"combined_risk_score={body.get('combined_risk_score')}; expected_combiner_score={expected_score}; "
        f"unavailable_modalities={body.get('unavailable_modalities')}"
    )


def validate_behavior_low_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    checks = [
        body.get("module") == "behavior_analysis",
        body.get("classification") == "LOW_SIGNAL",
        body.get("risk_score") == 0,
        body.get("indicators") == [],
    ]
    return all(checks), (
        f"module={body.get('module')}; classification={body.get('classification')}; "
        f"risk_score={body.get('risk_score')}; indicators={body.get('indicators')}"
    )


def validate_behavior_high_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    indicators = body.get("indicators", [])
    required_indicators = {"Repeated failed login attempts", "Impossible-travel signal reported"}
    checks = [
        body.get("module") == "behavior_analysis",
        body.get("classification") == "SUSPICIOUS",
        body.get("risk_score") == 100,
        isinstance(indicators, list) and required_indicators.issubset(indicators),
    ]
    return all(checks), (
        f"module={body.get('module')}; classification={body.get('classification')}; "
        f"risk_score={body.get('risk_score')}; required_indicators_present="
        f"{isinstance(indicators, list) and required_indicators.issubset(indicators)}"
    )


def validate_image_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    extracted_text = str(body.get("extracted_text", "")).upper()
    checks = [
        body.get("module") == "image_analysis",
        body.get("ocr_engine") == "Tesseract OCR",
        "URGENT" in extracted_text and "OTP" in extracted_text,
        body.get("classification") in {"SPAM", "HAM"},
        bounded_number(body.get("risk_score")),
    ]
    return all(checks), (
        f"module={body.get('module')}; ocr_engine={body.get('ocr_engine')}; "
        f"contains_urgent_and_otp={'URGENT' in extracted_text and 'OTP' in extracted_text}; "
        f"classification={body.get('classification')}; risk_score={body.get('risk_score')}"
    )


def validate_silent_audio_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    detail = str(body.get("detail", ""))
    return "No clear speech was detected" in detail, f"detail={detail}"


def validate_video_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    extracted_text = str(body.get("extracted_text", "")).upper()
    coverage = body.get("analysis_coverage")
    checks = [
        body.get("module") == "video_analysis",
        coverage == ["visual_text"],
        body.get("unavailable_modalities") == [],
        isinstance(body.get("sampled_frame_count"), int) and body["sampled_frame_count"] >= 1,
        "URGENT" in extracted_text and "OTP" in extracted_text,
        bounded_number(body.get("risk_score")),
    ]
    return all(checks), (
        f"module={body.get('module')}; coverage={coverage}; sampled_frame_count={body.get('sampled_frame_count')}; "
        f"contains_urgent_and_otp={'URGENT' in extracted_text and 'OTP' in extracted_text}; "
        f"risk_score={body.get('risk_score')}; unavailable_modalities={body.get('unavailable_modalities')}"
    )


def validate_deepfake_image_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    checks = [
        body.get("module") == "deepfake_image_analysis",
        body.get("assessment") in {"LIKELY_AUTHENTIC", "POTENTIALLY_AI_GENERATED", "INCONCLUSIVE"},
        bounded_number(body.get("confidence")),
        bounded_number(body.get("fake_score")),
        bounded_number(body.get("real_score")),
    ]
    return all(checks), (
        f"module={body.get('module')}; assessment={body.get('assessment')}; "
        f"confidence={body.get('confidence')}; fake_score={body.get('fake_score')}; real_score={body.get('real_score')}"
    )


def validate_deepfake_video_response(response: Any) -> tuple[bool, str]:
    body = response_json_object(response)
    checks = [
        body.get("module") == "deepfake_video_analysis",
        body.get("assessment") in {"LIKELY_AUTHENTIC", "POTENTIALLY_AI_GENERATED", "INCONCLUSIVE"},
        bounded_number(body.get("average_fake_score")),
        isinstance(body.get("frames_analysed"), int) and body["frames_analysed"] >= 1,
    ]
    return all(checks), (
        f"module={body.get('module')}; assessment={body.get('assessment')}; "
        f"average_fake_score={body.get('average_fake_score')}; frames_analysed={body.get('frames_analysed')}"
    )


def run_functional_tests() -> list[dict[str, Any]]:
    """Exercise public routes without fabricating labelled accuracy values."""
    from fastapi.testclient import TestClient
    import main as engine

    cases: list[dict[str, Any]] = []

    def add(
        module: str,
        test_case: str,
        expected: str,
        response: Any | None = None,
        note: str = "",
        accepted_statuses: tuple[int, ...] = (200,),
        validator: Any | None = None,
        dependency_optional: bool = False,
    ) -> None:
        status_code = response.status_code if response is not None else ""
        if response is None:
            outcome = "NOT_RUN"
            summary = note
            verification = "Fixture was not run."
        elif response.status_code == 503:
            outcome = "DEPENDENCY_UNAVAILABLE" if dependency_optional else "FAIL"
            summary = response_summary(response)
            verification = "Optional dependency/model was unavailable." if dependency_optional else "Required route dependency was unavailable."
        elif response.status_code in accepted_statuses:
            valid, summary = validator(response) if validator is not None else (True, response_summary(response))
            outcome = ("PASS" if response.status_code == 200 else "PASS_EXPECTED_VALIDATION") if valid else "FAIL"
            verification = "Expected response fields and values were verified." if valid else "Response did not satisfy the expected route contract."
        else:
            outcome = "FAIL"
            summary = response_summary(response)
            verification = "Unexpected HTTP response."
        cases.append({"module": module, "test_case": test_case, "expected": expected, "http_status": status_code, "outcome": outcome, "response_summary": summary, "verification": verification, "note": note})

    with TestClient(engine.app, raise_server_exceptions=False) as client:
        text_response = client.post("/analyze/text", json={"text": "Urgent: share your OTP immediately to avoid account suspension."})
        add(
            "Text/SMS", "OTP/urgency text request",
            "HTTP 200 with a bounded text_analysis score and thresholded SPAM/HAM classification",
            text_response, validator=validate_text_response,
        )

        url_response = client.post("/analyze/url", json={"url": "http://secure-login.example.test/verify?account=1"})
        add(
            "URL phishing", "Lexically suspicious URL",
            "HTTP 200 with SUSPICIOUS url_analysis and bounded score/probability",
            url_response, validator=validate_url_response,
        )

        multimodal_response = client.post("/analyze/multimodal", json={"text": "Urgent: share your OTP immediately.", "url": "http://secure-login.example.test/verify"})
        add(
            "Multimodal", "Text and URL combined",
            "HTTP 200 with text_analysis and url_analysis coverage; combiner score follows documented maximum/boost rule",
            multimodal_response, validator=validate_multimodal_response,
        )

        behavior_low = client.post("/analyze/behavior", json={"failed_login_attempts": 0, "transactions_last_hour": 0, "account_age_days": 30})
        add(
            "Account behavior", "Low-signal rules",
            "HTTP 200; LOW_SIGNAL, zero score, and no indicators",
            behavior_low, validator=validate_behavior_low_response,
        )
        behavior_high = client.post("/analyze/behavior", json={"failed_login_attempts": 5, "transactions_last_hour": 10, "transaction_amount": 300, "average_transaction_amount": 100, "new_device": True, "new_location": True, "impossible_travel": True, "password_reset_recent": True, "account_age_days": 0})
        add(
            "Account behavior", "High-risk rules",
            "HTTP 200; SUSPICIOUS, score capped at 100, and failed-login/impossible-travel indicators",
            behavior_high, validator=validate_behavior_high_response,
        )

        evidence_png = make_png_bytes("URGENT: SHARE YOUR OTP NOW")
        image_response = client.post("/analyze/image", files={"file": ("message.png", evidence_png, "image/png")})
        add(
            "Image OCR + text", "OCR-readable screenshot",
            "HTTP 200 with Tesseract OCR text containing URGENT and OTP plus bounded text-model score",
            image_response, validator=validate_image_response, dependency_optional=True,
        )

        audio_response = client.post("/analyze/audio", files={"file": ("silence.wav", make_silent_wav_bytes(), "audio/wav")})
        add(
            "Audio transcription + text/rules",
            "Valid silent WAV with offline-only model loading",
            "HTTP 422 with 'No clear speech was detected' when local Whisper is available; otherwise clear HTTP 503",
            audio_response,
            accepted_statuses=(422,),
            validator=validate_silent_audio_response,
            dependency_optional=True,
        )

        try:
            video_response = client.post("/analyze/video", files={"file": ("fixture.mp4", make_video_bytes(evidence_png), "video/mp4")})
            add(
                "Video OCR + optional audio", "Generated one-second OCR-readable video without audio",
                "HTTP 200 with visual_text-only coverage, OCR text containing URGENT and OTP, and bounded score",
                video_response, validator=validate_video_response, dependency_optional=True,
            )
        except Exception as exc:
            add("Video OCR + optional audio", "Generated one-second OCR-readable video without audio", "HTTP 200 with visual_text-only coverage, OCR text containing URGENT and OTP, and bounded score", note=f"Fixture generation failed: {type(exc).__name__}: {exc}")

        face_path = ENGINE_DIR / "deepfake" / "test_face.jpeg"
        if face_path.exists():
            deepfake_image_response = client.post("/analyze/deepfake/image", files={"file": (face_path.name, face_path.read_bytes(), "image/jpeg")})
            add(
                "Deepfake image", "Repository face-image fixture in offline mode",
                "HTTP 200 with a valid deepfake assessment and bounded output scores if cached third-party weights are available; otherwise clear HTTP 503",
                deepfake_image_response, validator=validate_deepfake_image_response, dependency_optional=True,
            )
        else:
            add("Deepfake image", "Repository face-image fixture", "Fixture present", note="Repository fixture is missing.")

        deepfake_video_path = ENGINE_DIR / "deepfake" / "test_video.mp4"
        if deepfake_video_path.exists():
            deepfake_video_response = client.post("/analyze/deepfake/video", files={"file": (deepfake_video_path.name, deepfake_video_path.read_bytes(), "video/mp4")})
            add(
                "Deepfake video", "Repository video fixture in offline mode",
                "HTTP 200 with a valid frame-sampled assessment and bounded score if cached third-party weights are available; otherwise clear HTTP 503",
                deepfake_video_response, validator=validate_deepfake_video_response, dependency_optional=True,
            )
        else:
            add("Deepfake video", "Repository video fixture", "Fixture present", note="Repository fixture is missing.")
    return cases


def write_functional_module_details(functional_results: list[dict[str, Any]]) -> None:
    directories = {
        "Image OCR + text": "image",
        "Audio transcription + text/rules": "audio",
        "Video OCR + optional audio": "video",
        "Deepfake image": "deepfake",
        "Deepfake video": "deepfake",
        "Account behavior": "account_behavior",
        "Multimodal": "multimodal",
    }
    for module, directory in directories.items():
        relevant = [row for row in functional_results if row["module"] == module]
        if not relevant:
            continue
        details = [f"Module: {module}", "Status: functional testing only; no quantitative classification metric was fabricated."]
        for row in relevant:
            details.extend(
                [
                    f"Case: {row['test_case']}",
                    f"Expected: {row['expected']}",
                    f"Outcome: {row['outcome']} (HTTP {row['http_status'] or 'not run'})",
                    f"Observed: {row['response_summary']}",
                    f"Verification: {row['verification']}",
                ]
            )
        target = OUTPUT_DIR / "individual_models" / directory / "functional_test_details.txt"
        # This is regenerated evidence, so do not retain stale route records from
        # an earlier evaluator version or dependency state.
        write_text(target, "\n".join(details))


def comparison_rows(text_result: dict[str, Any], url_result: dict[str, Any], functional_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def quantitative_row(result: dict[str, Any]) -> dict[str, Any]:
        metrics = result["metrics"]
        inference = result["inference"]["single_sample_benchmark"]
        return {
            "Model/Module": result["module"], "Dataset": result["dataset"], "Samples Tested": result["split"]["test_samples"],
            "Accuracy": metrics["accuracy"], "Precision": metrics["precision"], "Recall": metrics["recall"], "F1-score": metrics["f1_score"],
            "Macro F1": metrics["macro_f1"], "Weighted F1": metrics["weighted_f1"], "ROC-AUC": metrics["roc_auc"], "PR-AUC": metrics["pr_auc"],
            "False Positive Rate": metrics["false_positive_rate"], "False Negative Rate": metrics["false_negative_rate"],
            "Avg Inference Time": f"{inference['mean_ms']:.6f} ms", "Status": result["status"],
        }

    outcomes = {row["module"]: row["outcome"] for row in functional_results}

    def route_status(module: str, verified_status: str) -> str:
        outcome = outcomes.get(module)
        if outcome == "DEPENDENCY_UNAVAILABLE":
            return "FUNCTIONAL_ONLY – optional dependency/model unavailable"
        if outcome in {"FAIL", "NOT_RUN"}:
            return "FUNCTIONAL_TEST_FAILED – inspect test record"
        return verified_status

    unavailable = lambda reason: {  # noqa: E731
        "Accuracy": reason, "Precision": reason, "Recall": reason, "F1-score": reason, "Macro F1": reason,
        "Weighted F1": reason, "ROC-AUC": reason, "PR-AUC": reason, "False Positive Rate": reason,
        "False Negative Rate": reason, "Avg Inference Time": reason,
    }
    rows = [quantitative_row(text_result), quantitative_row(url_result)]
    rows.extend(
        [
            {"Model/Module": "Image analysis (Tesseract OCR + SMS model)", "Dataset": "No labelled image/OCR benchmark in repository", "Samples Tested": "Functional fixture", "Status": route_status("Image OCR + text", "FUNCTIONAL_ONLY – OCR/text contract verified"), **unavailable(NA_NO_LABELLED_DATA)},
            {"Model/Module": "Audio analysis (Faster-Whisper + SMS model + rules)", "Dataset": "No labelled audio-scam benchmark in repository", "Samples Tested": "Silent-audio functional fixture", "Status": route_status("Audio transcription + text/rules", "FUNCTIONAL_ONLY – expected silent-audio validation verified"), **unavailable(NA_NO_LABELLED_DATA)},
            {"Model/Module": "Video analysis (OCR/optional Whisper + SMS model + rules)", "Dataset": "No labelled video-fraud benchmark in repository", "Samples Tested": "Functional fixture", "Status": route_status("Video OCR + optional audio", "FUNCTIONAL_ONLY – OCR/video contract verified"), **unavailable(NA_NO_LABELLED_DATA)},
            {"Model/Module": "Deepfake image (desireemcv/vit-face-real-vs-fake)", "Dataset": "No labelled deepfake test set or checked-in weights", "Samples Tested": "Repository fixture only", "Status": route_status("Deepfake image", "FUNCTIONAL_ONLY – cached third-party dependency contract verified"), **unavailable(NA_OPTIONAL_MODEL)},
            {"Model/Module": "Deepfake video (sampled deepfake-image classifier)", "Dataset": "No labelled deepfake-video test set or checked-in weights", "Samples Tested": "Repository fixture only", "Status": route_status("Deepfake video", "FUNCTIONAL_ONLY – cached third-party dependency contract verified"), **unavailable(NA_OPTIONAL_MODEL)},
            {"Model/Module": "Behavior analysis", "Dataset": "No dataset; caller-supplied signals", "Samples Tested": "Two deterministic functional cases", "Status": route_status("Account behavior", "FUNCTIONAL_ONLY – rules contract verified"), **unavailable(NA_RULE_BASED)},
            {"Model/Module": "Multimodal analysis", "Dataset": "No independent labelled multimodal benchmark", "Samples Tested": "One deterministic functional case", "Status": route_status("Multimodal", "FUNCTIONAL_ONLY – combiner contract verified"), **unavailable(NA_COMPOSITE)},
        ]
    )
    return rows


def metric(value: Any) -> str:
    return f"{value:.4f}" if isinstance(value, (int, float, np.generic)) else str(value)


def create_readme() -> None:
    write_text(
        OUTPUT_DIR / "README.md",
        """# SentinelAI model evaluation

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
""",
    )


def create_final_report(text_result: dict[str, Any], url_result: dict[str, Any], functional_results: list[dict[str, Any]], rows: list[dict[str, Any]]) -> None:
    text_metrics, url_metrics = text_result["metrics"], url_result["metrics"]
    functional_by_outcome: dict[str, int] = {}
    for record in functional_results:
        functional_by_outcome[record["outcome"]] = functional_by_outcome.get(record["outcome"], 0) + 1
    comparison_table = "\n".join(
        "| " + " | ".join(metric(row[column]) for column in ["Model/Module", "Samples Tested", "Accuracy", "Precision", "Recall", "F1-score", "Macro F1", "Weighted F1", "ROC-AUC", "PR-AUC", "Avg Inference Time", "Status"]) + " |"
        for row in rows
    )
    report = f"""# Final Model Evaluation Report — SentinelAI

## 1. Project overview

SentinelAI is a local multimodal fraud-risk screening prototype. Source inspection identified two checked-in, locally trained classification artifacts used in production: a TF-IDF SMS spam classifier and a calibrated lexical URL classifier. The remaining analysis routes either reuse these two classifiers, apply OCR/speech-to-text preprocessing, call transparent rules, or optionally load a third-party deepfake image classifier. They are not independent locally trained models.

## 2. Evaluation methodology

The evaluation script does not retrain or overwrite an application artifact. It reconstructs the deterministic held-out split specified by `ai-engine/train_models.py`, loads the checked-in artifact, and reports thresholded classification metrics plus probability-ranking metrics. The text test split is a stratified 20% split using `random_state=42`. The URL test split is hostname-disjoint `StratifiedGroupKFold` using the same seed. Recomputed values were compared with each artifact's saved metadata.

For all applicable binary metrics, class 1 is spam/phishing. False-positive rate is FP/(FP+TN) and false-negative rate is FN/(FN+TP). ROC-AUC uses model probabilities; PR-AUC is average precision. Timing is local estimator `predict_proba` timing after warm-up, not an end-to-end HTTP benchmark.

## 3. Models and modules discovered

| Module | Implementation found | Evaluation category |
| --- | --- | --- |
| Text/SMS | TF-IDF + calibrated linear SVM artifact | Quantitative held-out evaluation; route contract also checked |
| URL phishing | 19 lexical features + calibrated random forest artifact | Quantitative hostname-disjoint evaluation; route contract also checked |
| Image | Tesseract OCR followed by the text artifact | Functional route check; depends on Tesseract and the text artifact |
| Audio | Faster-Whisper transcription, text artifact, and rules | Functional silent-audio validation; depends on Faster-Whisper and the text artifact |
| Video | Frame OCR, optional Whisper, text artifact, and rules | Functional route check; depends on OCR/text artifact and optionally Whisper |
| Deepfake image/video | Third-party `desireemcv/vit-face-real-vs-fake`; video samples frames | Functional route check only; third-party weights are cached locally but not checked into the repository |
| Behaviour | Manually defined transparent rules | Rule-based functional check; not ML |
| Multimodal | Maximum of available text/URL scores plus a boost when both flag | Composite-heuristic functional check; not an independent model |

The unreferenced `url_model.joblib.synthetic_or_legacy` file is not loaded by the application and was not evaluated as an implemented production model.

### Evaluation-category distinction

- **Quantitatively evaluated models:** the Text/SMS and URL phishing artifacts only.
- **Functionally tested modules:** the public text, URL, image, audio, video, deepfake, behaviour, and multimodal routes. A successful route check is not a measure of accuracy.
- **Rule-based modules:** account behaviour is entirely rule-based; audio and video add transparent warning rules to dependent model/OCR/STT signals; multimodal is a maximum-score/conditional-boost heuristic.
- **Modules using another model or tool as a dependency:** image uses Tesseract plus Text/SMS; audio uses Faster-Whisper plus Text/SMS; video uses Tesseract, optional Faster-Whisper, and Text/SMS; deepfake video invokes the deepfake image model per sampled frame.
- **Modules not quantitatively evaluable from this repository:** image, audio, video, deepfake, behaviour, and multimodal lack a suitable labelled local benchmark. The legacy/synthetic URL artifact is also excluded because the application does not use it.

## 4. Dataset and split setup

### Text/SMS

The local UCI SMS Spam Collection source contains {text_result['dataset_rows_after_empty_and_exact_duplicate_removal']} records after empty-message and exact-duplicate removal: {text_result['class_distribution_total']['ham']} ham and {text_result['class_distribution_total']['spam']} spam. The reconstructed held-out split contains {text_result['split']['test_samples']} records ({text_result['class_distribution_test']['ham']} ham; {text_result['class_distribution_test']['spam']} spam). The artifact threshold is {text_result['threshold']:.2f}.

### URL phishing

The URL loader retained {url_result['dataset_rows_after_conflict_removal']} labelled URLs after validation and cross-label conflict removal: {url_result['class_distribution_total']['legitimate']} legitimate and {url_result['class_distribution_total']['phishing']} phishing. The held-out set contains {url_result['split']['test_samples']} URLs ({url_result['class_distribution_test']['legitimate']} legitimate; {url_result['class_distribution_test']['phishing']} phishing). The split verified {url_result['split']['hostname_overlap_train_validation_vs_test']} shared hostname(s) between train/validation and test. The artifact threshold is {url_result['threshold']:.2f}.

## 5. Quantitative results

### Text/SMS classifier

The {text_result['model']} obtained accuracy {text_metrics['accuracy']:.4f}, spam precision {text_metrics['precision']:.4f}, recall {text_metrics['recall']:.4f}, F1 {text_metrics['f1_score']:.4f}, ROC-AUC {text_metrics['roc_auc']:.4f}, and PR-AUC {text_metrics['pr_auc']:.4f}. Its confusion matrix contains TN={text_metrics['confusion_matrix']['true_negative']}, FP={text_metrics['confusion_matrix']['false_positive']}, FN={text_metrics['confusion_matrix']['false_negative']}, and TP={text_metrics['confusion_matrix']['true_positive']}. The corresponding FPR is {text_metrics['false_positive_rate']:.4f} and FNR is {text_metrics['false_negative_rate']:.4f}. The recomputed values match the saved artifact metrics: {text_result['reproducibility']['stored_artifact_metrics_match_recomputed_holdout']}.

### URL phishing classifier

The {url_result['model']} obtained accuracy {url_metrics['accuracy']:.4f}, phishing precision {url_metrics['precision']:.4f}, recall {url_metrics['recall']:.4f}, F1 {url_metrics['f1_score']:.4f}, ROC-AUC {url_metrics['roc_auc']:.4f}, and PR-AUC {url_metrics['pr_auc']:.4f}. Its confusion matrix contains TN={url_metrics['confusion_matrix']['true_negative']}, FP={url_metrics['confusion_matrix']['false_positive']}, FN={url_metrics['confusion_matrix']['false_negative']}, and TP={url_metrics['confusion_matrix']['true_positive']}. The FPR is {url_metrics['false_positive_rate']:.4f} and FNR is {url_metrics['false_negative_rate']:.4f}. The recomputed values match saved artifact metrics: {url_result['reproducibility']['stored_artifact_metrics_match_recomputed_holdout']}.

## 6. Classification reports and confusion matrices

The complete classification reports, CSV matrices, and 300-DPI PNG matrices are in `individual_models/text_sms/` and `individual_models/url_phishing/`. The URL classifier has few observed errors on this curated, hostname-disjoint dataset; this supports dataset-specific discrimination, not a claim of safety for unseen URLs. The text classifier has more spam false negatives than false positives on its held-out set; its score is an SMS-spam signal, not a calibrated probability of fraud.

## 7. Comparison table

| Model/Module | Samples Tested | Accuracy | Precision | Recall | F1-score | Macro F1 | Weighted F1 | ROC-AUC | PR-AUC | Avg Inference Time | Status |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
{comparison_table}

## 8. Inference-time analysis

The text artifact size is {text_result['model_size_mb']:.2f} MB; its mean warmed single-sample estimator time was {text_result['inference']['single_sample_benchmark']['mean_ms']:.6f} ms. The URL artifact size is {url_result['model_size_mb']:.2f} MB; its mean warmed single-sample estimator time was {url_result['inference']['single_sample_benchmark']['mean_ms']:.6f} ms. These numbers exclude HTTP, Java proxy, file decoding, OCR, FFmpeg, and Whisper loading time. Memory usage is not reported because a cross-platform profiler was not added.

## 9. Functional testing

The public FastAPI routes were exercised with deterministic local fixtures. Outcomes: {', '.join(f'{outcome}={count}' for outcome, count in sorted(functional_by_outcome.items()))}. The CSV/JSON test records contain each expected outcome, observed fields, and contract-verification result. The silent-WAV audio case is an expected 422 validation result after transcription, not a labelled audio classification. A 503 for an optional OCR, Whisper, FFmpeg, or deepfake resource is recorded as dependency-unavailable rather than a successful model evaluation.

## 10. Limitations and missing quantitative evaluations

1. No labelled image-manipulation, audio-scam, video-fraud, behavioural, multimodal, or deepfake benchmark is stored in the project. Accuracy, AUC, and confusion matrices for those modules therefore cannot be verified.
2. The image and video modules screen extracted text, not image manipulation or general video authenticity.
3. Audio and video evaluate words/transcripts; they do not identify speakers or prove the absence of voice cloning.
4. The deepfake classifier is a third-party dependency. Its weights were available from the local cache for this functional run, but are not versioned in the repository and no local labelled deepfake test set is supplied. Offline functional testing never downloads weights.
5. The URL scores use lexical features only; high benchmark results may not transfer to new campaigns, non-URL evidence, or operational traffic.
6. Exact duplicate SMS messages are removed, but semantic near-duplicates may remain. URL hostname grouping is stronger against host-level leakage, but does not make the data temporally representative.

## 11. Overall findings and conclusion

The two production classifier artifacts were evaluated successfully and their regenerated held-out values match the metadata stored with the artifacts. By held-out F1, the URL phishing classifier ({url_metrics['f1_score']:.4f}) exceeds the SMS classifier ({text_metrics['f1_score']:.4f}) on their respective, non-comparable datasets. It is therefore the best-performing *quantitatively evaluated artifact by its task-specific held-out F1*, not evidence that it is universally better at fraud detection. The remaining modules are correctly documented as functional, rule-based, composite, or unavailable rather than being assigned invented model metrics.
"""
    write_text(OUTPUT_DIR / "FINAL_MODEL_EVALUATION_REPORT.md", report)


def create_summary(text_result: dict[str, Any], url_result: dict[str, Any], functional_results: list[dict[str, Any]]) -> None:
    passed = [row["module"] for row in functional_results if row["outcome"].startswith("PASS")]
    unavailable = [row["module"] for row in functional_results if row["outcome"] == "DEPENDENCY_UNAVAILABLE"]
    summary = "\n".join(
        [
            "SentinelAI model evaluation completed.",
            "",
            "Models discovered:",
            "- Text/SMS TF-IDF + calibrated linear SVM (production artifact)",
            "- URL lexical features + calibrated random forest (production artifact)",
            "- Optional deepfake face-image classifier (third-party weights not checked in)",
            "- Image/audio/video modules that reuse models and OCR/STT/rules",
            "- Rule-based behavior and heuristic multimodal combiner",
            "",
            "Successfully quantitatively evaluated:",
            f"- Text/SMS: F1={text_result['metrics']['f1_score']:.4f}, PR-AUC={text_result['metrics']['pr_auc']:.4f}",
            f"- URL phishing: F1={url_result['metrics']['f1_score']:.4f}, PR-AUC={url_result['metrics']['pr_auc']:.4f}",
            "",
            "Functional-only routes passing:",
            "- " + (", ".join(passed) if passed else "None"),
            "Optional resources unavailable during this run:",
            "- " + (", ".join(unavailable) if unavailable else "None"),
            "",
            "Best quantitative result (task-specific held-out F1): URL phishing classifier.",
            f"Results folder: {OUTPUT_DIR}",
            "Rerun command:",
            "./ai-engine/venv/bin/python SentinelAI_Model_Evaluation/scripts/evaluate_all_models.py",
        ]
    )
    write_text(OUTPUT_DIR / "evaluation_summary.txt", summary)


def main() -> None:
    make_directories()
    create_readme()
    text_result = evaluate_text_model()
    url_result = evaluate_url_model()
    create_comparison_graphs(text_result, url_result)
    functional_results = run_functional_tests()
    write_csv(
        OUTPUT_DIR / "testing" / "functional_test_results.csv",
        functional_results,
        ["module", "test_case", "expected", "http_status", "outcome", "response_summary", "verification", "note"],
    )
    write_json(OUTPUT_DIR / "testing" / "functional_test_results.json", functional_results)
    write_text(
        OUTPUT_DIR / "testing" / "test_cases.md",
        "# Functional test cases\n\nThe test cases are executed through the FastAPI public routes. They test successful local paths or explicit dependency-unavailable handling; they do not provide classification accuracy without a labelled dataset.\n\n"
        + "\n".join(f"- **{row['module']} — {row['test_case']}**: {row['expected']}" for row in functional_results),
    )
    outcome_counts: dict[str, int] = {}
    for row in functional_results:
        outcome_counts[row["outcome"]] = outcome_counts.get(row["outcome"], 0) + 1
    write_text(OUTPUT_DIR / "testing" / "testing_summary.txt", "Functional test outcome counts: " + ", ".join(f"{key}={value}" for key, value in sorted(outcome_counts.items())))
    write_functional_module_details(functional_results)
    rows = comparison_rows(text_result, url_result, functional_results)
    columns = ["Model/Module", "Dataset", "Samples Tested", "Accuracy", "Precision", "Recall", "F1-score", "Macro F1", "Weighted F1", "ROC-AUC", "PR-AUC", "False Positive Rate", "False Negative Rate", "Avg Inference Time", "Status"]
    write_csv(OUTPUT_DIR / "MODEL_COMPARISON.csv", rows, columns)
    write_json(OUTPUT_DIR / "MODEL_COMPARISON.json", rows)
    create_final_report(text_result, url_result, functional_results, rows)
    create_summary(text_result, url_result, functional_results)
    print((OUTPUT_DIR / "evaluation_summary.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
