from ultralytics import YOLO

model = YOLO("backend/assets/models/best_fine_tuned.pt")

CLASSES = {0: 'helmet', 1: 'no helmet', 2: 'vest', 3: 'no vest', 4: 'person'}

def get_yolo_tracker_stream(video_path: str):
    """Runs YOLO tracking and yields raw model outputs."""
    return model.track(
        source=video_path,
        persist=True,
        tracker="backend/ai_engine/custom_bytetrack.yaml",
        stream=True,
        classes=[0, 1, 2, 3, 4],
        iou=0.45
    )