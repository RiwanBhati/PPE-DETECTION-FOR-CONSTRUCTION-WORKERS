import cv2
import os
import time
import threading
from backend.database import log_detection
from backend.ai_engine.safety_rules import check_and_log_violations,is_overlapping
from backend.ai_engine.inference import get_yolo_tracker_stream

COLOR_MAP = {
    0: (0, 255, 0),       # helmet (Hardhat): Bright Green
    1: (0, 0, 255),       # no helmet (NO-Hardhat): Bright Red
    2: (0, 255, 0),       # vest (Safety Vest): Bright Green
    3: (0, 0, 255),       # no vest (NO-Safety Vest): Bright Red
    4: (255, 255, 0)      # person (Worker): Bright Cyan
}

LABEL_MAP = {
    0: 'Hardhat',
    1: 'NO-Hardhat',
    2: 'Safety Vest',
    3: 'NO-Safety Vest',
    4: 'Worker'
}

# Thread-safe event to signal abortion
abort_event = threading.Event()

# Thread-safe event to signal pause
pause_event = threading.Event()
pause_event.set()

# Thread-safe event to signal that inference is completed/idle
inference_done_event = threading.Event()
inference_done_event.set()

def abort_inference():
    abort_event.set()

def pause_inference():
    pause_event.clear()

def resume_inference():
    pause_event.set()


