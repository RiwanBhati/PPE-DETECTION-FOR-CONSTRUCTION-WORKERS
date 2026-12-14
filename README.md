# PPE Detection for Construction Workers

An end-to-end **Real-Time Personal Protective Equipment (PPE) Detection & Compliance Monitoring System** built with **YOLO11x**, **ByteTrack**, **FastAPI**, **MySQL**, and an interactive **Chart.js** web dashboard.

Instead of relying on flat frame-level "blind counting" (counting helmets and workers independently), this system tracks individual construction workers across frames, geometrically associates PPE items with specific worker bounding boxes, filters transient false positives using temporal thresholds, and persists worker-level compliance states and safety violations into a normalized MySQL database.

---

## Key Features

- **5-Class Real-Time Detection (`YOLO11x`):** Fine-tuned via transfer learning for 150 epochs to detect `Hardhat`, `NO-Hardhat`, `Safety Vest`, `NO-Safety Vest`, and `Worker` (`person`) with NMS IoU filtering (`0.45`).
- **Worker-Level Multi-Object Tracking (`ByteTrack`):** Configured with a 90-frame track buffer (`custom_bytetrack.yaml`) to maintain consistent worker identities across partial occlusions.
- **ID Stabilization & Occlusion Re-association:**
  - **3-Frame Stabilization Filter:** Suppresses ghost/transient detections by assigning sequential IDs (`W#1`, `W#2`, ...) only after a person track persists for at least 3 frames.
  - **Lost-Track Re-association:** Re-links reappearing workers within 120 frames and 20% frame width to prevent duplicate worker IDs after temporary occlusions.
- **Geometric Spatial Association:** Uses bounding-box intersection (`is_overlapping`) to bind detected helmets and vests directly to individual tracked workers—ignoring unattended gear in the background.
- **15-Frame Temporal Violation Threshold:** Requires 15 consecutive violation frames before logging an infraction to `incident_logs`, eliminating single-frame flicker false alarms.
- **Asynchronous FastAPI Backend & MJPEG Stream:** Streams annotated frames over `multipart/x-mixed-replace` MJPEG while supporting live **Pause**, **Resume**, **Abort**, and **Stop & Reset** controls, followed by H.264 (`avc1`) processed video playback.
- **Normalized MySQL Schema & CSV Reporting:** Separates worker status snapshots (`detections`) from safety infractions (`incident_logs`) via foreign-key constraints and supports one-click CSV violation report exports.
- **Interactive Analytics Dashboard:** Live compliance rate KPI, total violation counter, Workforce Status doughnut chart, Detection Distribution bar chart, Violation Risk Profile doughnut chart, and real-time incident history table.

---

## System Architecture & Workflow Diagrams

### End-to-End System Architecture

<p align="center">
  <img src="DOCUMENTS/FLOWCHARTS/FULL%20SYSTEM%20ARCHITECTURE%20FLOW.png" alt="Full System Architecture Flow" width="750" />
</p>

### High-Level Project & Dashboard Workflows

| Project Overview Flow | Dashboard User Flow |
| :---: | :---: |
| <img src="DOCUMENTS/FLOWCHARTS/BASIC%20FLOW%20OF%20PROJECT.jpg" alt="Basic Flow of Project" width="380" /> | <img src="DOCUMENTS/FLOWCHARTS/DASHBOARD%20FLOW.jpg" alt="Dashboard Flow" width="380" /> |

### AI Inference & Safety Processing Pipelines

| YOLO + ByteTrack Inference Flow | Safety Processing & 15-Frame Decision Tree |
| :---: | :---: |
| <img src="DOCUMENTS/FLOWCHARTS/YOLO%20MODEL%20DETECTION%20FLOW.png" alt="YOLO Model Detection Flow" width="400" /> | <img src="DOCUMENTS/FLOWCHARTS/SAFETY%20PROCCESSING%20PIPELINE%20FLOW.png" alt="Safety Processing Pipeline Flow" width="400" /> |

---

## Model Training & Evaluation (`YOLO11x`)

The final **YOLO11x** model was fine-tuned on a consolidated construction-safety dataset (sourced from Kaggle and Roboflow, normalized and split 80/10/10) for 150 epochs (`imgsz=640`, `batch=16`, `AdamW`, `lr0=0.001`, `lrf=0.01`, `cos_lr=True`, `weight_decay=0.0005`).

### Validation Summary

