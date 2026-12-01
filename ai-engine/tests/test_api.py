"""Regression coverage for SentinelAI's public FastAPI contract."""

from __future__ import annotations

import sys
import io
import os
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fastapi.testclient import TestClient


ENGINE_DIR = Path(__file__).resolve().parents[1]
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import main as engine  # noqa: E402


app = engine.app


def png_bytes(text: str = "URGENT SHARE YOUR OTP") -> bytes:
    """Create a small, local OCR fixture without downloading any media."""

    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1400, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.text((40, 110), text, fill="black", font=ImageFont.load_default(size=64))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def wav_bytes() -> bytes:
    """Create a valid, one-second silent WAV fixture in memory."""

    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16_000)
        audio.writeframes(b"\0\0" * 16_000)
    return output.getvalue()


class FakeSpeechModel:
    def __init__(self, transcript="Urgent: share your OTP now.", error=None):
        self.transcript = transcript
        self.error = error
        self.path = None

    def transcribe(self, path, **_kwargs):
        self.path = path
        if self.error:
            raise self.error
        return [SimpleNamespace(text=self.transcript)], SimpleNamespace(language="en")


class APIContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_context = TestClient(app, raise_server_exceptions=False)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)

    def test_health_and_model_artifacts_are_available(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["text_model_loaded"])
        self.assertTrue(body["url_model_loaded"])
        self.assertEqual(body["status"], "healthy")

    def test_text_analysis_rejects_blank_input_and_bounds_scores(self):
        blank = self.client.post("/analyze/text", json={"text": "   "})
        self.assertEqual(blank.status_code, 422)

        suspicious = self.client.post(
            "/analyze/text",
            json={"text": "Urgent: send your OTP now to claim your prize."},
        )
        self.assertEqual(suspicious.status_code, 200)
        body = suspicious.json()
        self.assertEqual(body["module"], "text_analysis")
        self.assertLessEqual(body["risk_score"], 100)
        self.assertGreaterEqual(body["risk_score"], 0)
        self.assertIn(body["classification"], {"SPAM", "HAM"})

    def test_url_validation_and_analysis(self):
        invalid = self.client.post("/analyze/url", json={"url": "not a url"})
        self.assertEqual(invalid.status_code, 422)

        suspicious = self.client.post(
            "/analyze/url",
            json={"url": "http://secure-login.example.test/verify?account=1"},
        )
        self.assertEqual(suspicious.status_code, 200)
        body = suspicious.json()
        self.assertEqual(body["module"], "url_analysis")
        self.assertLessEqual(body["risk_score"], 100)
        self.assertGreaterEqual(body["risk_score"], 0)

    def test_multimodal_and_behavior_contracts(self):
        empty = self.client.post("/analyze/multimodal", json={"text": " ", "url": " "})
        self.assertEqual(empty.status_code, 422)

        result = self.client.post(
            "/analyze/multimodal",
            json={
                "text": "Please verify your account immediately and share your OTP.",
                "url": "http://secure-login.example.test/verify",
            },
        )
        self.assertEqual(result.status_code, 200)
        body = result.json()
        self.assertEqual(body["module"], "multimodal_analysis")
        self.assertLessEqual(body["combined_risk_score"], 100)
        self.assertGreaterEqual(body["combined_risk_score"], 0)
        self.assertTrue(body["analysis_coverage"])

        behavior = self.client.post(
            "/analyze/behavior",
            json={"failed_login_attempts": 6, "new_device": True},
        )
        self.assertEqual(behavior.status_code, 200)
        self.assertEqual(behavior.json()["classification"], "SUSPICIOUS")

    def test_invalid_media_uploads_are_rejected(self):
        for endpoint in ("/analyze/image", "/analyze/audio", "/analyze/video"):
            response = self.client.post(
                endpoint,
                files={"file": ("payload.txt", b"not media", "text/plain")},
            )
            self.assertEqual(response.status_code, 415, endpoint)


class BehaviorAndMultimodalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_context = TestClient(app, raise_server_exceptions=False)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)

    def test_behavior_rules_reject_no_or_negative_signals_and_bound_scores(self):
        self.assertEqual(self.client.post("/analyze/behavior", json={}).status_code, 422)
        self.assertEqual(
            self.client.post("/analyze/behavior", json={"failed_login_attempts": -1}).status_code,
            422,
        )

        normal = self.client.post(
            "/analyze/behavior",
            json={"failed_login_attempts": 0, "transactions_last_hour": 0, "account_age_days": 8},
        )
        self.assertEqual(normal.status_code, 200)
        self.assertEqual(normal.json()["risk_score"], 0)
        self.assertEqual(normal.json()["indicators"], [])

        boundary = self.client.post(
            "/analyze/behavior",
            json={"failed_login_attempts": 3, "transactions_last_hour": 5},
        )
        self.assertEqual(boundary.status_code, 200)
        self.assertEqual(boundary.json()["risk_score"], 45)
        self.assertIn("Multiple failed login attempts", boundary.json()["indicators"])
        self.assertIn("Elevated transaction velocity", boundary.json()["indicators"])

        suspicious = self.client.post(
            "/analyze/behavior",
            json={
                "failed_login_attempts": 5,
                "transactions_last_hour": 10,
                "transaction_amount": 300,
                "average_transaction_amount": 100,
                "new_device": True,
                "new_location": True,
                "impossible_travel": True,
                "password_reset_recent": True,
                "account_age_days": 0,
            },
        )
        self.assertEqual(suspicious.status_code, 200)
        body = suspicious.json()
        self.assertEqual(body["risk_score"], 100)
        self.assertEqual(body["classification"], "SUSPICIOUS")
        self.assertIn("Repeated failed login attempts", body["indicators"])
        self.assertIn("Impossible-travel signal reported", body["indicators"])
        self.assertIn("manually defined rules", body["notice"])

    def test_multimodal_handles_each_modality_and_unavailable_models_without_safe_fallbacks(self):
        text_only = self.client.post(
            "/analyze/multimodal",
            json={"text": "Urgent: share your OTP immediately."},
        )
        self.assertEqual(text_only.status_code, 200)
        self.assertEqual(text_only.json()["analysis_coverage"], ["text_analysis"])

        url_only = self.client.post(
            "/analyze/multimodal",
            json={"url": "http://secure-login.example.test/verify"},
        )
        self.assertEqual(url_only.status_code, 200)
        self.assertEqual(url_only.json()["analysis_coverage"], ["url_analysis"])

        with mock.patch.object(engine, "url_artifact", None), mock.patch.object(
            engine, "url_model_status", "URL model deliberately unavailable for test."
        ):
            one_missing = self.client.post(
                "/analyze/multimodal",
                json={
                    "text": "Urgent: share your OTP immediately.",
                    "url": "http://secure-login.example.test/verify",
                },
            )
        self.assertEqual(one_missing.status_code, 200)
        body = one_missing.json()
        self.assertEqual(body["analysis_coverage"], ["text_analysis"])
        self.assertEqual(body["unavailable_modalities"][0]["module"], "url_analysis")
        self.assertNotIn("url_analysis", body["analyses"])

        with mock.patch.object(engine, "text_artifact", None), mock.patch.object(
            engine, "url_artifact", None
        ):
            both_missing = self.client.post(
                "/analyze/multimodal",
                json={"text": "Urgent: share your OTP immediately.", "url": "http://secure-login.example.test/verify"},
            )
        self.assertEqual(both_missing.status_code, 503)
        self.assertEqual(len(both_missing.json()["detail"]["unavailable_modalities"]), 2)


class MediaEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_context = TestClient(app, raise_server_exceptions=False)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)

    def post_file(self, endpoint, name, content, media_type):
        return self.client.post(endpoint, files={"file": (name, content, media_type)})

    def test_media_rejects_mismatched_extensions_and_explicit_mime_types(self):
        cases = (
            ("/analyze/image", "evidence.png", "text/plain"),
            ("/analyze/audio", "recording.wav", "text/plain"),
            ("/analyze/video", "clip.mp4", "text/plain"),
            ("/analyze/image", "evidence.txt", "image/png"),
            ("/analyze/audio", "recording.txt", "audio/wav"),
            ("/analyze/video", "clip.txt", "video/mp4"),
        )
        for endpoint, name, media_type in cases:
            response = self.post_file(endpoint, name, b"not media", media_type)
            self.assertEqual(response.status_code, 415, f"{endpoint}: {name}, {media_type}")

    def test_media_rejects_empty_and_corrupt_uploads_without_server_errors(self):
        for endpoint, name, media_type in (
            ("/analyze/image", "empty.png", "image/png"),
            ("/analyze/audio", "empty.wav", "audio/wav"),
            ("/analyze/video", "empty.mp4", "video/mp4"),
        ):
            response = self.post_file(endpoint, name, b"", media_type)
            self.assertEqual(response.status_code, 400, endpoint)

        image = self.post_file("/analyze/image", "corrupt.png", b"not an image", "image/png")
        self.assertEqual(image.status_code, 422)

        with mock.patch.object(engine, "audio_model", FakeSpeechModel(error=ValueError("bad audio"))) as fake:
            audio = self.post_file("/analyze/audio", "corrupt.wav", b"not a wav", "audio/wav")
        self.assertEqual(audio.status_code, 422)
        self.assertFalse(os.path.exists(fake.path))

        video = self.post_file("/analyze/video", "corrupt.mp4", b"not a video", "video/mp4")
        self.assertEqual(video.status_code, 422)

    def test_media_size_limits_are_enforced_at_each_route(self):
        cases = (
            ("/analyze/image", "too-large.png", "image/png", "MAX_IMAGE_UPLOAD_BYTES"),
            ("/analyze/audio", "too-large.wav", "audio/wav", "MAX_AUDIO_UPLOAD_BYTES"),
            ("/analyze/video", "too-large.mp4", "video/mp4", "MAX_VIDEO_UPLOAD_BYTES"),
        )
        for endpoint, name, media_type, attribute in cases:
            with mock.patch.object(engine, attribute, 3):
                response = self.post_file(endpoint, name, b"1234", media_type)
            self.assertEqual(response.status_code, 413, endpoint)

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is not installed")
    def test_image_valid_upload_and_missing_tesseract_response(self):
        valid = self.post_file("/analyze/image", "message.png", png_bytes(), "image/png")
        self.assertEqual(valid.status_code, 200, valid.text)
        self.assertEqual(valid.json()["module"], "image_analysis")

        with mock.patch("pytesseract.get_tesseract_version", side_effect=OSError("missing")):
            unavailable = self.post_file("/analyze/image", "message.png", png_bytes(), "image/png")
        self.assertEqual(unavailable.status_code, 503)
        self.assertIn("Tesseract", unavailable.json()["detail"])

    def test_audio_valid_upload_reports_missing_speech_model_and_cleans_temp_file(self):
        # Model availability is environment-dependent, so force the public
        # unavailable path rather than assuming whether a local Whisper cache exists.
        with mock.patch.object(
            engine,
            "get_offline_speech_model",
            side_effect=engine.HTTPException(status_code=503, detail="Offline speech model is unavailable for test."),
        ):
            unavailable = self.post_file("/analyze/audio", "silence.wav", wav_bytes(), "audio/wav")
        self.assertEqual(unavailable.status_code, 503)
        self.assertIn("speech", unavailable.json()["detail"].lower())

        fake = FakeSpeechModel()
        with mock.patch.object(engine, "audio_model", fake):
            valid = self.post_file("/analyze/audio", "speech.wav", wav_bytes(), "audio/wav")
        self.assertEqual(valid.status_code, 200, valid.text)
        self.assertEqual(valid.json()["module"], "audio_analysis")
        self.assertFalse(os.path.exists(fake.path))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe") and shutil.which("tesseract"), "FFmpeg, FFprobe, or Tesseract is not installed")
    def test_video_valid_upload_missing_ffmpeg_and_workspace_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image_path = root / "frame.png"
            video_path = root / "fixture.mp4"
            image_path.write_bytes(png_bytes("URGENT SHARE YOUR OTP"))
            subprocess.run(
                [
                    shutil.which("ffmpeg"), "-v", "error", "-loop", "1", "-i", str(image_path),
                    "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", str(video_path),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            video_bytes = video_path.read_bytes()
            workspace = root / "video-workspace"
            with mock.patch.object(engine.tempfile, "mkdtemp", return_value=str(workspace)):
                valid = self.post_file("/analyze/video", "fixture.mp4", video_bytes, "video/mp4")
            self.assertEqual(valid.status_code, 200, valid.text)
            self.assertEqual(valid.json()["module"], "video_analysis")
            self.assertFalse(workspace.exists())

        with mock.patch.object(engine.shutil, "which", return_value=None):
            unavailable = self.post_file("/analyze/video", "fixture.mp4", b"validity is not reached", "video/mp4")
        self.assertEqual(unavailable.status_code, 503)
        self.assertIn("FFmpeg", unavailable.json()["detail"])


if __name__ == "__main__":
    unittest.main()