#Made a new stream function that is calculating same thing , but is also streaming on dashboard
def stream_inference(video_path: str):
    global abort_event
    abort_event.clear()
    inference_done_event.clear()
    
    cap = None
    out = None
    results = None
    
    filename = os.path.basename(video_path)
    output_dir = os.path.join("backend", "data", "processed")
    output_path = os.path.join(output_dir, f"processed_{filename}")
    
    try:
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            print(f" Error: Could not open input video {video_path}")
            return
            
        width, height = int(cap.get(3)), int(cap.get(4))
        fps = int(cap.get(5)) or 30 
        
        fourcc = cv2.VideoWriter_fourcc(*'avc1') 
        out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
        
        results = get_yolo_tracker_stream(video_path)
        
        # Tracking arrays 
        person_history = []
        tracker_map = {}
        next_worker_id = 1
        track_frame_counts = {}
        logged_incidents = set() #SET USED BECAUSE FOR 1 WORKER WE ONLY NEED TO LOG SINGLE VIOLATION FOR THAT SPECIFIC PPE ITEM
        violation_counters = {}
        VIOLATION_THRESHOLD = 15 #THRESHOLD FOR VIOLATION LOG LOGIC 

        worker_db_ids = {} # maps worker_id -> db ID
        worker_confidences = {} # maps worker_id -> list of confidences
        
        # Track history for re-associating IDs after occlusion
        lost_tracks = {}      # raw_id -> {"mapped_id": w_id, "last_box": box, "last_frame": frame}
        last_seen_boxes = {}  # raw_id -> box

        for r in results:

            if abort_event.is_set():
                print(" INFERENCE ABORTED BY USER. Shutting down YOLO...")
                break
                
            # Wait here if paused by client
            pause_event.wait()
            
            boxes = r.boxes.xyxy.cpu().numpy() if r.boxes else []
            classes = r.boxes.cls.cpu().numpy() if r.boxes else []
            ids = r.boxes.id.cpu().numpy() if r.boxes and r.boxes.id is not None else []
            confs = r.boxes.conf.cpu().numpy() if r.boxes else []

            # Identify currently active persons in this frame
            current_person_raw_ids = set()
            current_person_boxes = {}
            for idx, class_id in enumerate(classes):
                if idx < len(ids):
                    raw_id = int(ids[idx])
                    if int(class_id) == 4:
                        current_person_raw_ids.add(raw_id)
                        current_person_boxes[raw_id] = boxes[idx]

            # Detect which previously mapped tracks have been lost
            current_frame_idx = len(person_history)
            for raw_id, w_id in list(tracker_map.items()):
                if raw_id not in current_person_raw_ids:
                    if raw_id in last_seen_boxes:
                        lost_tracks[raw_id] = {
                            "mapped_id": w_id,
                            "last_box": last_seen_boxes[raw_id],
                            "last_frame": current_frame_idx
                        }

            # Update last seen boxes for currently active tracks
            for raw_id in current_person_raw_ids:
                last_seen_boxes[raw_id] = current_person_boxes[raw_id]
                if raw_id in lost_tracks:
                    del lost_tracks[raw_id]

            # Map tracking IDs for workers dynamically to sequential integers (1, 2, 3...)
            # Only assign sequential worker ID if it has been seen for at least 3 frames to filter out transient tracks.
            mapped_ids = []
            for idx, class_id in enumerate(classes):
                if idx < len(ids):
                    raw_id = int(ids[idx])
                    if int(class_id) == 4: # Person
                        track_frame_counts[raw_id] = track_frame_counts.get(raw_id, 0) + 1
                        if track_frame_counts[raw_id] >= 3:
                            if raw_id not in tracker_map:
                                current_box = boxes[idx]
                                matched_w_id = None
                                best_dist = float('inf')
                                max_dist = 0.20 * width  # 20% of frame width
                                max_frames = 120  # 4 seconds at 30 FPS
                                
                                c_current = ((current_box[0] + current_box[2]) / 2.0, (current_box[1] + current_box[3]) / 2.0)
                                matched_raw_id = None
                                
                                for l_raw_id, l_data in list(lost_tracks.items()):
                                    l_frame = l_data["last_frame"]
                                    l_box = l_data["last_box"]
                                    l_w_id = l_data["mapped_id"]
                                    
                                    time_diff = current_frame_idx - l_frame
                                    if time_diff <= max_frames:
                                        c_lost = ((l_box[0] + l_box[2]) / 2.0, (l_box[1] + l_box[3]) / 2.0)
                                        dist = ((c_current[0] - c_lost[0])**2 + (c_current[1] - c_lost[1])**2)**0.5
                                        if dist <= max_dist and dist < best_dist:
                                            best_dist = dist
                                            matched_w_id = l_w_id
                                            matched_raw_id = l_raw_id
                                
                                if matched_w_id is not None:
                                    tracker_map[raw_id] = matched_w_id
                                    print(f"🔄 Re-associated raw ID {raw_id} to existing worker ID W#{matched_w_id} (distance: {best_dist:.1f}px)")
                                    if matched_raw_id in lost_tracks:
                                        del lost_tracks[matched_raw_id]
                                else:
                                    w_id = next_worker_id
                                    tracker_map[raw_id] = w_id
                                    next_worker_id += 1
                                    print(f"🆕 Assigned new worker ID W#{w_id} to raw ID {raw_id}")
                                
                                # Immediately log this worker in database detections table to get a PK ID
                                w_id = tracker_map[raw_id]
                                db_id = log_detection(filename, w_id, 1, 1, 1, 0.0, 0)
                                if db_id:
                                    worker_db_ids[w_id] = db_id
                                    
                            mapped_ids.append(tracker_map[raw_id])
                        else:
                            mapped_ids.append(0)
                    else:
                        mapped_ids.append(0)
                else:
                    mapped_ids.append(0)

            # Track worker-specific detection confidences
            for idx, class_id in enumerate(classes):
                if idx < len(ids) and idx < len(mapped_ids):
                    w_id = mapped_ids[idx]
                    if w_id > 0:
                        conf = float(confs[idx])
                        if w_id not in worker_confidences:
                            worker_confidences[w_id] = []
                        worker_confidences[w_id].append(conf)
                        
                        # Add overlapping PPE detections confidences for this worker
                        for j, sub_id in enumerate(classes):
                            if int(sub_id) in [0, 1, 2, 3]:
                                if is_overlapping(boxes[idx], boxes[j]):
                                    worker_confidences[w_id].append(float(confs[j]))

            # Custom bounding box and label drawing
            plotted_frame = r.orig_img.copy()
            for idx, box in enumerate(boxes):
                class_id = int(classes[idx])
                if class_id not in [0, 1, 2, 3, 4]:
                    continue
                conf = confs[idx]
                x1, y1, x2, y2 = map(int, box)
                
                color = COLOR_MAP.get(class_id, (0, 255, 255))
                
                # Determine label string (tracking ID shown only for Person, confidence as percentage)
                conf_pct = int(round(conf * 100))
                if class_id == 4:
                    if idx < len(mapped_ids) and mapped_ids[idx] > 0:
                        label = f"W#{mapped_ids[idx]} {conf_pct}%"
                    else:
                        label = f"W {conf_pct}%"
                else:
                    label = f"{LABEL_MAP.get(class_id, 'PPE')} {conf_pct}%"
                    
                cv2.rectangle(plotted_frame, (x1, y1), (x2, y2), color, 2)
                
                font = cv2.FONT_HERSHEY_SIMPLEX
                font_scale = 0.35  # Smaller text scale to prevent overlapping
                thickness = 1
                text_size = cv2.getTextSize(label, font, font_scale, thickness)[0]
                text_w, text_h = text_size[0], text_size[1]
                
                label_y1 = max(y1 - text_h - 4, 0)
                cv2.rectangle(plotted_frame, (x1, label_y1), (x1 + text_w + 6, label_y1 + text_h + 4), color, -1)
                
                text_color = (0, 0, 0) if class_id in [0, 2, 4] else (255, 255, 255)
                cv2.putText(plotted_frame, label, (x1 + 3, label_y1 + text_h + 2), font, font_scale, text_color, thickness, cv2.LINE_AA)

            out.write(plotted_frame)
            
            # Encode frame as JPEG bytes
            ret, jpeg = cv2.imencode('.jpg', plotted_frame)
            if ret:
                frame_bytes = jpeg.tobytes()
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

            # EVERY FRAME, values are going in the list
            # Count only workers who have a valid mapped tracking ID (survived >= 10 frames)
            active_workers_count = sum(1 for idx, c in enumerate(classes) if int(c) == 4 and idx < len(mapped_ids) and mapped_ids[idx] > 0)
            person_history.append(active_workers_count)


            # Calculate video elapsed timestamp
            frame_idx = len(person_history) - 1
            video_time_seconds = frame_idx / fps
            hours = int(video_time_seconds // 3600)
            minutes = int((video_time_seconds % 3600) // 60)
            seconds = int(video_time_seconds % 60)
            video_timestamp = f"{hours:02d}:{minutes:02d}:{seconds:02d}"

            # Check violations and log infractions using the safety rules engine
            check_and_log_violations(
                classes, mapped_ids, boxes, confs, violation_counters, logged_incidents, worker_db_ids, video_timestamp, VIOLATION_THRESHOLD
            )

            # Write to database on first frame, and then every 3 frames to support instant real-time dashboard updates
            frame_counter = len(person_history)
            if frame_counter == 1 or frame_counter % 3 == 0:
                current_persons = len(tracker_map)
                
                # Active violations in the current frame for instant dashboard response
                current_frame_no_helmets = set()
                current_frame_no_vests = set()
                for i, class_id in enumerate(classes):
                    if int(class_id) == 4:
                        if i < len(mapped_ids) and mapped_ids[i] > 0:
                            w_id = mapped_ids[i]
                            overlaps = set()
                            for j, sub_id in enumerate(classes):
                                if int(sub_id) in [0, 1, 2, 3]:
                                    if is_overlapping(boxes[i], boxes[j]):
                                        overlaps.add(int(sub_id))
                            if 1 in overlaps and 0 not in overlaps:
                                current_frame_no_helmets.add(w_id)
                            if 3 in overlaps and 2 not in overlaps:
                                current_frame_no_vests.add(w_id)
                
                current_unsafe_worker_ids = set()
                current_no_helmet_ids = set()
                current_no_vest_ids = set()
                for signature in logged_incidents:
                    try:
                        parts = signature.split('_')
                        if len(parts) >= 2:
                            w_id = int(parts[0])
                            violation_type = parts[1]
                            current_unsafe_worker_ids.add(w_id)
                            if violation_type == "NO-Hardhat":
                                current_no_helmet_ids.add(w_id)
                            elif violation_type == "NO-Safety Vest":
                                current_no_vest_ids.add(w_id)
                    except (ValueError, IndexError):
                        pass
                
                for w_id in current_frame_no_helmets:
                    current_no_helmet_ids.add(w_id)
                    current_unsafe_worker_ids.add(w_id)
                for w_id in current_frame_no_vests:
                    current_no_vest_ids.add(w_id)
                    current_unsafe_worker_ids.add(w_id)
                
                # Log or update every active worker in detections table
                for w_id in tracker_map.values():
                    w_has_helmet = 0 if w_id in current_no_helmet_ids else 1
                    w_has_vest = 0 if w_id in current_no_vest_ids else 1
                    w_is_safe = 0 if w_id in current_unsafe_worker_ids else 1
                    
                    w_confs = worker_confidences.get(w_id, [])
                    w_avg_conf = round(float(sum(w_confs) / len(w_confs)) * 100, 2) if w_confs else 0.0
                    
                    db_id = log_detection(
                        filename,
                        w_id,
                        w_has_helmet,
                        w_has_vest,
                        w_is_safe,
                        w_avg_conf,
                        0 # is_complete = 0 (video is processing)
                    )
                    if db_id:
                        worker_db_ids[w_id] = db_id
                

       
            time.sleep(0.001) # FAST API KE REQUEST HANDLING THREAD KO CONTROL DETA HAI SO THAT
                            #IT CAN RESPOND DO THINGS LIKE PAUSE RESTART

            
           
 
        if abort_event.is_set():
            print(" abort.")
            return
        
        final_persons = len(tracker_map)
        
        unsafe_worker_ids = set()
        no_helmet_ids = set()
        no_vest_ids = set()
        for signature in logged_incidents:
            try:
                parts = signature.split('_')
                if len(parts) >= 2:
                    w_id = int(parts[0])
                    violation_type = parts[1]
                    unsafe_worker_ids.add(w_id)
                    if violation_type == "NO-Hardhat":
                        no_helmet_ids.add(w_id)
                    elif violation_type == "NO-Safety Vest":
                        no_vest_ids.add(w_id)
            except (ValueError, IndexError):
                pass
        
        # Log final complete status for each worker
        for w_id in tracker_map.values():
            w_has_helmet = 0 if w_id in no_helmet_ids else 1
            w_has_vest = 0 if w_id in no_vest_ids else 1
            w_is_safe = 0 if w_id in unsafe_worker_ids else 1
            
            w_confs = worker_confidences.get(w_id, [])
            w_avg_conf = round(float(sum(w_confs) / len(w_confs)) * 100, 2) if w_confs else 0.0
            
            log_detection(
                filename,
                w_id,
                w_has_helmet,
                w_has_vest,
                w_is_safe,
                w_avg_conf,
                1 # is_complete = 1
            )
            

        print(f" Processed: {filename} | Completed database entries for {final_persons} workers.")
       
       
    except Exception as e:
        print(f"Error during streaming inference: {e}")
        
    finally:
        if cap: cap.release()
        if out: out.release()
        if results and hasattr(results, 'close'):
            try:
                results.close()
            except Exception: pass
        results = None
        
        import gc
        gc.collect()
            
        if abort_event.is_set():
            try:
                if os.path.exists(video_path): os.remove(video_path)
            except Exception: pass
            try:
                if os.path.exists(output_path): os.remove(output_path)
            except Exception: pass
            
        inference_done_event.set()
