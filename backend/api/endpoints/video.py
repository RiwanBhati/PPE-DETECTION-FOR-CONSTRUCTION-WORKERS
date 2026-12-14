from fastapi import APIRouter, UploadFile, File, BackgroundTasks
from fastapi.responses import StreamingResponse
from backend.services.video_service import (
    save_uploaded_video,
    get_video_stream,
    pause_video_engine,
    resume_video_engine,
    reset_video_engine_sync,
    clear_uploads_delayed,
    abort_video_engine,
)

router = APIRouter()

@router.post("/upload-video")
def upload_video(file: UploadFile = File(...)):
    unique_filename = save_uploaded_video(file)
    #JSON RESPONSE TO BE SEND BACK TO THE BROWSER    
    return {
        "status": "success", 
        "filename": file.filename, 
        "video_path": unique_filename,
        "message": "Video uploaded successfully. Ready for streaming inference."
    }

@router.get("/video-feed")
def video_feed(filename: str):
    return StreamingResponse(
        get_video_stream(filename),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )

@router.post("/reset-engine")
def reset_engine(background_tasks: BackgroundTasks):
    reset_video_engine_sync()
    background_tasks.add_task(clear_uploads_delayed)
    return {"status": "success", "message": "Backend AI Engine stopped, database cleared. File cleanup scheduled."}

@router.post("/pause-engine")
def pause_engine():
    pause_video_engine()
    return {"status": "success", "message": "Inference paused."}

@router.post("/resume-engine")
def resume_engine():
    resume_video_engine()
    return {"status": "success", "message": "Inference resumed."}

@router.post("/abort-engine")
def abort_engine():
    abort_video_engine()
    return {"status": "success", "message": "Inference aborted, database and uploads preserved."}

 