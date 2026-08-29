import cv2
import numpy as np
from typing import List, Tuple, Any, Optional
from shapely.geometry import Point, Polygon
from mapperClasses.TrafficDataClasses import Vehicle

_boundaryPolygon: Optional[Polygon] = None


def filterDetectionsWithinBoundaries(boundaries: List[Tuple[float, float]], detections: List[Vehicle]) -> List[Vehicle]:
    global _boundaryPolygon
    if not _boundaryPolygon:
        _boundaryPolygon = Polygon(boundaries)
    insideDetections: List[Vehicle] = []
    for detection in detections:
        xMin: float
        yMin: float
        xMax: float
        yMax: float
        xMin, yMin, xMax, yMax = detection.coordinates
        corners: List[Point] = [
            Point(xMin, yMin),
            Point(xMax, yMin),
            Point(xMin, yMax),
            Point(xMax, yMax)
        ]
        allInside: bool = True
        for corner in corners:
            if not _boundaryPolygon.contains(corner):
                allInside = False
                break
        if allInside:
            insideDetections.append(detection)
    return insideDetections


def cropFrame(frame: np.ndarray, coordinates: List[float]) -> np.ndarray:
    x1: float
    y1: float
    x2: float
    y2: float
    x1, y1, x2, y2 = coordinates
    croppedFrame: np.ndarray = frame[int(y1):int(y2), int(x1):int(x2)]
    return croppedFrame


def percentageInRegion(regionCoordinates: List[Tuple[float, float]], detectionCoordinates: List[float]) -> float:
    regionPolygon: Polygon = Polygon(regionCoordinates)
    x1: float
    y1: float
    x2: float
    y2: float
    x1, y1, x2, y2 = detectionCoordinates
    detectionPolygon: Polygon = Polygon([(x1, y1), (x2, y1), (x2, y2), (x1, y2)])

    intersectionArea: float = regionPolygon.intersection(detectionPolygon).area
    detectionArea: float = detectionPolygon.area
    percentageInside: float = (intersectionArea / detectionArea) * 100
    return percentageInside


def getProjectedPoints(originalCenter: List[List[float]], originalPoints: List[List[float]], destinationPoints: List[List[float]]) -> List[List[float]]:
    if not originalPoints or not destinationPoints or not originalCenter:
        return []
    originalPoints_np: np.ndarray = np.float32(originalPoints)
    destinationPoints_np: np.ndarray = np.float32(destinationPoints)

    homographyMatrix: Optional[np.ndarray]
    homographyMatrix, _ = cv2.findHomography(originalPoints_np, destinationPoints_np)
    if homographyMatrix is None:
        return []
    originalCenter_np: np.ndarray = np.array(originalCenter, dtype=np.float32)
    transformedCenter: np.ndarray = cv2.perspectiveTransform(originalCenter_np[None, :, :], homographyMatrix)[0]
    return transformedCenter.tolist()