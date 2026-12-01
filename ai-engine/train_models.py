"""
SentinelAI model training
- Text: benchmark several models on the UCI SMS Spam Collection.
- URL: train only from a genuine labelled CSV (never synthetic data).

URL data is deliberately kept in two separately documented files:
    datasets/phishing_urls.csv   # label 1, cleaned PhishTank records
    datasets/legitimate_urls.csv # label 0, explicitly labelled legitimate data

See datasets/URL_DATASET_SOURCES.md. The URL model is skipped unless both files
meet the validation and minimum-size requirements; no benign URLs are invented.
"""

import csv
import os
import re
import json
import tempfile
import zipfile
import urllib.request
from urllib.parse import urlsplit

import joblib
import numpy as np
import pandas as pd

from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, average_precision_score, classification_report,
    confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score
)
from sklearn.model_selection import (
    train_test_split, StratifiedGroupKFold, StratifiedKFold, cross_val_score,
)
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import LinearSVC

from clean_urls import OUTPUT_COLUMNS, URLValidationError, normalize_url

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "datasets")
MODEL_DIR = os.path.join(BASE_DIR, "models")
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(MODEL_DIR, exist_ok=True)
RANDOM_STATE = 42
PHISHING_URL_PATH = os.path.join(DATA_DIR, "phishing_urls.csv")
LEGITIMATE_URL_PATH = os.path.join(DATA_DIR, "legitimate_urls.csv")
URL_MODEL_PATH = os.path.join(MODEL_DIR, "url_model.joblib")
URL_METRICS_PATH = os.path.join(MODEL_DIR, "url_model_metrics.json")
MIN_URL_ROWS_PER_CLASS = 1000
MIN_URL_HOSTS_PER_CLASS = 100


def report_metrics(y_true, probabilities, threshold=0.5, label_names=("Ham", "Spam")):
    predictions = (probabilities >= threshold).astype(int)
    print(f"Threshold: {threshold:.3f}")
    print(f"Accuracy:  {accuracy_score(y_true, predictions):.4f}")
    print(f"Precision: {precision_score(y_true, predictions, zero_division=0):.4f}")
    print(f"Recall:    {recall_score(y_true, predictions, zero_division=0):.4f}")
    print(f"F1:        {f1_score(y_true, predictions, zero_division=0):.4f}")
    print(f"PR-AUC:    {average_precision_score(y_true, probabilities):.4f}")
    try:
        print(f"ROC-AUC:   {roc_auc_score(y_true, probabilities):.4f}")
    except ValueError:
        pass
    print("Confusion matrix [ [TN, FP], [FN, TP] ]:")
    print(confusion_matrix(y_true, predictions))
    print(classification_report(
        y_true, predictions, target_names=list(label_names), zero_division=0
    ))


def choose_threshold(y_true, probabilities, min_precision=0.80):
    """Choose a validation threshold maximizing F1 while meeting a precision floor."""
    best = None
    for threshold in np.linspace(0.10, 0.90, 81):
        pred = (probabilities >= threshold).astype(int)
        precision = precision_score(y_true, pred, zero_division=0)
        recall = recall_score(y_true, pred, zero_division=0)
        f1 = f1_score(y_true, pred, zero_division=0)
        if precision >= min_precision and (best is None or f1 > best[0]):
            best = (f1, float(threshold), float(precision), float(recall))
    if best is None:
        # Fallback: maximize F1; this is a validation-set threshold, not a guarantee.
        candidates = []
        for threshold in np.linspace(0.10, 0.90, 81):
            pred = (probabilities >= threshold).astype(int)
            candidates.append((
                f1_score(y_true, pred, zero_division=0),
                float(threshold)
            ))
        best = max(candidates)
        return best[1]
    return best[1]


def load_sms_dataset():
    dataset_path = os.path.join(DATA_DIR, "SMSSpamCollection")
    zip_path = os.path.join(DATA_DIR, "sms_dataset.zip")
    if not os.path.exists(dataset_path):
        url = "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip"
        print("Downloading UCI SMS Spam Collection...")
        urllib.request.urlretrieve(url, zip_path)
        with zipfile.ZipFile(zip_path, "r") as archive:
            archive.extractall(DATA_DIR)
    df = pd.read_csv(
        dataset_path, sep="\t", header=None, names=["label", "message"],
        encoding="utf-8"
    ).dropna()
    df["message"] = df["message"].astype(str).str.strip()
    df = df[df["message"].str.len() > 0].drop_duplicates(subset=["message"])
    df = df[df["label"].isin(["ham", "spam"])]
    return df


