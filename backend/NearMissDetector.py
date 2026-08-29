import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime
from mapperClasses.TrafficDataClasses import NearMissEvent, Vehicle

class NearMissDetector:
    def __init__(self, ttc_threshold_seconds: float = 1.5, distance_threshold_pixels: float = 150.0) -> None:
        self.ttc_threshold_seconds = ttc_threshold_seconds
        self.distance_threshold_pixels = distance_threshold_pixels

    def calculate_velocity(self, history: List[List[float]], fps: float = 10.0) -> Tuple[float, float]:
        """Calculates velocity vector (pixels/second) from history."""
        if len(history) < 2:
            return 0.0, 0.0
        
        # Look at last 2 positions
        p1 = history[-2]
        p2 = history[-1]
        
        # Delta time assuming constant FPS (e.g., 1 / fps)
        dt = 1.0 / fps
        vx = (p2[0] - p1[0]) / dt
        vy = (p2[1] - p1[1]) / dt
        return vx, vy

    def detect_near_misses(self, 
                           active_vehicles: List[Vehicle], 
                           track_histories: Dict[int, List[List[float]]],
                           fps: float = 10.0) -> List[NearMissEvent]:
        """
        Compares all active vehicle pairs.
        Calculates distance, relative velocity, and TTC.
        """
        events = []
        n = len(active_vehicles)
        if n < 2:
            return events

        for i in range(n):
            for j in range(i + 1, n):
                v1 = active_vehicles[i]
                v2 = active_vehicles[j]
                
                id1, id2 = v1.vehicleId, v2.vehicleId
                hist1 = track_histories.get(id1, [])
                hist2 = track_histories.get(id2, [])
                
                if len(hist1) < 2 or len(hist2) < 2:
                    continue
                
                # Center points
                c1 = np.array(v1.centers)
                c2 = np.array(v2.centers)
                
                # Distance
                dist = float(np.linalg.norm(c1 - c2))
                
                # Skip if vehicles are too far apart to be a near miss threat
                if dist > self.distance_threshold_pixels:
                    continue
                
                # Velocities
                vx1, vy1 = self.calculate_velocity(hist1, fps)
                vx2, vy2 = self.calculate_velocity(hist2, fps)
                
                vel1 = np.array([vx1, vy1])
                vel2 = np.array([vx2, vy2])
                
                # Relative calculations
                pos_rel = c1 - c2  # Relative position vector
                vel_rel = vel1 - vel2  # Relative velocity vector
                
                v_rel_mag = float(np.linalg.norm(vel_rel))
                if v_rel_mag < 1.0:  # Vehicles are virtually stationary relative to each other
                    continue
                
                # Dot product to check if closing in
                # If dot product of pos_rel and vel_rel is positive, they are moving apart (if pos_rel is c1-c2, vel_rel is v1-v2)
                # Let's check: d/dt( ||p1 - p2||^2 ) = 2 * (p1 - p2) . (v1 - v2).
                # If (c1 - c2) . (vel1 - vel2) < 0, they are closing in!
                dot_prod = np.dot(pos_rel, vel_rel)
                
                if dot_prod < 0:
                    # Time to collision along the relative velocity path
                    ttc = -dot_prod / (v_rel_mag ** 2)
                    
                    if 0 < ttc < self.ttc_threshold_seconds:
                        # Determine severity
                        if ttc < 0.5:
                            severity = "Critical"
                        elif ttc < 1.0:
                            severity = "High"
                        else:
                            severity = "Medium"
                            
                        # Intersection midpoint
                        midpoint = ((c1 + c2) / 2).tolist()
                        
                        events.append(
                            NearMissEvent(
                                vehicleId1=id1,
                                vehicleId2=id2,
                                timeToCollision=round(ttc, 2),
                                relativeSpeed=round(v_rel_mag, 2),
                                distance=round(dist, 1),
                                location=midpoint,
                                severity=severity
                            )
                        )
        return events
