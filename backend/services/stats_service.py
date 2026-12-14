import io
import csv
from backend.database import get_latest_stats, get_all_incidents

def get_formatted_stats(filename: str = None):
    """Retrieves raw stats data and processes calculations (compliance, breakdown mapping) for client presentation."""
    try:
        stats, incidents, breakdown_raw = get_latest_stats(filename)
        
        # Format the breakdown into a clean dictionary
        breakdown = {item['violation_type']: item['count'] for item in breakdown_raw}
        total_violations = sum(breakdown.values())
        
        # Calculate Compliance
        total_workers = stats.get("safe_workers", 0) + stats.get("unsafe_workers", 0)
        compliance = (stats.get("safe_workers", 0) / total_workers * 100) if total_workers > 0 else 0

        return {
            "counts": stats,
            "incidents": incidents,
            "breakdown": breakdown,
            "total_violations": total_violations,
            "compliance": int(compliance)
        }
    except Exception as err:
        print(f"⚠️ Error formatting stats: {err}")
        return {
            "counts": {
                "person_count": 0,
                "helmet_count": 0,
                "no_helmet_count": 0,
                "vest_count": 0,
                "no_vest_count": 0,
                "safe_workers": 0,
                "unsafe_workers": 0,
                "avg_confidence": 0.0,
                "is_complete": 0
            },
            "incidents": [],
            "breakdown": {},
            "total_violations": 0,
            "compliance": 0
        }

def generate_violations_csv_stream(filename: str = None):
    """Fetches incidents database logs, formats presenting columns, and yields StringIO stream representation."""
    try:
        rows = get_all_incidents(filename)
    except Exception as err:
        print(f"⚠️ Database error in generating export_csv stream: {err}")
        rows = []

    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow(["Incident ID", "Worker ID", "Violation Type", "Confidence (%)", "Timestamp", "Video Source"])
    
    # Write rows
    for row in rows:
        conf_val = row['confidence']
        if conf_val is not None:
            if conf_val <= 1.0:
                conf_pct = f"{int(round(conf_val * 100))}%"
            else:
                conf_pct = f"{int(round(conf_val))}%"
        else:
            conf_pct = "N/A"
            
        writer.writerow([
            row['id'],
            f"W#{row['worker_id']}" if row['worker_id'] else "N/A",
            row['violation_type'],
            conf_pct,
            row['timestamp'] or "N/A",
            row['video_name'] or "N/A"
        ])
        
    output.seek(0)
    return output

