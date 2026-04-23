"""
detection.py
Core YOLO-based object detection for VisionQC.
Fixes applied:
  - GPU/CPU auto-fallback
  - Thread-safe state with locks
  - Improved fill/seal heuristics
  - Canvas bounding-box drawing with PASS/FAIL labels
"""

from ultralytics import YOLO
import cv2
import numpy as np
from datetime import datetime
from pathlib import Path
import threading
import torch

# ── Model & Config ──────────────────────────────────────────────────────────
# Hotfix for PyTorch 2.6 security changes.
# YOLOv8 loading logic is incompatible with PyTorch 2.6's default weights_only=True.
import torch
import functools
# We monkey-patch torch.load to default weights_only=False for the entire process.
torch.load = functools.partial(torch.load, weights_only=False)

model = YOLO('yolov8n.pt')  # swap to 'best.pt' after custom training
TARGET_OBJECTS = ['bottle', 'cup', 'wine glass']
DEVICE = 0 if torch.cuda.is_available() else 'cpu'

# ── Shared State (thread-safe) ───────────────────────────────────────────────
_lock = threading.Lock()
is_detecting = False
total_inspected = 0
total_defects = 0
latest_detections = []

defects_dir = Path("demo_defects")
defects_dir.mkdir(exist_ok=True)


# ── Heuristics ───────────────────────────────────────────────────────────────

def check_fill_level(image: np.ndarray, box) -> tuple[str, float]:
    """
    Splits the bottle ROI into top/bottom halves.
    A large brightness difference = liquid visible = OK.
    """
    x1, y1, x2, y2 = map(int, box.xyxy[0])
    roi = image[y1:y2, x1:x2]
    if roi.size == 0:
        return "UNKNOWN", 0.0
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    h = gray.shape[0]
    top_mean = float(np.mean(gray[:h // 2]))
    bot_mean = float(np.mean(gray[h // 2:]))
    diff = abs(top_mean - bot_mean)
    fill_pct = round(min(100.0, diff * 2), 2)
    status = "FILL OK" if fill_pct > 20 else "UNDERFILLED"
    return status, fill_pct


def check_seal(image: np.ndarray, box) -> str:
    """
    Looks for edge density in the top 20 % of the bounding box.
    High edge count = cap/seal present.
    """
    x1, y1, x2, y2 = map(int, box.xyxy[0])
    cap_h = max(1, (y2 - y1) // 5)
    top = image[y1: y1 + cap_h, x1:x2]
    if top.size == 0:
        return "UNKNOWN"
    edges = cv2.Canny(cv2.cvtColor(top, cv2.COLOR_BGR2GRAY), 50, 150)
    density = np.count_nonzero(edges) / max(1, edges.size)
    return "SEAL OK" if density > 0.05 else "NO SEAL"


# ── Main Frame Processor ─────────────────────────────────────────────────────

def process_frame(frame: np.ndarray):
    """
    Runs YOLO on a BGR frame.
    Returns (annotated_frame, list_of_detection_dicts).
    Thread-safe update of module globals.
    """
    global total_inspected, total_defects, latest_detections

    results = model(frame, verbose=False, device=DEVICE)
    annotated = frame.copy()
    detections = []

    for box in results[0].boxes:
        label = model.names[int(box.cls)]
        confidence = round(float(box.conf), 3)

        if label not in TARGET_OBJECTS or confidence < 0.45:
            continue

        fill_status, fill_pct = check_fill_level(frame, box)
        seal_status = check_seal(frame, box)
        passed = (fill_status == "FILL OK") and (seal_status == "SEAL OK")

        with _lock:
            total_inspected += 1
            if not passed:
                total_defects += 1

        # ── Draw box ──
        x1, y1, x2, y2 = map(int, box.xyxy[0])
        color = (0, 220, 80) if passed else (0, 50, 255)
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 3)

        # Label background
        label_h = 70
        overlay = annotated.copy()
        cv2.rectangle(overlay, (x1, max(0, y1 - label_h)), (x2, y1), color, -1)
        cv2.addWeighted(overlay, 0.75, annotated, 0.25, 0, annotated)

        cv2.putText(annotated, f"{label.upper()}  {confidence:.0%}",
                    (x1 + 6, max(12, y1 - 50)),
                    cv2.FONT_HERSHEY_DUPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(annotated, fill_status,
                    (x1 + 6, max(12, y1 - 32)),
                    cv2.FONT_HERSHEY_DUPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(annotated, f"{seal_status}   {'✓ PASS' if passed else '✗ FAIL'}",
                    (x1 + 6, max(12, y1 - 14)),
                    cv2.FONT_HERSHEY_DUPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)

        detection = {
            "timestamp": datetime.now().isoformat(),
            "object_type": label,
            "confidence": confidence,
            "fill_status": fill_status,
            "fill_percentage": fill_pct,
            "seal_status": seal_status,
            "overall_status": "PASS" if passed else "FAIL",
        }
        detections.append(detection)

    # ── Stats banner ──
    with _lock:
        inspected = total_inspected
        defects = total_defects
    rate = (defects / inspected * 100) if inspected > 0 else 0.0
    cv2.rectangle(annotated, (0, 0), (460, 44), (0, 0, 0), -1)
    cv2.putText(annotated,
                f"  Inspected: {inspected}  |  Defects: {defects}  |  Rate: {rate:.1f}%",
                (6, 29), cv2.FONT_HERSHEY_DUPLEX, 0.6, (0, 230, 230), 2, cv2.LINE_AA)

    with _lock:
        latest_detections = detections

    return annotated, detections