| Class | Images | Instances | Precision | Recall | mAP@50 | mAP@50-95 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **All (7 trained classes)** | 726 | 6,530 | 0.839 | 0.786 | 0.822 | 0.521 |
| `person` | 466 | 1,236 | 0.902 | 0.888 | 0.927 | 0.717 |
| `vest` | 442 | 1,192 | 0.875 | 0.899 | 0.917 | 0.616 |
| `helmet` | 515 | 1,567 | 0.893 | 0.885 | 0.915 | 0.612 |
| `no vest` | 277 | 684 | 0.848 | 0.833 | 0.866 | 0.510 |
| `no helmet` | 189 | 449 | 0.869 | 0.808 | 0.851 | 0.494 |

> **Note:** `gloves` (`0.623` mAP@50) and `no gloves` (`0.657` mAP@50) were evaluated during training but excluded from runtime inference (`classes=[0, 1, 2, 3, 4]`) to maintain high reliability on distant surveillance footage. Full epoch-by-epoch training logs are available in [results.csv](DOCUMENTS/PPE_FINE_TUNE_RESULTS/results.csv).

### Training Curves

![YOLO11x Training and Validation Results](DOCUMENTS/PPE_FINE_TUNE_RESULTS/results.png)

### Evaluation Curves & Confusion Matrix

| Precision-Recall Curve (`0.822 mAP@0.5`) | F1-Confidence Curve (`0.81` at `0.315`) |
| :---: | :---: |
| <img src="DOCUMENTS/PPE_FINE_TUNE_RESULTS/BoxPR_curve.png" alt="Precision-Recall Curve" width="420" /> | <img src="DOCUMENTS/PPE_FINE_TUNE_RESULTS/BoxF1_curve.png" alt="F1-Confidence Curve" width="420" /> |

| Precision-Confidence Curve | Recall-Confidence Curve |
| :---: | :---: |
| <img src="DOCUMENTS/PPE_FINE_TUNE_RESULTS/BoxP_curve.png" alt="Precision-Confidence Curve" width="420" /> | <img src="DOCUMENTS/PPE_FINE_TUNE_RESULTS/BoxR_curve.png" alt="Recall-Confidence Curve" width="420" /> |

| Normalized Confusion Matrix | Raw Confusion Matrix |
| :---: | :---: |
| <img src="DOCUMENTS/PPE_FINE_TUNE_RESULTS/confusion_matrix_normalized.png" alt="Normalized Confusion Matrix" width="420" /> | <img src="DOCUMENTS/PPE_FINE_TUNE_RESULTS/confusion_matrix.png" alt="Confusion Matrix" width="420" /> |

---

## Database Schema

<p align="center">
  <img src="DOCUMENTS/FLOWCHARTS/DATABASE%20SCHEMA.png" alt="MySQL Relational Database Schema" width="650" />
</p>

- **`detections`**: Stores one row per tracked `(video_name, worker_id)` with `has_helmet`, `has_vest`, `is_safe`, `avg_confidence`, `is_complete`, and `timestamp`.
- **`incident_logs`**: Stores confirmed PPE infractions (`violation_type`, `confidence`, video `timestamp`) linked to `detections(id)` via `detection_id` (`ON DELETE CASCADE`).

---

## Project Structure

```text
FINAL PPE PROJECT/
├── backend/
│   ├── ai_engine/
│   │   ├── custom_bytetrack.yaml   # ByteTrack thresholds & 90-frame occlusion buffer
│   │   ├── inference.py            # YOLO11x model loading & tracker stream
│   │   ├── pipeline.py             # ID stabilization, re-association, MJPEG & MP4 writer
│   │   └── safety_rules.py         # Bounding-box overlap & 15-frame violation logic
│   ├── api/
│   │   ├── endpoints/
│   │   │   ├── stats.py            # /get-stats and /export-csv endpoints
│   │   │   └── video.py            # /upload-video, /video-feed, pause/resume/abort/reset
│   │   └── router.py               # FastAPI router registration
│   ├── assets/
│   │   └── models/
│   │       └── best_fine_tuned.pt  # Fine-tuned YOLO11x weights (tracked via Git LFS)
│   ├── data/
│   │   ├── raw/                    # Uploaded input videos
│   │   └── processed/              # Annotated H.264 output videos
│   ├── services/
│   │   ├── stats_service.py        # Compliance calculation & CSV stream generation
│   │   └── video_service.py        # File ingestion, cleanup & engine state helpers
│   ├── database.py                 # MySQL initialization, logging & aggregation queries
│   └── main.py                     # FastAPI entry point & static file mounting
├── DOCUMENTS/
│   ├── FLOWCHARTS/                 # System architecture, pipeline & DB schema diagrams
│   ├── PPE_FINE_TUNE_RESULTS/      # YOLO11x training curves, confusion matrices & results.csv
│   └── Riwan Internship Documentation.pdf  # Full technical internship report
├── frontend/
│   ├── index.html                  # Dashboard UI layout
│   ├── script.js                   # Upload, MJPEG stream, Chart.js & polling logic
│   ├── style.css                   # Dark-mode responsive dashboard styling
│   └── favicon.ico
├── .env.example                    # Environment variable template for MySQL credentials
├── .gitattributes                  # Git LFS tracking for *.pt model weights
├── .gitignore
├── openh264-2.5.0-win64.dll        # Windows H.264 codec library for OpenCV VideoWriter
└── requirements.txt
```

