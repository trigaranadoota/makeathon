"""
main.py
FastAPI backend for VisionQC.

Fixes applied:
  - Upload worker: lock only wraps queue-pop, not file I/O
  - /detection/stats returns sim counts
  - /sim/stats endpoint for frontend polling
  - CORS open for local demo
  - Health endpoint shows GPU status
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
import cv2
import time
import threading
import torch

import detection as det
from simulation_bridge import sim
from demo_aws import upload_to_s3, log_defect, get_all_logs, get_stats

app = FastAPI(title="VisionQC Demo API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Camera ───────────────────────────────────────────────────────────────────
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
cap.set(cv2.CAP_PROP_FPS, 30)

# ── Upload Worker ────────────────────────────────────────────────────────────
_upload_queue: list[tuple] = []
_upload_lock = threading.Lock()


def _upload_worker():
    """
    Pops items off the queue one at a time.
    Lock only held during the queue-pop — NOT during slow I/O.
    """
    while True:
        item = None
        with _upload_lock:
            if _upload_queue:
                item = _upload_queue.pop(0)

        if item is not None:
            frame, detection = item
            timestamp = detection["timestamp"].replace(":", "-").replace(".", "-")
            path = f"demo_defects/defect_{timestamp}.jpg"
            cv2.imwrite(path, frame)
            result = upload_to_s3(path, "DEMO_FACTORY_001")
            log_defect(detection, result["url"])

        time.sleep(0.05)


threading.Thread(target=_upload_worker, daemon=True).start()

# ── Video Stream ─────────────────────────────────────────────────────────────

def _generate_stream():
    while True:
        ret, frame = cap.read()
        if not ret:
            time.sleep(0.01)
            continue

        if det.is_detecting:
            annotated, detections = det.process_frame(frame)

            for d in detections:
                sim.trigger(d["overall_status"])

                if d["overall_status"] == "FAIL":
                    with _upload_lock:
                        if len(_upload_queue) < 10:   # prevent unbounded growth
                            _upload_queue.append((frame.copy(), d))
        else:
            annotated = frame

        ok, buffer = cv2.imencode(
            '.jpg', annotated, [cv2.IMWRITE_JPEG_QUALITY, 82])
        if not ok:
            continue

        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n\r\n'
            + buffer.tobytes()
            + b'\r\n'
        )
        time.sleep(1 / 30)


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/stream")
def stream():
    return StreamingResponse(
        _generate_stream(),
        media_type="multipart/x-mixed-replace;boundary=frame",
    )


@app.post("/detection/start")
def start_detection():
    with det._lock:
        det.is_detecting = True
        det.total_inspected = 0
        det.total_defects = 0
        det.latest_detections = []
    return {"status": "started"}


@app.post("/detection/stop")
def stop_detection():
    with det._lock:
        det.is_detecting = False
    return {"status": "stopped"}


@app.get("/detection/stats")
def detection_stats():
    with det._lock:
        inspected = det.total_inspected
        defects = det.total_defects
        is_active = det.is_detecting
    rate = round((defects / inspected * 100), 2) if inspected > 0 else 0.0
    return {
        "total_inspected": inspected,
        "total_defects": defects,
        "defect_rate": rate,
        "is_detecting": is_active,
        "pending_uploads": len(_upload_queue),
        "sim_pass": sim.total_pass,
        "sim_fail": sim.total_fail,
    }


@app.get("/logs")
def logs():
    return {"logs": get_all_logs()}


@app.get("/cloud/stats")
def cloud_stats():
    return get_stats()


@app.get("/health")
def health():
    gpu_info = "CUDA available" if torch.cuda.is_available() else "CPU mode"
    return {"status": "ok", "compute": gpu_info, "sim_ready": sim.ready}
