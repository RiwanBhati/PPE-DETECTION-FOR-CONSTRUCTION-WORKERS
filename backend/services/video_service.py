import os
import shutil
import uuid
from fastapi import UploadFile
from backend.database import clear_db
from backend.ai_engine.pipeline import (
    stream_inference,
    abort_inference,
    pause_inference,
    resume_inference,
    inference_done_event,
)

UPLOAD_DIR = "backend/data/raw" #holds the raw uploads folder path
PROCESSED_DIR = "backend/data/processed" #holds the processed outputs folder path

def clear_uploads():
    """Deletes all files in the raw and processed directories."""
    for directory in [UPLOAD_DIR, PROCESSED_DIR]:
        if os.path.exists(directory):
            for filename in os.listdir(directory):
                file_path = os.path.join(directory, filename)
                try:
                    if os.path.isfile(file_path) or os.path.islink(file_path):
                        os.unlink(file_path)
                    elif os.path.isdir(file_path):
                        shutil.rmtree(file_path)
                    print(f"🗑️ Deleted upload file: {file_path}")
                except Exception as e:
                    print(f"⚠️ Failed to delete upload file {file_path}: {e}")

def save_uploaded_video(file: UploadFile) -> str:
    """Saves the uploaded file to UPLOAD_DIR with a unique filename prefix, returning the unique filename."""
    unique_id = uuid.uuid4().hex[:8] #generates random 8 character string
    unique_filename = f"{unique_id}_{file.filename}"
    file_path = os.path.join(UPLOAD_DIR, unique_filename)
    
    with open(file_path, "wb") as buffer: #Opens file in write binary mode
        shutil.copyfileobj(file.file, buffer) #copies
        
    return unique_filename

def get_video_stream(filename: str):
    """Obtains the inference streaming generator for the given filename."""
    video_path = os.path.join(UPLOAD_DIR, filename)
    return stream_inference(video_path)

def pause_video_engine():
    """Pauses the AI video processing engine."""
    pause_inference()

def resume_video_engine():
    """Resumes the AI video processing engine."""
    resume_inference()

def reset_video_engine_sync():
    """Signals to resume/abort inference and clears tables in DB."""
    # Unblock the inference thread if it was paused so it can detect the abort flag
    resume_inference()
    abort_inference()
    
    # Wait for the inference generator thread to exit and release file handles
    inference_done_event.wait(timeout=5.0)
    clear_db()

def clear_uploads_delayed():
    """Waits for the browser to reload and drop file connections, then empties upload folders."""
    import time
    time.sleep(1.0)  # Wait 1.0 second for client reloads to complete
    clear_uploads()

def abort_video_engine():
    """Signals to resume/abort inference without clearing database tables or uploading files."""
    # Unblock the inference thread if it was paused so it can detect the abort flag
    resume_inference()
    abort_inference()
    
    # Wait for the inference generator thread to exit and release file handles
    inference_done_event.wait(timeout=5.0)
