# Final Model Evaluation Report — SentinelAI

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

The local UCI SMS Spam Collection source contains 5158 records after empty-message and exact-duplicate removal: 4516 ham and 642 spam. The reconstructed held-out split contains 1032 records (904 ham; 128 spam). The artifact threshold is 0.62.

### URL phishing

The URL loader retained 177636 labelled URLs after validation and cross-label conflict removal: 134834 legitimate and 42802 phishing. The held-out set contains 35528 URLs (26967 legitimate; 8561 phishing). The split verified 0 shared hostname(s) between train/validation and test. The artifact threshold is 0.79.

## 5. Quantitative results

### Text/SMS classifier

The Calibrated Linear SVM obtained accuracy 0.9855, spam precision 0.9669, recall 0.9141, F1 0.9398, ROC-AUC 0.9949, and PR-AUC 0.9778. Its confusion matrix contains TN=900, FP=4, FN=11, and TP=117. The corresponding FPR is 0.0044 and FNR is 0.0859. The recomputed values match the saved artifact metrics: True.

### URL phishing classifier

The Random Forest obtained accuracy 0.9980, phishing precision 0.9994, recall 0.9924, F1 0.9959, ROC-AUC 0.9991, and PR-AUC 0.9986. Its confusion matrix contains TN=26962, FP=5, FN=65, and TP=8496. The FPR is 0.0002 and FNR is 0.0076. The recomputed values match saved artifact metrics: True.

## 6. Classification reports and confusion matrices

The complete classification reports, CSV matrices, and 300-DPI PNG matrices are in `individual_models/text_sms/` and `individual_models/url_phishing/`. The URL classifier has few observed errors on this curated, hostname-disjoint dataset; this supports dataset-specific discrimination, not a claim of safety for unseen URLs. The text classifier has more spam false negatives than false positives on its held-out set; its score is an SMS-spam signal, not a calibrated probability of fraud.

## 7. Comparison table

| Model/Module | Samples Tested | Accuracy | Precision | Recall | F1-score | Macro F1 | Weighted F1 | ROC-AUC | PR-AUC | Avg Inference Time | Status |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Text/SMS spam classifier | 1032.0000 | 0.9855 | 0.9669 | 0.9141 | 0.9398 | 0.9657 | 0.9853 | 0.9949 | 0.9778 | 2.878674 ms | QUANTITATIVELY_EVALUATED |
| URL phishing classifier | 35528.0000 | 0.9980 | 0.9994 | 0.9924 | 0.9959 | 0.9973 | 0.9980 | 0.9991 | 0.9986 | 36.260572 ms | QUANTITATIVELY_EVALUATED |
| Image analysis (Tesseract OCR + SMS model) | Functional fixture | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | FUNCTIONAL_ONLY – OCR/text contract verified |
| Audio analysis (Faster-Whisper + SMS model + rules) | Silent-audio functional fixture | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | FUNCTIONAL_ONLY – expected silent-audio validation verified |
| Video analysis (OCR/optional Whisper + SMS model + rules) | Functional fixture | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | N/A – no suitable labelled evaluation dataset is included | FUNCTIONAL_ONLY – OCR/video contract verified |
| Deepfake image (desireemcv/vit-face-real-vs-fake) | Repository fixture only | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | FUNCTIONAL_ONLY – cached third-party dependency contract verified |
| Deepfake video (sampled deepfake-image classifier) | Repository fixture only | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | N/A – optional third-party model weights/dataset are not included | FUNCTIONAL_ONLY – cached third-party dependency contract verified |
| Behavior analysis | Two deterministic functional cases | N/A – transparent rule-based heuristic, not a trained classifier | N/A – transparent rule-based heuristic, not a trained classifier | N/A – transparent rule-based heuristic, not a trained classifier | N/A – transparent rule-based heuristic, not a trained classifier | N/A – transparent rule-based heuristic, not a trained classifier | N/A – transparent rule-based heuristic, not a trained classifier | N/A – transparent rule-based heuristic, not a trained classifier | N/A – transparent rule-based heuristic, not a trained classifier | N/A – transparent rule-based heuristic, not a trained classifier | FUNCTIONAL_ONLY – rules contract verified |
| Multimodal analysis | One deterministic functional case | N/A – composite heuristic over existing model outputs | N/A – composite heuristic over existing model outputs | N/A – composite heuristic over existing model outputs | N/A – composite heuristic over existing model outputs | N/A – composite heuristic over existing model outputs | N/A – composite heuristic over existing model outputs | N/A – composite heuristic over existing model outputs | N/A – composite heuristic over existing model outputs | N/A – composite heuristic over existing model outputs | FUNCTIONAL_ONLY – combiner contract verified |

## 8. Inference-time analysis

The text artifact size is 0.89 MB; its mean warmed single-sample estimator time was 2.878674 ms. The URL artifact size is 26.93 MB; its mean warmed single-sample estimator time was 36.260572 ms. These numbers exclude HTTP, Java proxy, file decoding, OCR, FFmpeg, and Whisper loading time. Memory usage is not reported because a cross-platform profiler was not added.

## 9. Functional testing

The public FastAPI routes were exercised with deterministic local fixtures. Outcomes: PASS=9, PASS_EXPECTED_VALIDATION=1. The CSV/JSON test records contain each expected outcome, observed fields, and contract-verification result. The silent-WAV audio case is an expected 422 validation result after transcription, not a labelled audio classification. A 503 for an optional OCR, Whisper, FFmpeg, or deepfake resource is recorded as dependency-unavailable rather than a successful model evaluation.

## 10. Limitations and missing quantitative evaluations

1. No labelled image-manipulation, audio-scam, video-fraud, behavioural, multimodal, or deepfake benchmark is stored in the project. Accuracy, AUC, and confusion matrices for those modules therefore cannot be verified.
2. The image and video modules screen extracted text, not image manipulation or general video authenticity.
3. Audio and video evaluate words/transcripts; they do not identify speakers or prove the absence of voice cloning.
4. The deepfake classifier is a third-party dependency. Its weights were available from the local cache for this functional run, but are not versioned in the repository and no local labelled deepfake test set is supplied. Offline functional testing never downloads weights.
5. The URL scores use lexical features only; high benchmark results may not transfer to new campaigns, non-URL evidence, or operational traffic.
6. Exact duplicate SMS messages are removed, but semantic near-duplicates may remain. URL hostname grouping is stronger against host-level leakage, but does not make the data temporally representative.

## 11. Overall findings and conclusion

The two production classifier artifacts were evaluated successfully and their regenerated held-out values match the metadata stored with the artifacts. By held-out F1, the URL phishing classifier (0.9959) exceeds the SMS classifier (0.9398) on their respective, non-comparable datasets. It is therefore the best-performing *quantitatively evaluated artifact by its task-specific held-out F1*, not evidence that it is universally better at fraud detection. The remaining modules are correctly documented as functional, rule-based, composite, or unavailable rather than being assigned invented model metrics.