---

## Getting Started

### Prerequisites

- **Python 3.10+**
- **MySQL Server** running locally
- **Git LFS** (required to pull `backend/assets/models/best_fine_tuned.pt`, ~109 MB)

### Installation

1. **Clone the repository (with Git LFS):**
   ```bash
   git lfs install
   git clone https://github.com/RiwanBhati/PPE-DETECTION-FOR-CONSTRUCTION-WORKERS.git
   cd PPE-DETECTION-FOR-CONSTRUCTION-WORKERS
   ```
   *(If you cloned without LFS already initialized, run `git lfs pull` inside the repository.)*

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   # Windows (PowerShell)
   .\venv\Scripts\Activate.ps1
   # Linux / macOS
   source venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables:**
   Copy `.env.example` to `.env` and update your MySQL credentials:
   ```bash
   cp .env.example .env
   ```
   ```env
   DB_USER=root
   DB_PASS=your_mysql_password
   DB_NAME=ppe_database
   ```

5. **Run the application:**
   ```bash
   uvicorn backend.main:app --reload
   ```
   On startup, the backend automatically creates the MySQL database (if missing) and initializes the `detections` and `incident_logs` tables.

6. **Open the dashboard:**
   Navigate to `http://127.0.0.1:8000` in your browser, upload a construction site video (`.mp4`, `.avi`, `.mov`), and monitor detections in real time.

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/upload-video` | Uploads a video file to `backend/data/raw/` and returns a unique filename |
| `GET` | `/video-feed?filename=...` | Streams live annotated MJPEG frames (`multipart/x-mixed-replace`) |
| `POST` | `/pause-engine` | Pauses the active inference loop |
| `POST` | `/resume-engine` | Resumes a paused inference loop |
| `POST` | `/abort-engine` | Stops inference while preserving current database logs and files |
| `POST` | `/reset-engine` | Stops inference, truncates MySQL tables, and schedules file cleanup |
| `GET` | `/get-stats?filename=...` | Returns worker counts, compliance %, violation breakdown, and incident logs |
| `GET` | `/export-csv?filename=...` | Downloads a CSV report of logged violations |

---

## Future Scope

- **Live RTSP / CCTV Ingestion:** Support continuous 24/7 IP camera feeds alongside uploaded video clips.
- **Automated Alerting:** Trigger real-time Email, SMS, or WhatsApp notifications to site safety officers upon violation detection.
- **Edge Deployment & Low-Light Robustness:** Optimize weights for edge devices and expand training data with night-time/infrared footage and additional PPE classes (e.g., safety harnesses, goggles).

---

## Documentation

For the full technical walkthrough—including theoretical foundations, dataset preparation, iterative training experiments (`YOLOv8m` → `YOLO11l` → `YOLO11x`), system architecture, and evaluation screenshots—see the [Internship Documentation Report (PDF)](DOCUMENTS/Riwan%20Internship%20Documentation.pdf).

---

## Acknowledgements

Developed by **Riwan Bhati** (B.Tech CSE, BML Munjal University) as part of **Practice School-II (PS-II)** in the AI & ML Department at **CCS Computers Pvt. Ltd.**

- **Faculty Mentor:** Dr. Isha Ganguli (Assistant Professor – II, School of Engineering & Technology, BMU)
- **Industry Mentors:** Mr. Rajesh Gorakhanath Thoke (Solution Architect Deep Learning) & Mr. Ishan Pandey
