import mysql.connector
import os
from dotenv import load_dotenv

# Load credentials from the hidden .env file
load_dotenv()

def get_db_connection(): #This creates a connection to mySQL database,uses .env file data
    return mysql.connector.connect(
        host="localhost",
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASS"),
        database=os.getenv("DB_NAME")
    )

def init_db(): #Used to initialize the database, basically creating tables when the server starts
    try:
        # This conn connects to MySQL host to create database if it does not exists
        conn = mysql.connector.connect(
            host="localhost",
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASS")
        )
        cursor = conn.cursor() #cursor is used to execute the sql commands
        db_name = os.getenv("DB_NAME")
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_name}") 
        cursor.close() #This cleans up the database resources
        conn.close()
        
        # Reconnecting as database now exists
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # TABLE 1: Worker Detections (Each row represents a specific worker in a video session)
        create_detections_table = """
        CREATE TABLE IF NOT EXISTS detections (
            id INT AUTO_INCREMENT PRIMARY KEY,
            video_name VARCHAR(255),
            worker_id INT,
            has_helmet INT DEFAULT 1,
            has_vest INT DEFAULT 1,
            is_safe INT DEFAULT 1,
            avg_confidence FLOAT DEFAULT 0.0,
            is_complete INT DEFAULT 0,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
        cursor.execute(create_detections_table)
        
        # TABLE 2: Incident Logs (Linked to detections via Foreign Key)
        create_incident_logs_table = """
        CREATE TABLE IF NOT EXISTS incident_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            detection_id INT,
            violation_type VARCHAR(255),
            confidence FLOAT,
            timestamp VARCHAR(255),
            FOREIGN KEY (detection_id) REFERENCES detections(id) ON DELETE CASCADE
        )
        """
        cursor.execute(create_incident_logs_table)
        
        conn.commit()
        cursor.close()
        conn.close()
        print(" MySQL Database connected! 'detections' and 'incident_logs' tables are ready.")
        
    except mysql.connector.Error as err: #could be any error like wrong pass, username,synatx error
        print(f" Database connection failed: {err}")

def clear_db(): #The reset engine uses this to clear out all the logs in table
    """Truncates detections and incident_logs tables in MySQL."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        # Turn off foreign key checks temporarily to safely truncate linked tables
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
        cursor.execute("TRUNCATE TABLE incident_logs")
        cursor.execute("TRUNCATE TABLE detections")
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
        conn.commit()
        cursor.close()
        conn.close()
        print(" Database tables truncated successfully.")
    except mysql.connector.Error as err:
        print(f" Failed to truncate database: {err}")

def log_incident(detection_id: int, violation_type: str, confidence: float = 0.0, video_timestamp: str = "00:00:00"):
    """Logs a safety infraction for a tracked worker linked to a detection entry."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO incident_logs (detection_id, violation_type, confidence, timestamp) 
            VALUES (%s, %s, %s, %s)
        """, (detection_id, violation_type, confidence, video_timestamp))
        conn.commit()
        cursor.close()
        conn.close()
    except mysql.connector.Error as err:
        print(f" Failed to log incident: {err}")