def train_text_model():
    print("\n[1/2] Benchmarking SMS text models...")
    df = load_sms_dataset()
    X = df["message"]
    y = df["label"].map({"ham": 0, "spam": 1}).astype(int)

    # Keep the final test set untouched until the model and threshold are selected.
    X_trainval, X_test, y_trainval, y_test = train_test_split(
        X, y, test_size=0.20, random_state=RANDOM_STATE, stratify=y
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_trainval, y_trainval, test_size=0.20,
        random_state=RANDOM_STATE, stratify=y_trainval
    )

    def vectorizer():
        return TfidfVectorizer(
            lowercase=True, ngram_range=(1, 2), max_features=30000,
            min_df=2, sublinear_tf=True, strip_accents="unicode"
        )

    candidates = {
        "Logistic Regression": Pipeline([
            ("tfidf", vectorizer()),
            ("classifier", LogisticRegression(
                max_iter=2000, class_weight="balanced", C=2.0,
                random_state=RANDOM_STATE
            ))
        ]),
        "Complement Naive Bayes": Pipeline([
            ("tfidf", vectorizer()),
            ("classifier", ComplementNB(alpha=0.3))
        ]),
        "Calibrated Linear SVM": CalibratedClassifierCV(
            estimator=Pipeline([
                ("tfidf", vectorizer()),
                ("classifier", LinearSVC(
                    C=1.0, class_weight="balanced", random_state=RANDOM_STATE
                ))
            ]),
            method="sigmoid", cv=3
        )
    }

    cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=RANDOM_STATE)
    scores = {}
    print("\nCross-validation model comparison (PR-AUC):")
    for name, candidate in candidates.items():
        fold_scores = cross_val_score(
            candidate, X_train, y_train, cv=cv,
            scoring="average_precision", n_jobs=-1
        )
        scores[name] = float(np.mean(fold_scores))
        print(f"  {name}: {scores[name]:.4f} (std {np.std(fold_scores):.4f})")

    best_name = max(scores, key=scores.get)
    print(f"\nSelected using training-only CV: {best_name}")

    selected = clone(candidates[best_name])
    selected.fit(X_train, y_train)
    val_prob = selected.predict_proba(X_val)[:, 1]
    threshold = choose_threshold(y_val.to_numpy(), val_prob, min_precision=0.80)

    # Refit selected estimator on all development data. Threshold is fixed from validation.
    final_model = clone(candidates[best_name])
    final_model.fit(X_trainval, y_trainval)
    test_prob = final_model.predict_proba(X_test)[:, 1]

    print("\nHELD-OUT TEXT TEST RESULTS (test set not used for selection)")
    print(f"Records: {len(df)} | train+validation: {len(X_trainval)} | test: {len(X_test)}")
    report_metrics(y_test.to_numpy(), test_prob, threshold, ("Ham", "Spam"))

    artifact = {
        "estimator": final_model,
        "threshold": threshold,
        "metadata": {
            "task": "SMS spam classification (proxy signal, not fraud diagnosis)",
            "dataset": "UCI SMS Spam Collection",
            "selected_model": best_name,
            "selection_metric": "3-fold training-only PR-AUC",
            "validation_threshold_precision_target": 0.80,
            "cv_pr_auc": scores,
            "test_metrics": {
                "accuracy": float(accuracy_score(y_test, test_prob >= threshold)),
                "precision": float(precision_score(y_test, test_prob >= threshold, zero_division=0)),
                "recall": float(recall_score(y_test, test_prob >= threshold, zero_division=0)),
                "f1": float(f1_score(y_test, test_prob >= threshold, zero_division=0)),
                "pr_auc": float(average_precision_score(y_test, test_prob))
            },
            "random_state": RANDOM_STATE
        }
    }
    joblib.dump(artifact, os.path.join(MODEL_DIR, "text_model.joblib"))
    print("Saved calibrated text model and evaluation metadata.")


URL_FEATURE_NAMES = (
    "url_length", "hostname_length", "path_length", "dot_count", "hyphen_count",
    "at_count", "query_mark_count", "equals_count", "percent_count", "host_digit_count",
    "non_https", "ipv4_host", "punycode_host", "suspicious_word_count", "host_label_count",
    "double_slash_in_path", "explicit_port", "has_query", "has_fragment",
)


