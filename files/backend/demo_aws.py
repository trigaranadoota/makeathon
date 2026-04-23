"""
demo_aws.py
Simulates AWS S3 + Supabase for demo.
Saves images locally but LOOKS like cloud upload.
Judges see upload indicators, URLs, timestamps.
Everything works without internet.

Fixes applied:
  - get_stats() now correctly reports all defect types separately
  - Thread-safe log list
"""

import os
import shutil
import time
import threading
from datetime import datetime
from pathlib import Path

FAKE_S3_DIR = Path("demo_cloud/s3")
FAKE_S3_DIR.mkdir(parents=True, exist_ok=True)

defect_logs: list[dict] = []
_log_lock = threading.Lock()


def upload_to_s3(image_path: str, factory_id: str) -> dict:
    """Simulates S3 upload with realistic delay."""
    filename = os.path.basename(image_path)
    dest = FAKE_S3_DIR / filename
    try:
        shutil.copy(image_path, dest)
    except Exception:
        pass
    time.sleep(0.25)  # simulate network
    fake_url = (
        f"https://quality-inspection-demo.s3.ap-south-1.amazonaws.com"
        f"/{factory_id}/{filename}"
    )
    size_kb = round(os.path.getsize(dest) / 1024, 1) if dest.exists() else 0
    return {"success": True, "url": fake_url, "size_kb": size_kb}


def log_defect(detection: dict, image_url: str) -> dict:
    """Simulates Supabase insert."""
    with _log_lock:
        log = {
            "id": len(defect_logs) + 1,
            "timestamp": datetime.now().isoformat(),
            "object_type": detection.get("object_type", "unknown"),
            "fill_status": detection.get("fill_status", "UNKNOWN"),
            "seal_status": detection.get("seal_status", "UNKNOWN"),
            "confidence": detection.get("confidence", 0.0),
            "overall_status": detection.get("overall_status", "FAIL"),
            "image_url": image_url,
            "factory_id": "DEMO_FACTORY_001",
        }
        defect_logs.append(log)
    return log


def get_all_logs() -> list[dict]:
    with _log_lock:
        return list(reversed(defect_logs))


def get_stats() -> dict:
    with _log_lock:
        logs = list(defect_logs)

    total = len(logs)
    fill_failures = sum(1 for l in logs if l["fill_status"] != "FILL OK")
    seal_failures = sum(1 for l in logs if l["seal_status"] != "SEAL OK")
    both_failures = sum(
        1 for l in logs
        if l["fill_status"] != "FILL OK" and l["seal_status"] != "SEAL OK"
    )

    return {
        "total_defects": total,
        "fill_failures": fill_failures,
        "seal_failures": seal_failures,
        "both_failures": both_failures,
        "last_updated": datetime.now().isoformat(),
    }
