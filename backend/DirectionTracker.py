import numpy as np
from collections import deque
from typing import List, Dict, Tuple, Optional, Any

class DirectionTracker:
    def __init__(self) -> None:
        self.vehicleTrackers: Dict[str, Dict[str, Any]] = {}
        self.direction_vectors: Dict[str, Dict[str, Any]] = self.vehicleTrackers
        self.pointsBuffer: int = 2

    def initializeVehicle(self, vehicleId: str) -> None:
        if vehicleId not in self.vehicleTrackers:
            self.vehicleTrackers[vehicleId] = {
                'points': deque(maxlen=self.pointsBuffer),
                'trajectoryPoints': {
                    'startPoint': None,
                    'endPoint': None,
                    'intersectionPoint': None
                }
            }

    def lineIntersectsBox(
            self, x1: float, y1: float, x2: float, y2: float, bbox: List[float]
        ) -> Tuple[Optional[Tuple[float, float]], Optional[Tuple[float, float]]]:
            dx: float = x2 - x1
            dy: float = y2 - y1
            xMin, yMin, xMax, yMax = bbox

            if dx == 0 and dy == 0:
                return None, None

            def intersectVertical(x: float) -> Optional[Tuple[float, Tuple[float, float]]]:
                if dx == 0:
                     return None
                t: float = (x - x1) / dx
                yIntersection: float = y1 + t * dy
                if yMin <= yIntersection <= yMax:
                    return t, (x, yIntersection)
                return None

            def intersectHorizontal(y: float) -> Optional[Tuple[float, Tuple[float, float]]]:
               if dy == 0:
                   return None
               t: float = (y - y1) / dy
               xIntersection: float = x1 + t * dx
               if xMin <= xIntersection <= xMax:
                    return t, (xIntersection, y)
               return None

            intersections: List[Tuple[float, Tuple[float, float]]] = []

            for x in [xMin, xMax]:
                result: Optional[Tuple[float, Tuple[float, float]]] = intersectVertical(x)
                if result:
                    t, point = result
                    intersections.append((t, point))

            for y in [yMin, yMax]:
                result = intersectHorizontal(y)
                if result:
                    t, point = result
                    intersections.append((t, point))

            intersections.sort(key=lambda x: x[0])

            if intersections:
                return intersections[0][1], intersections[-1][1]

            return None, None

    def updateDirection(
        self, vehicleId: str, currentPoint: Tuple[float, float], bbox: List[float]
        ) -> List[List[float]]:
        if vehicleId not in self.vehicleTrackers:
            self.initializeVehicle(vehicleId)

        tracker: Dict[str, Any] = self.vehicleTrackers[vehicleId]
        tracker['points'].append(currentPoint)

        if len(tracker['points']) < 2:
          return [
            [0.0, 0.0],
            [0.0, 0.0],
            [0.0, 0.0]
            ]

        previousPoint: Tuple[float, float]
        previousPoint, currentPoint = tracker['points']
        intersectionStart: Optional[Tuple[float, float]]
        intersectionEnd: Optional[Tuple[float, float]]
        intersectionStart, intersectionEnd = self.lineIntersectsBox(
            previousPoint[0], previousPoint[1], currentPoint[0], currentPoint[1], bbox
        )
        tracker['trajectoryPoints'] = {
            'startPoint': currentPoint,
            'endPoint': intersectionStart,
            'intersectionPoint': intersectionEnd
        }

        return [
            [*currentPoint],
            [*intersectionStart] if intersectionStart else [0.0, 0.0],
            [*intersectionEnd] if intersectionEnd else [0.0, 0.0]
        ]

    def getCurrentTrajectory(self, vehicleId: str) -> Dict[str, Optional[Tuple[float, float]]]:
        if vehicleId in self.vehicleTrackers:
            return self.vehicleTrackers[vehicleId]['trajectoryPoints']
        return {
            'startPoint': None,
            'endPoint': None,
            'intersectionPoint': None
        }

    def reset(self) -> None:
        self.vehicleTrackers.clear()