def extract_url_features(url):
    """Generate lexical URL-only features; this function never contacts the URL."""
    candidate = normalize_url(url)
    parsed = urlsplit(candidate)
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    full = candidate.lower()
    suspicious_words = [
        "login", "verify", "secure", "account", "update", "bank",
        "wallet", "payment", "confirm", "signin", "password", "support"
    ]
    try:
        port_flag = int(parsed.port is not None)
    except ValueError:  # normalize_url normally catches this first.
        port_flag = 1
    return [
        len(full), len(host), len(path), full.count("."), full.count("-"),
        full.count("@"), full.count("?"), full.count("="), full.count("%"),
        sum(c.isdigit() for c in host), int(parsed.scheme.lower() != "https"),
        int(bool(re.search(r"^(?:\d{1,3}\.){3}\d{1,3}$", host))),
        int("xn--" in host), sum(word in full for word in suspicious_words),
        len(host.split(".")) if host else 0, int("//" in parsed.path),
        int(port_flag), int(bool(parsed.query)), int(bool(parsed.fragment))
    ]


def hostname_for_url(url):
    """Return the validated hostname used as the leakage-prevention group."""
    return (urlsplit(normalize_url(url)).hostname or "").lower()


def _read_url_source(path, expected_label, source_name):
    """Read an exact ``url,label`` source and reject bad labels rather than guessing."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"missing {source_name} source: {path}")
    rows = []
    invalid_urls = 0
    with open(path, "r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise ValueError(f"{source_name} source is empty") from exc
        if tuple(header) != OUTPUT_COLUMNS:
            raise ValueError(
                f"{source_name} must contain exactly the columns {OUTPUT_COLUMNS}, got {header!r}"
            )
        for line_number, row in enumerate(reader, start=2):
            if len(row) != 2:
                raise ValueError(f"{source_name} row {line_number} does not have exactly two columns")
            raw_url, raw_label = row
            if raw_label != str(expected_label):
                raise ValueError(
                    f"{source_name} row {line_number} has label {raw_label!r}; expected {expected_label}"
                )
            try:
                url = normalize_url(raw_url)
            except URLValidationError:
                invalid_urls += 1
                continue
            rows.append((url, expected_label, source_name))
    frame = pd.DataFrame(rows, columns=["url", "label", "source"])
    before = len(frame)
    frame = frame.drop_duplicates(subset=["url"], keep="first").copy()
    print(
        f"{source_name}: {len(frame)} validated unique rows "
        f"({invalid_urls} invalid, {before - len(frame)} duplicates excluded)."
    )
    return frame


def load_url_training_data():
    """Load both classes, reject conflicts, and prepare hostname groups."""
    missing = [
        label for path, label in (
            (PHISHING_URL_PATH, "datasets/phishing_urls.csv"),
            (LEGITIMATE_URL_PATH, "datasets/legitimate_urls.csv"),
        ) if not os.path.exists(path)
    ]
    if missing:
        print("SKIPPED: URL model is not trained because required labelled sources are missing:")
        for path in missing:
            print(f"  - {path}")
        print("No legitimate URLs were fabricated. See datasets/URL_DATASET_SOURCES.md.")
        return None

    phishing = _read_url_source(PHISHING_URL_PATH, 1, "PhishTank phishing source")
    legitimate = _read_url_source(LEGITIMATE_URL_PATH, 0, "UCI legitimate source")
    df = pd.concat([phishing, legitimate], ignore_index=True)

    # A URL or hostname labelled both ways is ambiguous for this lexical model.
    conflicting_urls = df.groupby("url")["label"].nunique()
    conflicting_urls = set(conflicting_urls[conflicting_urls > 1].index)
    if conflicting_urls:
        df = df[~df["url"].isin(conflicting_urls)].copy()
    df = df.drop_duplicates(subset=["url"], keep="first").copy()
    df["hostname"] = df["url"].map(hostname_for_url)
    conflicting_hosts = df.groupby("hostname")["label"].nunique()
    conflicting_hosts = set(conflicting_hosts[conflicting_hosts > 1].index)
    if conflicting_hosts:
        df = df[~df["hostname"].isin(conflicting_hosts)].copy()
    if conflicting_urls or conflicting_hosts:
        print(
            "Excluded ambiguous cross-label data: "
            f"{len(conflicting_urls)} URLs and {len(conflicting_hosts)} hostnames."
        )

    class_counts = df["label"].value_counts().to_dict()
    host_counts = df.groupby("label")["hostname"].nunique().to_dict()
    for label, name in ((0, "legitimate"), (1, "phishing")):
        if class_counts.get(label, 0) < MIN_URL_ROWS_PER_CLASS:
            raise ValueError(
                f"URL model needs at least {MIN_URL_ROWS_PER_CLASS} validated {name} rows; "
                f"found {class_counts.get(label, 0)}."
            )
        if host_counts.get(label, 0) < MIN_URL_HOSTS_PER_CLASS:
            raise ValueError(
                f"URL model needs at least {MIN_URL_HOSTS_PER_CLASS} distinct {name} hostnames; "
                f"found {host_counts.get(label, 0)}."
            )
    return df.reset_index(drop=True)


def _grouped_splits(y, groups, desired_splits, random_state):
    """Build stratified folds that keep a hostname wholly within one fold."""
    group_counts = pd.DataFrame({"label": y, "hostname": groups}).groupby("label")["hostname"].nunique()
    splits = min(desired_splits, int(group_counts.min()))
    if splits < 2:
        raise ValueError("not enough distinct hostnames per class for grouped URL evaluation")
    splitter = StratifiedGroupKFold(n_splits=splits, shuffle=True, random_state=random_state)
    return list(splitter.split(np.zeros(len(y)), y, groups))


def _metric_dict(y_true, probabilities, threshold):
    predictions = (probabilities >= threshold).astype(int)
    metrics = {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "precision": float(precision_score(y_true, predictions, zero_division=0)),
        "recall": float(recall_score(y_true, predictions, zero_division=0)),
        "f1": float(f1_score(y_true, predictions, zero_division=0)),
        "pr_auc": float(average_precision_score(y_true, probabilities)),
    }
    try:
        metrics["roc_auc"] = float(roc_auc_score(y_true, probabilities))
    except ValueError:
        metrics["roc_auc"] = None
    return metrics


def _atomic_joblib_dump(artifact, destination):
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=".url-model-", suffix=".joblib", dir=MODEL_DIR
    )
    os.close(file_descriptor)
    try:
        joblib.dump(artifact, temporary_name)
        os.replace(temporary_name, destination)
    except BaseException:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
        raise


def _atomic_json_dump(payload, destination):
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=".url-metrics-", suffix=".json", dir=MODEL_DIR
    )
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temporary_name, destination)
    except BaseException:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
        raise


def train_url_model():
    print("\n[2/2] URL model training from separately labelled sources...")
    df = load_url_training_data()
    if df is None:
        return False

    y = df["label"].astype(int).to_numpy()
    groups = df["hostname"].to_numpy()
    X = np.asarray([extract_url_features(url) for url in df["url"]], dtype=float)

    # These are hostname-disjoint holdouts, not random URL splits.
    trainval_index, test_index = _grouped_splits(y, groups, desired_splits=5, random_state=RANDOM_STATE)[0]
    train_index_relative, validation_index_relative = _grouped_splits(
        y[trainval_index], groups[trainval_index], desired_splits=4, random_state=RANDOM_STATE + 1
    )[0]
    train_index = trainval_index[train_index_relative]
    validation_index = trainval_index[validation_index_relative]
    for name, index in (("train", train_index), ("validation", validation_index), ("test", test_index)):
        if len(np.unique(y[index])) != 2:
            raise ValueError(f"hostname-grouped {name} split does not contain both classes")
    train_hosts = set(groups[train_index])
    validation_hosts = set(groups[validation_index])
    test_hosts = set(groups[test_index])
    if train_hosts & validation_hosts or train_hosts & test_hosts or validation_hosts & test_hosts:
        raise RuntimeError("hostname leakage detected in URL data split")

    X_train, y_train = X[train_index], y[train_index]
    X_validation, y_validation = X[validation_index], y[validation_index]
    X_trainval, y_trainval = X[trainval_index], y[trainval_index]
    X_test, y_test = X[test_index], y[test_index]
    groups_train = groups[train_index]
    groups_trainval = groups[trainval_index]

    candidates = {
        "Extra Trees": ExtraTreesClassifier(
            n_estimators=300, min_samples_leaf=2, class_weight="balanced",
            random_state=RANDOM_STATE, n_jobs=1
        ),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, min_samples_leaf=2, class_weight="balanced",
            random_state=RANDOM_STATE, n_jobs=1
        ),
        "Logistic Regression": Pipeline([
            ("scale", StandardScaler()),
            ("classifier", LogisticRegression(
                max_iter=2000, class_weight="balanced", C=0.5,
                random_state=RANDOM_STATE
            ))
        ])
    }
    cv_splits = _grouped_splits(y_train, groups_train, desired_splits=3, random_state=RANDOM_STATE + 2)
    scores = {}
    print("\nHostname-grouped cross-validation model comparison (PR-AUC):")
    for name, candidate in candidates.items():
        fold_scores = cross_val_score(
            candidate, X_train, y_train, cv=cv_splits,
            scoring="average_precision", n_jobs=-1
        )
        scores[name] = float(np.mean(fold_scores))
        print(f"  {name}: {scores[name]:.4f} (std {np.std(fold_scores):.4f})")

    best_name = max(scores, key=scores.get)
    calibration_splits = _grouped_splits(
        y_train, groups_train, desired_splits=3, random_state=RANDOM_STATE + 3
    )
    calibrated = CalibratedClassifierCV(
        estimator=clone(candidates[best_name]), method="sigmoid", cv=calibration_splits
    )
    calibrated.fit(X_train, y_train)
    validation_probability = calibrated.predict_proba(X_validation)[:, 1]
    threshold = choose_threshold(y_validation, validation_probability, min_precision=0.80)

    final_calibration_splits = _grouped_splits(
        y_trainval, groups_trainval, desired_splits=3, random_state=RANDOM_STATE + 4
    )
    final_model = CalibratedClassifierCV(
        estimator=clone(candidates[best_name]), method="sigmoid", cv=final_calibration_splits
    )
    final_model.fit(X_trainval, y_trainval)
    test_probability = final_model.predict_proba(X_test)[:, 1]

    print("\nHELD-OUT URL TEST RESULTS (hostname-disjoint)")
    print(
        f"Rows: {len(df)} | train: {len(train_index)} | validation: {len(validation_index)} "
        f"| test: {len(test_index)}"
    )
    report_metrics(y_test, test_probability, threshold, ("Legitimate", "Phishing"))
    test_metrics = _metric_dict(y_test, test_probability, threshold)
    metadata = {
        "task": "URL phishing classification",
        "training_status": "validated_labelled_sources",
        "dataset": "Separate PhishTank phishing and UCI PhiUSIIL legitimate URL sources",
        "dataset_sources": {
            "phishing": "datasets/phishing_urls.csv (label 1; PhishTank)",
            "legitimate": "datasets/legitimate_urls.csv (label 0; UCI PhiUSIIL)",
        },
        "selected_model": best_name,
        "feature_set": "19 lexical URL-only features; no network requests or webpage features at inference",
        "feature_names": list(URL_FEATURE_NAMES),
        "selection_metric": "3-fold hostname-grouped training PR-AUC",
        "cv_pr_auc": scores,
        "split_strategy": "StratifiedGroupKFold grouped by normalised hostname; no hostname overlaps across train/validation/test",
        "class_counts_after_conflict_removal": {
            "legitimate": int((y == 0).sum()), "phishing": int((y == 1).sum())
        },
        "unique_hostnames_after_conflict_removal": {
            "legitimate": int(df.loc[df["label"] == 0, "hostname"].nunique()),
            "phishing": int(df.loc[df["label"] == 1, "hostname"].nunique()),
        },
        "split_counts": {
            "train": int(len(train_index)), "validation": int(len(validation_index)), "test": int(len(test_index)),
            "train_hostnames": int(len(train_hosts)), "validation_hostnames": int(len(validation_hosts)),
            "test_hostnames": int(len(test_hosts)),
        },
        "threshold": float(threshold),
        "test_metrics": test_metrics,
        "random_state": RANDOM_STATE,
        "evaluation_notice": "Held-out results are dataset-specific and are not a guarantee that a URL is safe or malicious.",
    }
    artifact = {"estimator": final_model, "threshold": threshold, "metadata": metadata}
    _atomic_joblib_dump(artifact, URL_MODEL_PATH)
    _atomic_json_dump(metadata, URL_METRICS_PATH)
    print(f"Saved validated URL model: {URL_MODEL_PATH}")
    print(f"Saved URL evaluation metadata: {URL_METRICS_PATH}")
    return True


if __name__ == "__main__":
    train_text_model()
    train_url_model()
    print("\nTraining run completed.")
