import numpy as np
from typing import Dict, List, Tuple, Union, Optional

class MotionTracker:
    def __init__(self, fps: float = 10.0, displacementThreshold: float = 6.0, iouThreshold: float = 0.5) -> None:
        self.fps = fps
        self.dt = 1.0 / self.fps
        self.displacementThreshold = displacementThreshold
        self.iouThreshold = iouThreshold
        
        # vehicleId -> {
        #   "positions": List[Tuple[float, float]],
        #   "bboxes": List[List[float]],
        #   "status": str (Moving / Static),
        #   "consecutiveFrames": int,
        #   "staticStartTime": Optional[float]
        # }
        self.vehicleStates: Dict[int, Dict] = {}

    def calculateIou(self, bbox1: List[float], bbox2: List[float]) -> float:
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

    def updateStatus(self, 
                     vehicleId: int, 
                     centerPoint: Tuple[float, float], 
                     bbox: List[float]) -> Tuple[str, float]:
        """
        Updates the motion status of a vehicle.
        Returns the status ("Moving" or "Static") and current speed (pixels/second).
        """
        if vehicleId not in self.vehicleStates:
            self.vehicleStates[vehicleId] = {
                "positions": [centerPoint],
                "bboxes": [bbox],
                "status": "Moving",
                "consecutiveFrames": 0,
                "speed": 0.0
            }
            return "Moving", 0.0

        state = self.vehicleStates[vehicleId]
        prevPositions = state["positions"]
        prevBboxes = state["bboxes"]

        prevPositions.append(centerPoint)
        prevBboxes.append(bbox)

        # Keep a history window of last 10 frames
        if len(prevPositions) > 10:
            prevPositions.pop(0)
            prevBboxes.pop(0)

        # Calculate instantaneous speed between last two frames
        p1 = prevPositions[-2]
        p2 = prevPositions[-1]
        distance = np.linalg.norm(np.array(p1) - np.array(p2))
        speed = distance / self.dt
        state["speed"] = speed

        # Look at displacement over a short window (e.g. 5 frames) to classify movement
        windowSize = min(5, len(prevPositions))
        if windowSize >= 2:
            startPoint = prevPositions[-windowSize]
            endPoint = prevPositions[-1]
            totalDisplacement = np.linalg.norm(np.array(startPoint) - np.array(endPoint))
            
            startBbox = prevBboxes[-windowSize]
            endBbox = prevBboxes[-1]
            iou = self.calculateIou(startBbox, endBbox)

            # Condition for static: minimal centroid displacement and high overlap IoU
            isStatic = (totalDisplacement < self.displacementThreshold) and (iou >= self.iouThreshold)
        else:
            isStatic = False

        if isStatic:
            if state["status"] == "Static":
                state["consecutiveFrames"] += 1
            else:
                state["status"] = "Static"
                state["consecutiveFrames"] = 1
        else:
            state["status"] = "Moving"
            state["consecutiveFrames"] = 0

        return state["status"], state["speed"]

    def cleanExpiredVehicles(self, activeVehicleIds: List[int]) -> None:
        activeSet = set(activeVehicleIds)
        for vehicleId in list(self.vehicleStates.keys()):
            if vehicleId not in activeSet:
                del self.vehicleStates[vehicleId]
                
    def getVehicleState(self, vehicleId: int) -> Optional[Dict]:
        return self.vehicleStates.get(vehicleId)