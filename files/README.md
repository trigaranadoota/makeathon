# VisionQC — Industrial Quality Control Demo

VisionQC is a prototype for an automated industrial inspection system using Computer Vision and Robotics simulation.

## Features
- **Real-time Detection**: Uses YOLOv8 to detect fill levels and seal integrity on bottles.
- **3D Digital Twin**: A PyBullet simulation that mirrors the physical inspection process.
- **Simulated Cloud Integration**: Demonstrates image uploads and logging (works offline).
- **Dashboard**: Web-based control panel for monitoring stats and live streams.

## Prerequisites
- **Python 3.10** (Recommended)
- **Webcam** (Connected to the device for detection)

## Setup & Launch (Windows)

1. **Clone the repository**:
   ```bash
   git clone <your-repo-url>
   cd VisionQC
   ```

2. **Launch the Demo**:
   Simply double-click `launch_demo.bat`. This will:
   - Install all required dependencies (`fastapi`, `ultralytics`, `pybullet`, etc.).
   - Start the Backend API (Port 8000).
   - Start the 3D Simulation window.
   - Serve the Frontend Dashboard (Port 3000).
   - Open your browser to the Dashboard.

## Manual Launch (If .bat fails)

1. **Install Dependencies**:
   ```bash
   pip install -r backend/requirements.txt
   ```

2. **Start Backend**:
   ```bash
   cd backend
   python -m uvicorn main:app --host 0.0.0.0 --port 8000
   ```

3. **Start Frontend**:
   ```bash
   cd frontend
   python -m http.server 3000
   ```

## Folder Structure
- `/backend`: FastAPI logic, YOLO detection, and PyBullet simulation bridge.
- `/frontend`: HTML/CSS Dashboard.
- `/files`: Project assets and model weights.

## Judges' Demo Tips
- The simulation runs in a separate window; keep it visible alongside the dashboard.
- If no camera is present, the simulation will run in "IDLE" mode showing passing/failing bottles automatically.
- Click **"Start Inspection"** on the dashboard to begin real-time camera processing.
