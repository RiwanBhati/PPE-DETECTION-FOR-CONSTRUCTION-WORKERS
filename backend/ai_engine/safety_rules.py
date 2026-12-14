from backend.database import log_incident


def is_overlapping(box1, box2):
    x1_min, y1_min, x1_max, y1_max = box1
    x2_min, y2_min, x2_max, y2_max = box2
    return not (x1_max < x2_min or x1_min > x2_max or y1_max < y2_min or y1_min > y2_max)

def check_and_log_violations(classes, ids, boxes, confs, violation_counters, logged_incidents, worker_db_ids, video_timestamp, VIOLATION_THRESHOLD=15):
    """
    Checks all detections in a frame for safety violations and logs them to the database.
    """
    #This is mainly used to tell which PPE belongs to which person by using its id and bounding box 
    for i, class_id in enumerate(classes):  
        if class_id == 4: #If it is person (because agr person hi nhi hoga toh ppe detection doesnt matter)
            worker_id = int(ids[i]) if len(ids) > i else 0 #grabs the unique tracking id
            if worker_id == 0: continue 
         
            worker_overlaps = {} #THIS CONTAINS CLASS ID OF PPE ITEMS THAT OVERLAPS WITH A SPECIFC WORKER AND THEIR CONFIDENCE
            #SET ISLEY USE KIA AS SUPPOSE 2 HARDHATS ARE DETECTED ON THE SAME PERSON, IT WOULD REPEAT THE 
            #HARDHAT CLASS 2 TIMES.
            for j, sub_id in enumerate(classes):
                if sub_id in [0, 1, 2, 3]:
                    if is_overlapping(boxes[i], boxes[j]):
                        overlaps_conf = float(confs[j]) if len(confs) > j else 0.0
                        worker_overlaps[sub_id] = overlaps_conf

            #FOR NO SAFETY VEST VIOLATION RECORD 
            #agr humara no safety vest class uss worker ko overlap kr rha rha hai, 
            # aur safety vest nahi kr rha overlap
            # toh uss worker id ke saath attach krdo no safety vest
            # every frame vh violation ho ri hogi toh counter badhega
            # and if 15 frames mai vh violation dikha di 
            # toh usko finally violation mai consider kr denge   
                 
            if 3 in worker_overlaps and 2 not in worker_overlaps:
                signature = f"{worker_id}_NO-Safety Vest" #A UNIQUE STRING WHICH HAVE ID AND VIOLATION
                violation_counters[signature] = violation_counters.get(signature, 0) + 1
                if violation_counters[signature] >= VIOLATION_THRESHOLD:
                    if signature not in logged_incidents:
                        logged_incidents.add(signature)
                        detection_id = worker_db_ids.get(worker_id)
                        if detection_id:
                            log_incident(detection_id, "NO-Safety Vest", worker_overlaps[3], video_timestamp)
                        else:
                            print(f"⚠️ Warning: detection_id not found for worker W#{worker_id} when logging NO-Safety Vest incident.")
                        
            #SAME LOGIC GOES FOR NO HELMET VIOLATION
            if 1 in worker_overlaps and 0 not in worker_overlaps:
                signature = f"{worker_id}_NO-Hardhat"
                violation_counters[signature] = violation_counters.get(signature, 0) + 1
                if violation_counters[signature] >= VIOLATION_THRESHOLD:
                    if signature not in logged_incidents:
                        logged_incidents.add(signature)
                        detection_id = worker_db_ids.get(worker_id)
                        if detection_id:
                            log_incident(detection_id, "NO-Hardhat", worker_overlaps[1], video_timestamp)
                        else:
                            print(f"⚠️ Warning: detection_id not found for worker W#{worker_id} when logging NO-Hardhat incident.")

