import os
import cv2
import time
import datetime
import numpy as np
from PIL import Image
from dataclasses import dataclass
from collections import defaultdict
from typing import Dict, List, Tuple, Optional, Any
import urllib.parse

from utils.imageUtils import getProjectedPoints

class Colors:
    def __init__(self):
        hexs = (
            "042AFF", "0BDBEB", "F3F3F3", "00DFB7", "111F68", "FF6FDD", "FF444F",
            "CCED00", "00F344", "00B4FF", "00B4FF", "DD00BA", "00FFFF", "26C000",
            "01FFB3", "7D24FF", "7B0068", "FF1B6C", "FC6D2F", "A2FF0B"
        )
        self.palette = [self.hexToRgb(f"#{c}") for c in hexs]
        self.n = len(self.palette)

    def __call__(self, i, bgr=False):
        c = self.palette[int(i) % self.n]
        return (c[2], c[1], c[0]) if bgr else c

    @staticmethod
    def hexToRgb(h):
        return tuple(int(h[1 + i:1 + i + 2], 16) for i in (0, 2, 4))


class Annotator:
    def __init__(self, im, lineWidth=None):
        self.im = im
        self.lineWidth = lineWidth or 3

    def drawCentroidAndTracks(self, track, color=(255, 0, 255), trackThickness=2):
        if len(track) < 2:
            return
        points = np.array(track).astype(np.int32).reshape((-1, 1, 2))
        cv2.polylines(self.im, [points], isClosed=False, color=color, thickness=trackThickness)
        cv2.circle(self.im, (int(track[-1][0]), int(track[-1][1])), trackThickness * 2, color, -1)

@dataclass
class DetectionDetails:
    detectedObject: str
    coordinates: List[float]
    centers: List[float]
    confidences: float
    trackerId: str

