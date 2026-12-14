from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from backend.services.stats_service import get_formatted_stats, generate_violations_csv_stream

router = APIRouter()

@router.get("/get-stats")
def get_stats(filename: str = None):
    return get_formatted_stats(filename)

@router.get("/export-csv")
def export_csv(filename: str = None):
    output = generate_violations_csv_stream(filename)
    return StreamingResponse(
        output,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=ppe_violations_report.csv"}
    )



 