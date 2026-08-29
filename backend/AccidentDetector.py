import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime
from mapperClasses.TrafficDataClasses import AccidentEvent, Vehicle

class AccidentDetector:
    def __init__(self, 
                 iou_threshold: float = 0.35, 
                 sudden_stop_threshold: float = 20.0, # pixel/sec speed drop
                 min_overlap_frames: int = 5) -> None:
        self.iou_threshold = iou_threshold
        self.sudden_stop_threshold = sudden_stop_threshold
        self.min_overlap_frames = min_overlap_frames
        
        # Keep track of ongoing potential accidents: pair_key -> consecutive_overlap_frames
        self.potential_collisions: Dict[str, Dict] = {}
        # Keep track of past speeds to detect sudden drops: vehicleId -> List[float]
        self.speed_histories: Dict[int, List[float]] = {}

    def calculate_iou(self, bbox1: List[float], bbox2: List[float]) -> float:
        x1, y1, x2, y2 = bbox1
        x1b, y1b, x2b, y2b = bbox2

        box1Area = (x2 - x1) * (y2 - y1)
        box2Area = (x2b - x1b) * (y2b - y1b)

        if box1Area <= 0 or box2Area <= 0:
            return 0.0

        intersectionX1 = max(x1, x1b)
        intersectionY1 = max(y1, y1b)
        intersectionX2 = min(x2, x2b)
        intersectionY2 = min(y2, y2b)

        intersectionWidth = intersectionX2 - intersectionX1
        intersectionHeight = intersectionY2 - intersectionY1
        if intersectionWidth <= 0 or intersectionHeight <= 0:
            return 0.0

        intersectionArea = intersectionWidth * intersectionHeight
        unionArea = box1Area + box2Area - intersectionArea

        return intersectionArea / (unionArea + 1e-9)

    def track_vehicle_speed(self, vehicle_id: int, current_speed: float) -> None:
        if vehicle_id not in self.speed_histories:
            self.speed_histories[vehicle_id] = []
        self.speed_histories[vehicle_id].append(current_speed)
        if len(self.speed_histories[vehicle_id]) > 10:
            self.speed_histories[vehicle_id].pop(0)

    def check_sudden_deceleration(self, vehicle_id: int) -> bool:
        speeds = self.speed_histories.get(vehicle_id, [])
        if len(speeds) < 3:
            return False
        
        # Look for a sharp drop in recent speeds
        # e.g., previous speed was high, current speed is near zero
        prev_avg_speed = np.mean(speeds[:-1])
        current_speed = speeds[-1]
        
        speed_drop = prev_avg_speed - current_speed
        # If speed drops suddenly by more than the threshold and ends up near zero (< 5.0)
        return speed_drop > self.sudden_stop_threshold and current_speed < 8.0

    def detect_accidents(self, 
                         active_vehicles: List[Vehicle], 
                         timestamp: datetime) -> List[AccidentEvent]:
        events = []
        n = len(active_vehicles)
        if n < 2:
            return events

        # Update speed tracking
        for vehicle in active_vehicles:
            self.track_vehicle_speed(vehicle.vehicleId, vehicle.speed)

        active_pairs = set()

        for i in range(n):
            for j in range(i + 1, n):
                v1 = active_vehicles[i]
                v2 = active_vehicles[j]
                
                id1, id2 = v1.vehicleId, v2.vehicleId
                pair_key = f"{min(id1, id2)}-{max(id1, id2)}"
                active_pairs.add(pair_key)
                
                # Calculate bounding box IoU
                iou = self.calculate_iou(v1.coordinates, v2.coordinates)
                
                if iou >= self.iou_threshold:
                    # Bounding boxes overlap!
                    # Check for sudden deceleration in either vehicle
                    decel_1 = self.check_sudden_deceleration(id1)
                    decel_2 = self.check_sudden_deceleration(id2)
                    
                    # Also check if they are both stationary right now
                    both_stationary = (v1.movementStatus == "Static" and v2.movementStatus == "Static")
                    
                    if pair_key not in self.potential_collisions:
                        self.potential_collisions[pair_key] = {
                            "frames": 1,
                            "decelerated": decel_1 or decel_2,
                            "both_stationary": both_stationary,
                            "iou": iou,
                            "location": ((np.array(v1.centers) + np.array(v2.centers)) / 2).tolist(),
                            "triggered": False
                        }
                    else:
                        self.potential_collisions[pair_key]["frames"] += 1
                        self.potential_collisions[pair_key]["iou"] = max(self.potential_collisions[pair_key]["iou"], iou)
                        if decel_1 or decel_2:
                            self.potential_collisions[pair_key]["decelerated"] = True
                        if both_stationary:
                            self.potential_collisions[pair_key]["both_stationary"] = True

                    record = self.potential_collisions[pair_key]
                    
                    # Accident condition: overlapping bounding boxes for multiple frames, 
                    # at least one decelerated suddenly or both became stationary, and not yet triggered
                    if (record["frames"] >= self.min_overlap_frames and 
                        (record["decelerated"] or record["both_stationary"]) and 
                        not record["triggered"]):
                        
                        record["triggered"] = True
                        
                        events.append(
                            AccidentEvent(
                                vehicleIds=[id1, id2],
                                location=record["location"],
                                overlapIoU=round(record["iou"], 2),
                                severity="Critical",
                                timestamp=timestamp.strftime("%Y-%m-%d %H:%M:%S")
                            )
                        )
                else:
                    # IoU dropped below threshold, resolve collision check
                    if pair_key in self.potential_collisions:
                        del self.potential_collisions[pair_key]

        # Clean up inactive pairs
        for pair_key in list(self.potential_collisions.keys()):
            if pair_key not in active_pairs:
                del self.potential_collisions[pair_key]

        return events

    def clean_expired_vehicles(self, active_vehicle_ids: List[int]) -> None:
        active_set = set(active_vehicle_ids)
        for vehicle_id in list(self.speed_histories.keys()):
            if vehicle_id not in active_set:
                del self.speed_histories[vehicle_id]