class Heatmap:
    def __init__(self,
                 intervalSeconds=30, 
                 alpha=0.5, 
                 colormap=cv2.COLORMAP_PARULA, 
                 lineWidth=3, 
                 loopVideo=False, 
                 saveVideo=False, 
                 outputVideoPath="output.mp4", 
                 skipFrames=0, 
                 topViewMapPath="images/baseImages/map.png", 
                 cameraView: List[Tuple[int, int]] = None, 
                 birdView: List[Tuple[int, int]] = None, 
                 saveImages: bool = True):
        
        self.saveImages = saveImages
        self.currentTime = datetime.datetime.now()
        self.intervalTime = datetime.timedelta(seconds=intervalSeconds)
        os.makedirs('images/derivedImages', exist_ok=True)
        self.alpha = alpha
        self.colormap = colormap
        self.lineWidth = lineWidth
        self.trackHistory: Dict[str, List[Tuple[float, float]]] = defaultdict(list)
        self.colorsInstance = Colors()
        self.vehicleHeatmaps: Dict[str, np.ndarray] = {}
        self.vehicleTopViewHeatmaps: Dict[str, np.ndarray] = {}
        self.vehicleCenters = defaultdict(list)
        self.vehicleTopViewCenters = defaultdict(list)
        self.everyTimeHeatmap = None
        self.topViewEveryTimeHeatmap = None
        self.frameShape = None
        self.loopVideo = loopVideo
        self.saveVideo = saveVideo if not loopVideo else False
        self.outputVideoPath = outputVideoPath
        self.skipFrames = skipFrames
        self.videoWriter = None
        
        self.topViewMapBase = cv2.imread(topViewMapPath)
        if self.topViewMapBase is None:
            self.topViewMapBase = np.zeros((480, 640, 3), dtype=np.uint8)  
            cv2.putText(self.topViewMapBase, "Junction Map", (200, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        else:
            self.topViewMapBase = cv2.resize(self.topViewMapBase, (640, 480))

        self.cameraView = cameraView
        self.birdView = birdView
        self.M: Optional[np.ndarray] = None  

        if self.cameraView and self.birdView:
            self.calculate_perspective_transform()

    def calculate_perspective_transform(self):
        """Calculates the perspective transform matrix."""
        if self.cameraView and self.birdView:
            projected_points = getProjectedPoints(self.cameraView, self.cameraView, self.birdView)
            source_points = np.float32([self.cameraView[0], self.cameraView[1], self.cameraView[-2], self.cameraView[-1]])
            destination_points = np.float32([projected_points[0], projected_points[1], projected_points[-2], projected_points[-1]])
            self.M = cv2.getPerspectiveTransform(source_points, destination_points)

    def detectOutput(self, vehicleIds: List[str], vehicleCoordinates: List[Tuple[int, int]]):
        detectionDetails = []
        for vehicleId, coord in zip(vehicleIds, vehicleCoordinates):
            x1, y1, x2, y2 = coord
            centers = [(x1 + x2) / 2, (y1 + y2) / 2]
            detectionDetails.append(
                DetectionDetails(
                    detectedObject=vehicleId,
                    coordinates=[x1, y1, x2, y2],
                    centers=centers,
                    confidences=0.9,
                    trackerId=vehicleId
                )
            )
        return detectionDetails

    def heatmapEffect(self, box, heatmap):
        x0, y0, x1, y1 = map(int, box)
        centerX = (x0 + x1) // 2
        centerY = (y0 + y1) // 2
        radius = min(x1 - x0, y1 - y0) // 2
        radius = max(5, radius)  # avoid division by zero
        mask = np.zeros_like(heatmap, dtype=np.float32)
        cv2.circle(mask, (centerX, centerY), radius, 1, -1)
        xv, yv = np.meshgrid(np.arange(heatmap.shape[1]), np.arange(heatmap.shape[0]))
        distSquared = ((xv - centerX) ** 2 + (yv - centerY) ** 2).astype(np.float32)
        gaussianFalloff = np.exp(-distSquared / (2 * (radius ** 2)))
        heatmap += mask * gaussianFalloff * 2
        return heatmap

    def generateHeatmap(self, im0: np.ndarray, detectionDetails: List[DetectionDetails], vehicleId: str, track: bool) -> np.ndarray:
        heatmap = im0.copy()
        annotator = Annotator(heatmap, lineWidth=self.lineWidth)
        for detection in detectionDetails:
            trackId = detection.detectedObject
            detectedClass = detection.detectedObject
            if track:
                if trackId not in self.trackHistory:
                    self.trackHistory[trackId] = []
                self.trackHistory[trackId].append(detection.centers)
                if len(self.trackHistory[trackId]) > 100:
                    self.trackHistory[trackId].pop(0)

                annotator.drawCentroidAndTracks(
                    self.trackHistory[trackId],
                    color=self.colorsInstance(hash(detectedClass) % self.colorsInstance.n)
                )
        return heatmap

    def project_point(self, point):
        """Projects a point from camera view to top view using the perspective transform."""
        if self.M is None:
            return None
        point_np = np.array([point], dtype=np.float32)
        transformed_point = cv2.perspectiveTransform(point_np.reshape(-1, 1, 2), self.M)
        return transformed_point[0][0]

    def createHeatMap(self, frame: np.ndarray, vehicleIds: List[str], vehicleCoordinates: List[Tuple[int, int]]) -> Dict[str, Any]:
        imagePaths: Dict[str, str] = {}

        if self.frameShape is None:
            self.frameShape = frame.shape[:2]

        detectionDetails = self.detectOutput(vehicleIds, vehicleCoordinates)
        topViewMap = self.topViewMapBase.copy()

        if self.everyTimeHeatmap is None:
            self.everyTimeHeatmap = np.zeros(frame.shape[:2], dtype=np.float32)
        if self.topViewEveryTimeHeatmap is None:
            self.topViewEveryTimeHeatmap = np.zeros(topViewMap.shape[:2], dtype=np.float32)

        vehicle_heatmaps = {}
        vehicle_topView_heatmaps = {}
        for vehicleId in vehicleIds:
            vehicle_heatmaps[vehicleId] = np.zeros(frame.shape[:2], dtype=np.float32)
            vehicle_topView_heatmaps[vehicleId] = np.zeros(topViewMap.shape[:2], dtype=np.float32)

        for detection in detectionDetails:
            self.heatmapEffect(detection.coordinates, self.everyTimeHeatmap)
            topViewCenter = self.project_point(detection.centers)
            if topViewCenter is not None:
                vehicleId = detection.detectedObject
                if vehicleId not in self.vehicleTopViewCenters:
                    self.vehicleTopViewCenters[vehicleId] = []
                self.vehicleTopViewCenters[vehicleId].append(topViewCenter)

                dummyBox = (topViewCenter[0]-20, topViewCenter[1]-20, topViewCenter[0]+20, topViewCenter[1]+20)
                self.heatmapEffect(dummyBox, self.topViewEveryTimeHeatmap)

                self.heatmapEffect(detection.coordinates, vehicle_heatmaps[vehicleId])
                self.heatmapEffect(dummyBox, vehicle_topView_heatmaps[vehicleId])

        everyTimeHeatmap = cv2.normalize(self.everyTimeHeatmap, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
        everyTimeHeatmap = cv2.GaussianBlur(everyTimeHeatmap, (7, 7), 0)
        coloredHeatmap = cv2.applyColorMap(everyTimeHeatmap, self.colormap)

        normal_heatmap_frame = cv2.addWeighted(frame, 1 - self.alpha, coloredHeatmap, self.alpha, 0)
        
        everytimePath = os.path.join('images/derivedImages', 'heatmap.jpg')
        if self.saveImages:
            cv2.imwrite(everytimePath, normal_heatmap_frame)
        imagePaths["frame_heatmap"] = everytimePath

        # top view heatmap
        topViewEveryTimeHeatmap = cv2.normalize(self.topViewEveryTimeHeatmap, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
        topViewEveryTimeHeatmap = cv2.GaussianBlur(topViewEveryTimeHeatmap, (7, 7), 0)
        topViewColoredHeatmap = cv2.applyColorMap(topViewEveryTimeHeatmap, self.colormap)

        if topViewMap.shape[:2] != topViewColoredHeatmap.shape[:2]:
            topViewColoredHeatmap = cv2.resize(topViewColoredHeatmap, (topViewMap.shape[1], topViewMap.shape[0]))

        normal_topview_heatmap = cv2.addWeighted(topViewMap, 1 - self.alpha, topViewColoredHeatmap, self.alpha, 0)
        topViewMap = normal_topview_heatmap.copy()

        vehicleImagesTopViewMap = {}
        vehicleImagesHeatMap = {}
        
        if datetime.datetime.now() - self.currentTime > self.intervalTime:
            for vehicleId in vehicleIds:
                vehicle_heatmap = vehicle_heatmaps[vehicleId]
                vehicle_heatmap = cv2.normalize(vehicle_heatmap, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
                vehicle_heatmap = cv2.GaussianBlur(vehicle_heatmap, (7, 7), 0)
                vehicle_heatmap_colored = cv2.applyColorMap(vehicle_heatmap, self.colormap)

                vehicle_heatmap_frame = cv2.addWeighted(frame, 1 - self.alpha, vehicle_heatmap_colored, self.alpha, 0)

                vehicle_topView_heatmap = vehicle_topView_heatmaps[vehicleId]
                vehicle_topView_heatmap = cv2.normalize(vehicle_topView_heatmap, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
                vehicle_topView_heatmap = cv2.GaussianBlur(vehicle_topView_heatmap, (7, 7), 0)
                vehicle_topView_heatmap_colored = cv2.applyColorMap(vehicle_topView_heatmap, self.colormap)

                if topViewMap.shape[:2] != vehicle_topView_heatmap_colored.shape[:2]:
                    vehicle_topView_heatmap_colored = cv2.resize(vehicle_topView_heatmap_colored, (topViewMap.shape[1], topViewMap.shape[0]))

                vehicle_topView_frame = cv2.addWeighted(topViewMap, 1 - self.alpha, vehicle_topView_heatmap_colored, self.alpha, 0)

                vehicle_heatmap_filename = f"{vehicleId}_heatmap.jpg"
                vehicle_topView_heatmap_filename = f"{vehicleId}_topView_heatmap.jpg"

                vehicle_heatmap_path = os.path.join('images/derivedImages', vehicle_heatmap_filename)
                vehicle_topView_heatmap_path = os.path.join('images/derivedImages', vehicle_topView_heatmap_filename)

                cv2.imwrite(vehicle_heatmap_path, vehicle_heatmap_frame)
                cv2.imwrite(vehicle_topView_heatmap_path, vehicle_topView_frame)

                imagePaths[f"{vehicleId}_heatmap"] = vehicle_heatmap_path
                imagePaths[f"{vehicleId}_topView_heatmap"] = vehicle_topView_heatmap_path

                vehicleImagesHeatMap[vehicleId] = vehicle_heatmap_path
                vehicleImagesTopViewMap[vehicleId] = vehicle_topView_heatmap_path

            # Reset
            self.topViewEveryTimeHeatmap = np.zeros(topViewMap.shape[:2], dtype=np.float32)
            self.everyTimeHeatmap = np.zeros(frame.shape[:2], dtype=np.float32)
            self.currentTime = datetime.datetime.now()
            self.vehicleCenters.clear()
            self.vehicleTopViewCenters.clear()

        topViewEverytimePath = os.path.join('images/derivedImages', 'topView_heatmap.jpg')
        if self.saveImages:
            cv2.imwrite(topViewEverytimePath, topViewMap)
            cv2.imwrite("images/derivedImages/heatmap.jpg", normal_heatmap_frame)
        imagePaths["topView_heatmap"] = topViewEverytimePath
        imagePaths["heatmap"] = "images/derivedImages/heatmap.jpg"

        return {
            "heatmapFrame": "images/derivedImages/heatmap.jpg", 
            "topView_heatmap": "images/derivedImages/topView_heatmap.jpg", 
            "vehicleFrames": vehicleImagesHeatMap, 
            "vehicleTopViewFrames": vehicleImagesTopViewMap
        }