def log_detection(video_name: str, worker_id: int, has_helmet: int, has_vest: int, is_safe: int, avg_confidence: float, is_complete: int = 0):
    """Logs or updates the safety status of an individual worker in a video session, returning the row ID."""
    inserted_id = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if record already exists for this video_name and worker_id
        cursor.execute("""
            SELECT id FROM detections 
            WHERE video_name = %s AND worker_id = %s
        """, (video_name, worker_id))
        row = cursor.fetchone()
        
        if row:
            inserted_id = row[0]
            cursor.execute("""
                UPDATE detections 
                SET has_helmet = %s, has_vest = %s, is_safe = %s, 
                    avg_confidence = %s, is_complete = %s, timestamp = CURRENT_TIMESTAMP
                WHERE id = %s
            """, (has_helmet, has_vest, is_safe, avg_confidence, is_complete, inserted_id))
        else:
            cursor.execute("""
                INSERT INTO detections (video_name, worker_id, has_helmet, has_vest, is_safe, avg_confidence, is_complete) 
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (video_name, worker_id, has_helmet, has_vest, is_safe, avg_confidence, is_complete))
            inserted_id = cursor.lastrowid
            
        conn.commit()
        cursor.close()
        conn.close()
    except mysql.connector.Error as err:
        print(f" Failed to log detection summary: {err}")
    return inserted_id


def get_latest_stats(filename: str = None):
    """Fetches dynamically aggregated counts, latest incident logs, and violation breakdown from MySQL."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    # Get the target video filename
    if filename:
        target_video = filename
    else:
        cursor.execute("SELECT video_name FROM detections ORDER BY id DESC LIMIT 1")
        row = cursor.fetchone()
        target_video = row['video_name'] if row else None

    stats = None
    if target_video:
        cursor.execute("""
            SELECT 
                %s as video_name,
                COUNT(DISTINCT worker_id) as person_count,
                SUM(has_helmet) as helmet_count,
                SUM(1 - has_helmet) as no_helmet_count,
                SUM(has_vest) as vest_count,
                SUM(1 - has_vest) as no_vest_count,
                SUM(is_safe) as safe_workers,
                SUM(1 - is_safe) as unsafe_workers,
                COALESCE(AVG(avg_confidence), 0.0) as avg_confidence,
                MAX(is_complete) as is_complete
            FROM detections
            WHERE video_name = %s
        """, (target_video, target_video))
        stats = cursor.fetchone()

    if not stats or stats.get("video_name") is None:
        stats = {
            "video_name": target_video,
            "person_count": 0,
            "helmet_count": 0,
            "no_helmet_count": 0,
            "vest_count": 0,
            "no_vest_count": 0,
            "safe_workers": 0,
            "unsafe_workers": 0,
            "avg_confidence": 0.0,
            "is_complete": 0
        }
    else:
        # Convert aggregated Decimal types to integers/floats
        stats["person_count"] = int(stats["person_count"] or 0)
        stats["helmet_count"] = int(stats["helmet_count"] or 0)
        stats["no_helmet_count"] = int(stats["no_helmet_count"] or 0)
        stats["vest_count"] = int(stats["vest_count"] or 0)
        stats["no_vest_count"] = int(stats["no_vest_count"] or 0)
        stats["safe_workers"] = int(stats["safe_workers"] or 0)
        stats["unsafe_workers"] = int(stats["unsafe_workers"] or 0)
        stats["avg_confidence"] = float(stats["avg_confidence"] or 0.0)
        stats["is_complete"] = int(stats["is_complete"] or 0)

    # 2. Get all incidents for the Data Table
    if target_video:
        cursor.execute("""
            SELECT d.worker_id, i.violation_type, i.timestamp as time 
            FROM incident_logs i
            JOIN detections d ON i.detection_id = d.id
            WHERE d.video_name = %s 
            ORDER BY i.id DESC
        """, (target_video,))
        incidents = cursor.fetchall()
    else:
        incidents = []
    
    # 3. Calculate the breakdown for the Radar Chart
    if target_video:
        cursor.execute("""
            SELECT i.violation_type, COUNT(*) as count 
            FROM incident_logs i
            JOIN detections d ON i.detection_id = d.id
            WHERE d.video_name = %s 
            GROUP BY i.violation_type
        """, (target_video,))
        breakdown_raw = cursor.fetchall()
    else:
        breakdown_raw = []
    
    cursor.close()
    conn.close()
    return stats, incidents, breakdown_raw


def get_all_incidents(filename: str = None):
    """Fetches all logged safety incidents in ascending order of timestamp."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    if filename:
        cursor.execute("""
            SELECT i.id, d.worker_id, i.violation_type, i.confidence, i.timestamp, d.video_name 
            FROM incident_logs i
            JOIN detections d ON i.detection_id = d.id
            WHERE d.video_name = %s
            ORDER BY i.timestamp ASC
        """, (filename,))
    else:
        cursor.execute("""
            SELECT i.id, d.worker_id, i.violation_type, i.confidence, i.timestamp, d.video_name 
            FROM incident_logs i
            JOIN detections d ON i.detection_id = d.id
            ORDER BY i.timestamp ASC
        """)
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    return rows


