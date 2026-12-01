
import os
import shutil
import subprocess
import tempfile

from PIL import Image
from deepfake.detector import detect_image


def detect_video(video_path: str):
    """Sample video frames and analyse each with the image detector."""

    ffmpeg = shutil.which("ffmpeg")

    if not ffmpeg:
        raise RuntimeError("FFmpeg is not installed or not in PATH.")

    if not os.path.isfile(video_path):
        raise FileNotFoundError("Video file not found.")

    with tempfile.TemporaryDirectory() as temp_dir:
        output_pattern = os.path.join(temp_dir, "frame_%03d.jpg")

        command = [
            ffmpeg,
            "-v", "error",
            "-i", video_path,
            "-vf", "fps=1/5,scale=1280:-1",
            "-frames:v", "12",
            "-q:v", "2",
            output_pattern
        ]

        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True
        )

        frame_files = sorted(
            os.path.join(temp_dir, name)
            for name in os.listdir(temp_dir)
            if name.endswith(".jpg")
        )

        if not frame_files:
            raise ValueError("No frames could be extracted from the video.")

        results = []

        for index, frame_path in enumerate(frame_files):
            with Image.open(frame_path) as frame:
                result = detect_image(frame.copy())

            results.append({
                "frame": index + 1,
                "assessment": result["assessment"],
                "fake_score": result["fake_score"],
                "real_score": result["real_score"],
                "confidence": result["confidence"]
            })

    average_fake = sum(
        item["fake_score"] for item in results
    ) / len(results)

    suspicious_frames = sum(
        item["assessment"] == "POTENTIALLY_AI_GENERATED"
        for item in results
    )

    inconclusive_frames = sum(
        item["assessment"] == "INCONCLUSIVE"
        for item in results
    )

    if average_fake >= 70 and suspicious_frames >= 2:
        assessment = "POTENTIALLY_AI_GENERATED"
    elif average_fake < 30 and inconclusive_frames == 0:
        assessment = "LIKELY_AUTHENTIC"
    else:
        assessment = "INCONCLUSIVE"

    return {
        "assessment": assessment,
        "average_fake_score": round(average_fake, 2),
        "frames_analysed": len(results),
        "suspicious_frames": suspicious_frames,
        "inconclusive_frames": inconclusive_frames,
        "frame_results": results,
        "notice": (
            "Experimental frame-based AI-generated face image detection. "
            "Only sampled frames are analysed. This does not prove video "
            "authenticity or reliably detect face swaps, temporal "
            "manipulation, lip-sync changes or all deepfakes."
        )
    }
