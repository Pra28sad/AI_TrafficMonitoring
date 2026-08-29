import os
import cv2
import time
import datetime
import numpy as np
import urllib.parse
from ultralytics import YOLO
from collections import defaultdict
from typing import Dict, List, Tuple, Union, Optional, Any
from utils.imageUtils import getProjectedPoints

class TrailMap:
    def __init__(self, 
                 intervalSeconds=30, 
                 loopVideo: bool = False, 
                 saveVideo: bool = False, 
                 outputPath="images/derivedImages/", 
                 outputVideoName="output.mp4", 
                 topViewMapPath="images/baseImages/map.png", 
                 vehicleLogoPath="images/baseImages/vehicleLogo.jpg", 
                 logoScale=0.2, 
                 trailLength=20, 
                 trailThickness=2, 
                 logoOpacity=1.0, 
                 cameraView: List[Tuple[int, int]] = None, 
                 birdView: List[Tuple[int, int]] = None, 
                 saveImages: bool = True):
        
        self.saveImages = saveImages
        self.vehicleCenters: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
        self.trackHistory: Dict[str, List[Tuple[float, float]]] = defaultdict(list)
        self.topViewHistory: Dict[str, List[Tuple[float, float]]] = defaultdict(list)
        self.cameraView: List[Tuple[int, int]] = cameraView
        self.birdView: List[Tuple[int, int]] = birdView
        self.colorMap: Dict[str, Tuple[int, int, int]] = {}
        self.currentTime = datetime.datetime.now()
        self.intervalTime = datetime.timedelta(seconds=intervalSeconds)
        self.loopVideo = loopVideo
        self.saveVideo = saveVideo if not loopVideo else False
        self.outputPath = outputPath
        self.outputVideoName = outputVideoName
        os.makedirs(self.outputPath, exist_ok=True)
        self.outputVideoPath = os.path.join(self.outputPath, self.outputVideoName)
        self.all_vehicle_frames: Dict[str, np.ndarray] = {} 
        self.all_vehicle_topView_frames: Dict[str, np.ndarray] = {} 
        
        self.topViewMap = cv2.imread(topViewMapPath, cv2.IMREAD_UNCHANGED)
        if self.topViewMap is None:
            # Create a black dummy map if none exists
            self.topViewMap = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(self.topViewMap, "Junction Map", (200, 240), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
            
        self.vehicleLogo = cv2.imread(vehicleLogoPath, cv2.IMREAD_UNCHANGED)
        if self.vehicleLogo is None:
            # Create a simple blue circle as logo fallback
            self.vehicleLogo = np.zeros((50, 50, 3), dtype=np.uint8)
            cv2.circle(self.vehicleLogo, (25, 25), 20, (255, 0, 0), -1)
            
        self.logoScale = logoScale
        self.scaledVehicleLogo = self.scale_logo()
        self.trailLength = trailLength  
        self.trailThickness = trailThickness  
        self.logoOpacity = logoOpacity 

    def scale_logo(self):
        """Scales the vehicle logo to the desired size."""
        width = int(self.vehicleLogo.shape[1] * self.logoScale)
        height = int(self.vehicleLogo.shape[0] * self.logoScale)
        dim = (width, height)
        return cv2.resize(self.vehicleLogo, dim, interpolation=cv2.INTER_AREA)

    def createTrailMap(self, frame: np.ndarray, vehicleIdsList: List[str], vehicleCoordinates: List[Tuple[int, int]]) -> Dict[str, Any]:
        """
        Generates trail map frames (regular and top-view) with vehicle trails and logos.
        """
        flag = False
        self.update_vehicle_tracks(vehicleIdsList, vehicleCoordinates)

        trailFrame = frame.copy()
        overlay = trailFrame.copy()
        topViewMap = self.topViewMap.copy()
        topViewOverlay = topViewMap.copy()

        for vehicleId, track, topViewTrack in self.get_vehicle_data():
            if vehicleId != "identifying vehicle":
                # Draw trail on trailFrame
                points = np.array(track, dtype=np.int32).reshape((-1, 1, 2))
                if vehicleId not in self.colorMap:
                    self.colorMap[vehicleId] = (0, 255, 0)

                if len(points) > self.trailLength:
                    cv2.polylines(trailFrame, [points[-self.trailLength:]], isClosed=False, color=(0, 255, 0), thickness=self.trailThickness)
                    cv2.polylines(overlay, [points[:-self.trailLength]], isClosed=False, color=(0,0,0), thickness=self.trailThickness)
                else:
                    cv2.polylines(trailFrame, [points], isClosed=False, color=(0, 255, 0), thickness=self.trailThickness)

                cv2.addWeighted(overlay, 0.5, trailFrame, 0.5, 0, trailFrame)

                # Draw trail on topViewMap
                topViewPoints = np.array(topViewTrack, dtype=np.int32).reshape((-1, 1, 2))
                if vehicleId not in self.colorMap:
                    self.colorMap[vehicleId] = (0, 255, 0)

                if len(topViewPoints) > self.trailLength:
                    cv2.polylines(topViewMap, [topViewPoints[-self.trailLength:]], isClosed=False, color=(0, 255, 0), thickness=self.trailThickness)
                    cv2.polylines(topViewOverlay, [topViewPoints[:-self.trailLength]], isClosed=False, color=(0,0,0), thickness=self.trailThickness)
                else:
                    cv2.polylines(topViewMap, [topViewPoints], isClosed=False, color=(0, 255, 0), thickness=self.trailThickness)

                cv2.addWeighted(topViewOverlay, 0.5, topViewMap, 0.5, 0, topViewMap)

                # Place logo on topViewMap at the latest position with opacity
                if topViewTrack:
                    x, y = map(int, topViewTrack[-1])  # Latest position
                    logo_x = x - self.scaledVehicleLogo.shape[1] // 2
                    logo_y = y - self.scaledVehicleLogo.shape[0] // 2
                    logo_x = max(0, min(logo_x, topViewMap.shape[1] - self.scaledVehicleLogo.shape[1]))
                    logo_y = max(0, min(logo_y, topViewMap.shape[0] - self.scaledVehicleLogo.shape[0]))

                    logo_img = self.scaledVehicleLogo[:, :, :3]  # Take only BGR channels
                    
                    # Compute alpha values
                    if self.scaledVehicleLogo.shape[2] == 4:
                        alpha_s = self.scaledVehicleLogo[:, :, 3] / 255.0 * self.logoOpacity
                    else:
                        alpha_s = np.ones(logo_img.shape[:2]) * self.logoOpacity
                        
                    alpha_l = 1.0 - alpha_s

                    for c in range(0, 3):
                        topViewMap[logo_y:logo_y+self.scaledVehicleLogo.shape[0], logo_x:logo_x+self.scaledVehicleLogo.shape[1], c] = (
                            alpha_s * logo_img[:, :, c] + 
                            alpha_l * topViewMap[logo_y:logo_y+self.scaledVehicleLogo.shape[0], logo_x:logo_x+self.scaledVehicleLogo.shape[1], c]
                        )

        vehicleFrames: Dict[str, np.ndarray] = {}  
        vehicleTopViewFrames: Dict[str, np.ndarray] = {}  

        for vehicleId, track, topViewTrack in self.get_vehicle_data():
            vehicleTrailFrame = frame.copy()
            vehicleOverlay = vehicleTrailFrame.copy()

            vehicleTopViewMap = self.topViewMap.copy()
            vehicleTopViewOverlay = vehicleTopViewMap.copy()

            points = np.array(track, dtype=np.int32).reshape((-1, 1, 2))
            if vehicleId not in self.colorMap:
                self.colorMap[vehicleId] = (0, 255, 0)

            if len(points) > self.trailLength:
                cv2.polylines(vehicleTrailFrame, [points[-self.trailLength:]], isClosed=False, color=(0, 255, 0), thickness=self.trailThickness)
                cv2.polylines(vehicleOverlay, [points[:-self.trailLength]], isClosed=False, color=(0,0,0), thickness=self.trailThickness)
            else:
                cv2.polylines(vehicleTrailFrame, [points], isClosed=False, color=(0, 255, 0), thickness=self.trailThickness)

            cv2.addWeighted(vehicleOverlay, 0.5, vehicleTrailFrame, 0.5, 0, vehicleTrailFrame)

            # Draw trail on vehicleTopViewMap
            topViewPoints = np.array(topViewTrack, dtype=np.int32).reshape((-1, 1, 2))
            if len(topViewPoints) > self.trailLength:
                cv2.polylines(vehicleTopViewMap, [topViewPoints[-self.trailLength:]], isClosed=False, color=(0, 255, 0), thickness=self.trailThickness)
                cv2.polylines(vehicleTopViewOverlay, [topViewPoints[:-self.trailLength]], isClosed=False, color=(0,0,0), thickness=self.trailThickness)
            else:
                cv2.polylines(vehicleTopViewMap, [topViewPoints], isClosed=False, color=(0, 255, 0), thickness=self.trailThickness)

            cv2.addWeighted(vehicleTopViewOverlay, 0.5, vehicleTopViewMap, 0.5, 0, vehicleTopViewMap)

            # Place logo
            if topViewTrack:
                x, y = map(int, topViewTrack[-1])
                logo_x = x - self.scaledVehicleLogo.shape[1] // 2
                logo_y = y - self.scaledVehicleLogo.shape[0] // 2
                logo_x = max(0, min(logo_x, vehicleTopViewMap.shape[1] - self.scaledVehicleLogo.shape[1]))
                logo_y = max(0, min(logo_y, vehicleTopViewMap.shape[0] - self.scaledVehicleLogo.shape[0]))

                logo_img = self.scaledVehicleLogo[:, :, :3]
                if self.scaledVehicleLogo.shape[2] == 4:
                    alpha_s = self.scaledVehicleLogo[:, :, 3] / 255.0 * self.logoOpacity
                else:
                    alpha_s = np.ones(logo_img.shape[:2]) * self.logoOpacity
                alpha_l = 1.0 - alpha_s

                for c in range(0, 3):
                    vehicleTopViewMap[logo_y:logo_y+self.scaledVehicleLogo.shape[0], logo_x:logo_x+self.scaledVehicleLogo.shape[1], c] = (
                        alpha_s * logo_img[:, :, c] + 
                        alpha_l * vehicleTopViewMap[logo_y:logo_y+self.scaledVehicleLogo.shape[0], logo_x:logo_x+self.scaledVehicleLogo.shape[1], c]
                    )

            vehicleFrames[vehicleId] = vehicleTrailFrame  
            vehicleTopViewFrames[vehicleId] = vehicleTopViewMap  
    
        vehicleImagesTrailMap = {}
        vehicleImagesTopViewMap = {}
        
        if datetime.datetime.now() - self.currentTime > self.intervalTime:
            flag = True
            for vehicleId, vehicleFrame in vehicleFrames.items():
                if vehicleId != "status":
                    imageName = f'{vehicleId}_trailMap.jpg'
                    imagePath = os.path.join(self.outputPath, imageName)
                    cv2.imwrite(imagePath, vehicleFrame)
                    vehicleImagesTrailMap[vehicleId] = imagePath

            for vehicleId, vehicleFrame in vehicleTopViewFrames.items():
                if vehicleId != "status":
                    imageName = f'{vehicleId}_topViewMap.jpg'
                    imagePath = os.path.join(self.outputPath, imageName)
                    cv2.imwrite(imagePath, vehicleFrame)
                    vehicleImagesTopViewMap[vehicleId] = imagePath

            self.currentTime = datetime.datetime.now()
            self.trackHistory.clear()
            self.topViewHistory.clear()

        if self.saveImages:  
            debugImagePath = os.path.join(self.outputPath, "trailPath.jpg")
            debugTopViewPath = os.path.join(self.outputPath, "topView.jpg")
            cv2.imwrite(debugImagePath, trailFrame)
            cv2.imwrite(debugTopViewPath, topViewMap)

        return {
            "trailFrame": os.path.join(self.outputPath, "trailPath.jpg"), 
            "topViewMap": os.path.join(self.outputPath, "topView.jpg"), 
            "vehicleFrames": vehicleImagesTrailMap, 
            "vehicleTopViewFrames": vehicleImagesTopViewMap,
            "flag": flag
        }

    def update_vehicle_tracks(self, vehicleIds: List[str], vehicleCoordinates: List[Tuple[int, int]]):
        for vehicleId, coordinate in zip(vehicleIds, vehicleCoordinates):
            x1, y1, x2, y2 = coordinate
            x = (x1 + x2) / 2
            y = (y1 + y2) / 2

            self.trackHistory[vehicleId].append((float(x), float(y)))
            
            projectedPoints = getProjectedPoints([[x, y]], self.cameraView, self.birdView)
            if projectedPoints:
                px, py = projectedPoints[0]
                self.topViewHistory[vehicleId].append((float(px), float(py)))

    def get_vehicle_data(self):
        for vehicleId in list(self.trackHistory.keys()):
            track = self.trackHistory[vehicleId]
            topViewTrack = self.topViewHistory[vehicleId]
            yield vehicleId, track, topViewTrack