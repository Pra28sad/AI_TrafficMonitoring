import gc
import json
import os
import sys
import time
import subprocess
import threading
import select
import warnings
import shutil
import ssl
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from typing import List, Tuple, Dict, Any, Optional

import cv2
import numpy as np
import yaml
from dotenv import load_dotenv

# Ensure root path is in sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Import local backend models
from mapperClasses.TrafficDataClasses import Vehicle, TrafficEvent
from backend.detections import detect
from backend.MotionTracker import MotionTracker
from backend.DirectionTracker import DirectionTracker
from backend.RegionMappingEngine import RegionMappingEngine
from backend.RuleEngine import RuleEngine
from backend.RuleManager import RuleManager
from backend.StationaryVehicleDetector import StationaryVehicleDetector
from backend.NearMissDetector import NearMissDetector
from backend.AccidentDetector import AccidentDetector
from backend.TrafficAnalyticsLayer import TrafficAnalyticsLayer
from backend.risk_predictor import TrafficRiskPredictor
from backend.ExplainableAI import TrafficRiskExplainer
from backend.TelegramAlertEngine import TelegramAlertEngine
from backend.PowerBiExporter import PowerBiExporter
from backend.TrailMap import TrailMap
from backend.heatMap import Heatmap

# Utility and DB Imports
from db.mongo_client import get_mongo_collection
from utils.thingsBoardFunctionalities import ThingsboardOperations
from utils.drawPolygons import draw_regions

class AnalyticsProcessor:
    def __init__(self, source_id: Optional[str] = None, rtsp_url: Optional[str] = None):
        load_dotenv(override=True)
        self.sourceId: str = source_id or os.getenv("SOURCE_ID", "traffic_edge_node_01")
        self.rtsp_url_override = rtsp_url
        self.croppedImagesPath: str = "images/croppedImages"
        self.last_inserted_time = datetime.now()
        self.last_changed_time = time.time()
        self.is_running = False
        self.thread: Optional[threading.Thread] = None

        # Live telemetry state for UI status reports
        self.status_lock = threading.Lock()
        self.fps = 0.0
        self.frameCount = 0
        self.activeVehiclesCount = 0
        self.riskScore = 0.0
        self.riskLevel = "Low"
        self.explanation_str = "No risks detected."
        self.last_events: List[Dict[str, Any]] = []
        self.current_preview_frame: Optional[bytes] = None
        self.error_message: Optional[str] = None
        
        # Load ThingsBoard credentials
        environment = os.getenv("env", "dev").lower()
        if environment == "dev":
            self.thingsBoardBaseUri = os.getenv("DEV_BASE_URL")
            self.thingsBoardUsername = os.getenv("DEV_USERNAME")
            self.thingsBoardPassword = os.getenv("DEV_PASSWORD")
            self.thingsBoardDeviceID = os.getenv("DEV_DEVICE_ID")
        else:
            self.thingsBoardBaseUri = os.getenv("PROD_BASE_URL")
            self.thingsBoardUsername = os.getenv("PROD_USERNAME")
            self.thingsBoardPassword = os.getenv("PROD_PASSWORD")
            self.thingsBoardDeviceID = os.getenv("PROD_DEVICE_ID")

        try:
            with open("deviceDetails.yaml", "r") as yaml_file:
                deviceDetails = yaml.safe_load(yaml_file)
                self.thingsBoardDeviceName = deviceDetails.get('name')
                self.thingsBoardDeviceID = self.thingsBoardDeviceID or deviceDetails.get('id', {}).get('id')
        except Exception as e:
            print(f"Error loading device details from yaml: {e}")
            self.thingsBoardDeviceName = None 
            self.thingsBoardDeviceID = None

        # Initialize ThingsBoard client
        self.thingsBoardOperations = ThingsboardOperations(
            self.thingsBoardBaseUri, 
            self.thingsBoardUsername, 
            self.thingsBoardPassword, 
            self.thingsBoardDeviceID, 
            self.sourceId
        )
        
        # Fetch initial configurations
        try:
            self.config = self.thingsBoardOperations.getConfig()
            if not isinstance(self.config, dict):
                self.config = {}
        except Exception as e:
            print(f"Failed to retrieve configuration from ThingsBoard: {e}")
            self.config = {}

        # Load configs
        self.reload_config_values()

        # Ingestion stream setup
        self.cap: Optional[cv2.VideoCapture] = None
        self._shared_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix='SharedWorker')
        self.current_raw_frame: Optional[bytes] = None
        self.active_vehicles: List[Dict[str, Any]] = []

    def reload_config_values(self):
        def get_config_val(key: str, env_name: str, default: Any, val_type: type = str) -> Any:
            val = os.getenv(env_name)
            if val is not None:
                if val_type == bool:
                    return val.lower() in ("true", "1", "yes")
                if val_type == list:
                    try:
                        return [s.strip() for s in val.split(",") if s.strip()]
                    except Exception:
                        pass
                try:
                    return val_type(val)
                except ValueError:
                    pass
            tb_val = self.config.get(key)
            if tb_val is not None:
                if val_type == bool:
                    return str(tb_val).lower() in ("true", "1", "yes")
                if val_type == list:
                    if isinstance(tb_val, list):
                        return tb_val
                    try:
                        return [s.strip() for s in str(tb_val).split(",") if s.strip()]
                    except Exception:
                        pass
                try:
                    return val_type(tb_val)
                except ValueError:
                    pass
            return default

        self.yoloModelName = get_config_val("yoloModelName", "YOLO_MODEL_NAME", "weights/yolov8s.pt", str)
        self.targetClasses = get_config_val("targetClasses", "TARGET_CLASSES", ["car", "truck", "bus", "motorcycle", "bicycle"], list)

        self.rtspUrl = self.rtsp_url_override or get_config_val("rtspUrl", "RTSP_URL", "videos/traffic.mp4", str)
        self.frame_width = get_config_val("frameWidth", "FRAME_WIDTH", 1280, int) # Defaulted to 1280 for performance
        self.frame_height = get_config_val("frameHeight", "FRAME_HEIGHT", 720, int) # Defaulted to 720
        self.ffmpeg_frame_rate = get_config_val("ffmpegFrameRate", "FFMPEG_FRAME_RATE", 10, int)
        self.maxRetries = get_config_val("maxRetries", "MAX_RETRIES", 5, int)
        self.retryDelay = get_config_val("retryDelay", "RETRY_DELAY", 5, int)
        self.skipFrames = get_config_val("skipFrames", "SKIP_FRAMES", 0, int)
        self.areaOverlapThreshold = get_config_val("areaOverlapThreshold", "AREA_OVERLAP_THRESHOLD", 5.0, float)
        self.configReloadInterval = get_config_val("configReloadInterval", "CONFIG_RELOAD_INTERVAL", 60, int)
        self.trailMapInterval = get_config_val("trailMapInterval", "TRAIL_MAP_INTERVAL", 3600, int)
        self.motionTrackerThreshold = get_config_val("motionTrackerThreshold", "MOTION_TRACKER_THRESHOLD", 5, int)
        
        self.pushToMongo = get_config_val("pushToMongoDB", "PUSH_TO_MONGODB", False, bool)
        self.mongoDbUri = get_config_val("mongoDbUri", "MONGODB_URI", "")
        self.mongoDbDatabase = get_config_val("mongoDbDatabase", "MONGODB_DATABASE", "traffic_db")
        self.mongoDbCollectionName = get_config_val("mongoDbCollection", "MONGODB_COLLECTION", "telemetry")

        self.pushToLocalJson = get_config_val("pushToLocalJson", "PUSH_TO_LOCAL_JSON", False, bool)
        self.localJsonPath = get_config_val("localJsonPath", "LOCAL_JSON_PATH", "outputs/telemetry_records.json", str)

        self.pushToThingsBoard = get_config_val("pushToThingsboard", "PUSH_TO_THINGSBOARD", False, bool) # Defaults to False if MongoDB is preferred
        self.saveOriginalFrame = get_config_val("saveOriginalFrame", "SAVE_ORIGINAL_FRAME", True, bool)
        self.saveImages = get_config_val("saveImages", "SAVE_IMAGES", False, bool)
        self.cameraViewMappingCoordinates = get_config_val("cameraViewMappingCoordinates", "CAMERA_VIEW_MAPPING", None, list)
        self.birdEyeViewMappingCoordinates = get_config_val("birdEyeViewMappingCoordinates", "BIRD_EYE_VIEW_MAPPING", None, list)
        self.debugDrawPolygons = get_config_val("debugDrawPolygons", "DEBUG_DRAW_POLYGONS", True, bool)
        self.enableRiskPrediction = get_config_val("enableRiskPrediction", "ENABLE_RISK_PREDICTION", False, bool)

        # Dynamic Engine Reconfiguration Loading
        self.sourceId = os.getenv("SOURCE_ID", self.sourceId)

        # Load Regions & Boundaries
        self.boundaries = None
        self.regions = None
        
        # 1. Try to load from cameraRegions.yaml first
        if os.path.exists("config/cameraRegions.yaml"):
            try:
                camera_id = self.sourceId or "general"
                with open("config/cameraRegions.yaml", "r") as f:
                    regions_yaml = yaml.safe_load(f)
                    camera_config = regions_yaml.get(camera_id, regions_yaml.get("general", {}))
                    if camera_config:
                        self.boundaries = camera_config.get("boundaries", [[0, 0], [1280, 0], [1280, 720], [0, 720]])
                        self.regions = {k: v for k, v in camera_config.items() if k != "boundaries"}
            except Exception as e:
                print(f"Error loading boundaries/regions from yaml: {e}")
                
        # 2. Fall back to self.config if yaml didn't load them
        if not self.boundaries or not self.regions:
            self.boundaries = self.config.get("boundaries", [[0, 0], [1280, 0], [1280, 720], [0, 720]])
            self.regions = self.config.get("regions", {})

        # Load or Re-load Telegram alert configurations
        try:
            self.telegram_alerts = TelegramAlertEngine()
        except Exception as e:
            print(f"Error reloading Telegram alerting engine: {e}")

        # Update YOLO classes in case they changed
        if hasattr(self, 'detectionModel') and self.detectionModel:
            try:
                self.detectionModel.set_classes(self.targetClasses)
            except Exception as e:
                print(f"Error resetting classes on YOLO-World model: {e}")

        # Initialize Sub-engines if not already created
        if not hasattr(self, 'motion_tracker') or self.motion_tracker is None:
            self.motion_tracker = MotionTracker(fps=float(self.ffmpeg_frame_rate))
            
        if not hasattr(self, 'direction_tracker') or self.direction_tracker is None:
            self.direction_tracker = DirectionTracker()
            
        if not hasattr(self, 'region_mapping') or self.region_mapping is None:
            self.region_mapping = RegionMappingEngine(config_path="config/cameraRegions.yaml")
        else:
            try:
                self.region_mapping.load_regions()
            except Exception as e:
                print(f"Error reloading RegionMappingEngine configurations: {e}")
                
        # Rule Engines & Incident Detectors
        if not hasattr(self, 'rule_manager') or self.rule_manager is None:
            self.rule_manager = RuleManager(rules_config_path="config/traffic_rules.yaml")
        else:
            try:
                self.rule_manager = RuleManager(rules_config_path="config/traffic_rules.yaml")
            except Exception as e:
                print(f"Error reloading RuleManager configurations: {e}")
                
        if not hasattr(self, 'stationary_detector') or self.stationary_detector is None:
            self.stationary_detector = StationaryVehicleDetector(default_duration_seconds=15.0)
            
        if not hasattr(self, 'near_miss_detector') or self.near_miss_detector is None:
            self.near_miss_detector = NearMissDetector(ttc_threshold_seconds=1.5, distance_threshold_pixels=150.0)
            
        if not hasattr(self, 'accident_detector') or self.accident_detector is None:
            self.accident_detector = AccidentDetector(iou_threshold=0.35, sudden_stop_threshold=120.0)
            
        if not hasattr(self, 'analytics_layer') or self.analytics_layer is None:
            self.analytics_layer = TrafficAnalyticsLayer()
            
        if self.enableRiskPrediction:
            if not hasattr(self, 'risk_predictor') or self.risk_predictor is None:
                self.risk_predictor = TrafficRiskPredictor(model_type="xgboost", weights_dir="weights")
                
            if not hasattr(self, 'risk_explainer') or self.risk_explainer is None:
                self.risk_explainer = TrafficRiskExplainer(model=self.risk_predictor.model)
        else:
            self.risk_predictor = None
            self.risk_explainer = None
            
        if not hasattr(self, 'powerbi_exporter') or self.powerbi_exporter is None:
            self.powerbi_exporter = PowerBiExporter()
            
        
# MongoDB Setup
        self.mongoDbCollection = None
        if self.pushToMongo:
            self.mongoDbCollection = get_mongo_collection(self.mongoDbUri, self.mongoDbDatabase, self.mongoDbCollectionName)

        # Matplotlib visualization helpers
        if self.cameraViewMappingCoordinates and self.birdEyeViewMappingCoordinates:
            self.heatMap = Heatmap(intervalSeconds=self.trailMapInterval, cameraView=self.cameraViewMappingCoordinates, birdView=self.birdEyeViewMappingCoordinates, saveImages=self.saveImages)
            self.trailMap = TrailMap(self.trailMapInterval, cameraView=self.cameraViewMappingCoordinates, birdView=self.birdEyeViewMappingCoordinates, saveImages=self.saveImages)
        else:
            self.heatMap = Heatmap(intervalSeconds=self.trailMapInterval, saveImages=self.saveImages)
            self.trailMap = TrailMap(self.trailMapInterval, saveImages=self.saveImages)

        # Lazy load YOLO/YOLO-World using configurable properties
        if not hasattr(self, 'detectionModel') or self.detectionModel is None or getattr(self, '_loadedModelName', None) != self.yoloModelName:
            is_yolo_world = "world" in self.yoloModelName.lower()
            if is_yolo_world:
                from ultralytics import YOLOWorld
                print(f"Loading YOLO-World model: {self.yoloModelName}")
                self.detectionModel = YOLOWorld(self.yoloModelName)
                self._loadedModelName = self.yoloModelName
                self.detectionModel.set_classes(self.targetClasses)
                self._loadedTargetClasses = list(self.targetClasses)
            else:
                from ultralytics import YOLO
                print(f"Loading standard YOLO model: {self.yoloModelName}")
                self.detectionModel = YOLO(self.yoloModelName)
                self._loadedModelName = self.yoloModelName
                self._loadedTargetClasses = list(self.targetClasses)
        else:
            is_yolo_world = "world" in self.yoloModelName.lower()
            if is_yolo_world and hasattr(self.detectionModel, "set_classes") and getattr(self, '_loadedTargetClasses', None) != self.targetClasses:
                try:
                    print(f"Updating classes on YOLO-World model: {self.targetClasses}")
                    self.detectionModel.set_classes(self.targetClasses)
                    self._loadedTargetClasses = list(self.targetClasses)
                except Exception as e:
                    print(f"Error resetting classes on YOLO-World model: {e}")
        self.detectionDebugLogs = False

        # Load environment variables for Telegram dynamic summary
        self.telegram_summary_interval = get_config_val("telegramSummaryInterval", "TELEGRAM_SUMMARY_INTERVAL", 0, int)
        if not hasattr(self, 'last_telegram_summary_time'):
            self.last_telegram_summary_time = time.time()

        # Load environment variables for Telegram accident alerting cooldown
        self.telegram_accident_cooldown = get_config_val("telegramAccidentCooldown", "TELEGRAM_ACCIDENT_COOLDOWN", 300, int)
        if not hasattr(self, 'last_accident_alert_time'):
            self.last_accident_alert_time = 0.0

        # Load custom DL accident detection model if best.pt exists
        if not hasattr(self, 'accidentModel') or self.accidentModel is None:
            accident_weights = r"training_results/best.pt"
            if os.path.exists(accident_weights):
                try:
                    from ultralytics import YOLO
                    print(f"Loading custom DL accident model weights from {accident_weights}...")
                    self.accidentModel = YOLO(accident_weights)
                    self.alerted_accident_track_ids = set()
                except Exception as e:
                    print(f"Failed to load custom DL accident model {accident_weights}: {e}")
                    self.accidentModel = None
            else:
                self.accidentModel = None

    def start(self) -> bool:
        if self.is_running:
            return True
        self.is_running = True
        self.thread = threading.Thread(target=self.processStream, daemon=True)
        self.thread.start()
        return True

    def stop(self) -> bool:
        if not self.is_running:
            return True
        self.is_running = False
        if self.thread:
            self.thread.join(timeout=5)
            self.thread = None
        self._terminate_ffmpeg_stream()
        return True

    def get_status(self) -> Dict[str, Any]:
        with self.status_lock:
            occupancies = {}
            if hasattr(self, 'region_mapping') and self.region_mapping is not None:
                occupancies = self.region_mapping.get_occupancies(self.sourceId)
            
            region_types = {}
            if hasattr(self, 'rule_manager') and self.rule_manager is not None:
                region_types = self.rule_manager.engine.rules.get("region_types", {})
            parking_counts = {r: count for r, count in occupancies.items() if region_types.get(r) == "parking"}
            gate_counts = getattr(self.rule_manager, 'gate_counts', {}) if hasattr(self, 'rule_manager') else {}
            
            return {
                "isRunning": self.is_running,
                "fps": round(self.fps, 2),
                "frameCount": self.frameCount,
                "activeVehiclesCount": self.activeVehiclesCount,
                "riskScore": round(self.riskScore, 2),
                "riskLevel": self.riskLevel,
                "riskExplanations": self.explanation_str,
                "lastEvents": self.last_events[-10:], # last 10 events
                "errorMessage": self.error_message,
                "regionOccupancies": occupancies,
                "activeVehicles": getattr(self, 'active_vehicles', []),
                "gateCounts": gate_counts,
                "parkingCounts": parking_counts
            }

    def _drain_stderr(self):
        pass

    def _terminate_ffmpeg_stream(self):
        if hasattr(self, 'cap') and self.cap is not None:
            print("Releasing VideoCapture source...")
            try:
                self.cap.release()
            except Exception as e:
                print(f"Error releasing VideoCapture: {e}")
            finally:
                self.cap = None

    def processStream(self) -> None:
        self.frameCount = 0
        loop_start_time = time.time()
        
        print(f"Opening VideoCapture stream: {self.rtspUrl}")
        self.cap = cv2.VideoCapture(self.rtspUrl)
        
        while self.is_running:
            if not self.cap or not self.cap.isOpened():
                print("VideoCapture is not running. Reconnecting...")
                self.cap = cv2.VideoCapture(self.rtspUrl)
                if not self.cap or not self.cap.isOpened():
                    time.sleep(self.retryDelay)
                    continue

            frame_start_time = time.time()
            ret, frame = self.cap.read()
            if not ret or frame is None:
                # If local file, loop it
                if not self.rtspUrl.startswith("rtsp://") and not self.rtspUrl.startswith("http://"):
                    print("Local video file ended. Reopening capture to loop...")
                    self.cap.release()
                    self.cap = cv2.VideoCapture(self.rtspUrl)
                    import gc
                    gc.collect()
                    continue
                else:
                    print("RTSP stream disconnected. Reconnecting...")
                    self._terminate_ffmpeg_stream()
                    time.sleep(self.retryDelay)
                    continue

            # Ensure uniform frame dimensions for ROI and analytics mapping
            if frame.shape[1] != self.frame_width or frame.shape[0] != self.frame_height:
                frame = cv2.resize(frame, (self.frame_width, self.frame_height))

            # Encode raw frame (without overlays) for streaming preview
            try:
                _, raw_jpeg = cv2.imencode('.jpg', cv2.resize(frame, (640, 360)))
                self.current_raw_frame = raw_jpeg.tobytes()
            except Exception as e:
                print(f"Error encoding raw frame: {e}")

            timestamp_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            epochTime = int(time.time())

            # Perform vehicle detection
            vehicles: List[Vehicle] = detect(
                self.detectionModel, 
                frame, 
                self.detectionDebugLogs,
                target_classes=self.targetClasses
            )

            # Perform custom DL accident detection if model loaded
            if hasattr(self, 'accidentModel') and self.accidentModel is not None:
                try:
                    acc_results = self.accidentModel.track(frame, persist=True, verbose=False, conf=0.4)
                    if acc_results and acc_results[0].boxes is not None:
                        acc_boxes = acc_results[0].boxes
                        acc_cls = acc_boxes.cls.cpu().numpy() if acc_boxes.cls is not None else []
                        acc_ids = acc_boxes.id.cpu().numpy().tolist() if acc_boxes.id is not None else [-1] * len(acc_cls)
                        acc_coords = acc_boxes.xyxy.cpu().numpy().tolist() if acc_boxes.xyxy is not None else []
                        acc_conf = acc_boxes.conf.cpu().numpy().tolist() if acc_boxes.conf is not None else []

                        for idx_c, c_val in enumerate(acc_cls):
                            if int(c_val) == 1:  # class 1 is 'accident'
                                track_id = int(acc_ids[idx_c]) if acc_ids[idx_c] != -1 else -1
                                if track_id == -1 or track_id not in self.alerted_accident_track_ids:
                                    # Check accident alert cooldown
                                    current_time = time.time()
                                    if current_time - self.last_accident_alert_time >= self.telegram_accident_cooldown:
                                        self.last_accident_alert_time = current_time
                                        
                                        if track_id != -1:
                                            self.alerted_accident_track_ids.add(track_id)
                                        coords = acc_coords[idx_c]
                                        center_x = (coords[0] + coords[2]) / 2.0
                                        center_y = (coords[1] + coords[3]) / 2.0
                                        loc_str = f"[{center_x:.1f}, {center_y:.1f}]"
                                        
                                        dl_event = TrafficEvent(
                                            eventId=f"DL-ACC-{int(time.time())}-{track_id}",
                                            eventType="Accident",
                                            timestamp=timestamp_str,
                                            location=loc_str,
                                            severity="Critical",
                                            description=f"Accident detected by Custom DL Model (Conf: {acc_conf[idx_c]:.2f})",
                                            vehicleIds=[]
                                        )
                                        
                                        # Render annotated frame with box and label
                                        frame_bytes = None
                                        try:
                                            annotated = frame.copy()
                                            x1, y1, x2, y2 = map(int, coords)
                                            cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 0, 255), 3)
                                            cv2.putText(annotated, f"Accident ({acc_conf[idx_c]:.2f})", (x1, y1 - 10),
                                                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
                                            _, buf = cv2.imencode(".jpg", annotated)
                                            frame_bytes = buf.tobytes()
                                        except Exception as render_err:
                                            print(f"Error drawing/encoding accident frame: {render_err}")
                                            
                                        if self.telegram_alerts:
                                            self.telegram_alerts.send_incident_alert(
                                                dl_event, camera_id=self.sourceId, frame_bytes=frame_bytes
                                            )
                                        
                                    with self.status_lock:
                                        self.last_events.append({
                                            "eventId": dl_event.eventId,
                                            "eventType": dl_event.eventType,
                                            "timestamp": dl_event.timestamp,
                                            "location": dl_event.location,
                                            "severity": dl_event.severity,
                                            "description": dl_event.description
                                        })
                except Exception as e:
                    print(f"Error during custom DL accident detection: {e}")

            # Clean tracker elements
            active_ids = [v.vehicleId for v in vehicles if v.vehicleId != -1]
            self.motion_tracker.cleanExpiredVehicles(active_ids)

            # Update speeds and movement statuses
            for vehicle in vehicles:
                cx, cy = vehicle.centers
                status, speed = self.motion_tracker.updateStatus(vehicle.vehicleId, (cx, cy), vehicle.coordinates)
                vehicle.movementStatus = status
                vehicle.speed = speed
                self.direction_tracker.updateDirection(str(vehicle.vehicleId), (cx, cy), vehicle.coordinates)

            # Update Region Mapper
            self.region_mapping.update_vehicles(vehicles, self.sourceId)

            # Run Incident & Safety Violations Detectors
            stationary_incidents = self.stationary_detector.update(vehicles, time.time())
            histories = {vid: state["positions"] for vid, state in self.motion_tracker.vehicleStates.items()}
            near_miss_incidents = self.near_miss_detector.detect_near_misses(vehicles, histories, fps=self.ffmpeg_frame_rate)
            accident_incidents = self.accident_detector.detect_accidents(vehicles, datetime.now())

            # Log Vehicle Events to Power BI
            for vehicle in vehicles:
                self.powerbi_exporter.log_vehicle_event(
                    vehicle_id=vehicle.vehicleId,
                    event_type="Detection",
                    timestamp=timestamp_str,
                    details=f"Type: {vehicle.vehicleType}, Region: {vehicle.detectedRegion}"
                )

            # Populate active vehicles list for UI telemetry
            active_list = []
            for v in vehicles:
                if v.vehicleId != -1:
                    active_list.append({
                        "vehicleId": v.vehicleId,
                        "vehicleType": v.vehicleType,
                        "confidence": round(float(v.confidence), 2),
                        "speed": round(float(v.speed), 1),
                        "detectedRegion": v.detectedRegion or "boundaries",
                        "movementStatus": v.movementStatus or "Unknown"
                    })
            self.active_vehicles = active_list

            # Feed to RuleEngine
            violations = []
            
            # Wrong-Way, Gates, and Restricted Area Violations
            for vehicle in vehicles:
                if vehicle.vehicleId != -1:
                    # Restricted Area check
                    if vehicle.detectedRegion:
                        re_events = self.rule_manager.evaluate_restricted_entry(vehicle.vehicleId, vehicle.detectedRegion)
                        violations.extend(re_events)
                    
                    state = self.region_mapping.get_vehicle_analytics(vehicle.vehicleId)
                    if state and state.get("transitions"):
                        ww_events = self.rule_manager.evaluate_vehicle_transitions(vehicle.vehicleId, state["transitions"])
                        violations.extend(ww_events)

            # Congestion Violations
            occupancies = self.region_mapping.get_occupancies(self.sourceId)
            for region_id, count in occupancies.items():
                if region_id.startswith("_"):
                    continue
                congestion_events = self.rule_manager.evaluate_region_congestion(region_id, count)
                violations.extend(congestion_events)
                for ev in congestion_events:
                    self.powerbi_exporter.log_congestion_analytics(
                        timestamp=timestamp_str,
                        region_id=region_id,
                        vehicle_count=count,
                        threshold=self.rule_manager.rule_engine.rules.get("congestion", {}).get(region_id, {}).get("threshold", 5),
                        congestion_level=ev.severity
                    )

            # Add incident events
            for incident in stationary_incidents:
                stat_events = self.rule_manager.evaluate_stationary_vehicle(
                    vehicle_id=incident.vehicleId,
                    region_id=incident.regionId,
                    duration_seconds=incident.duration
                )
                violations.extend(stat_events)

            for incident in near_miss_incidents:
                loc_str = f"[{incident.location[0]:.1f}, {incident.location[1]:.1f}]" if incident.location else "Junction"
                nm_events = self.rule_manager.evaluate_near_miss(
                    vehicle_id_1=incident.vehicleId1,
                    vehicle_id_2=incident.vehicleId2,
                    ttc=incident.timeToCollision,
                    distance=incident.distance,
                    location=loc_str
                )
                violations.extend(nm_events)

            for incident in accident_incidents:
                loc_str = f"[{incident.location[0]:.1f}, {incident.location[1]:.1f}]" if incident.location else "Junction"
                acc_events = self.rule_manager.evaluate_accident(
                    vehicle_ids=incident.vehicleIds,
                    iou=incident.overlapIoU,
                    location=loc_str
                )
                violations.extend(acc_events)

            # Process and evaluate new violations
            for event in violations:
                is_new = self.rule_manager.register_and_evaluate_event(event)
                if is_new:
                    # Write to Power BI Event Log
                    self.powerbi_exporter.log_traffic_event(
                        event_id=event.eventId,
                        event_type=event.eventType,
                        timestamp=timestamp_str,
                        location=event.location,
                        severity=event.severity,
                        description=event.description
                    )
                    # Dispatch to Telegram Alert Engine
                    self.telegram_alerts.send_incident_alert(event)
                    
                    # Update live status event list
                    with self.status_lock:
                        self.last_events.append({
                            "eventId": event.eventId,
                            "eventType": event.eventType,
                            "timestamp": event.timestamp,
                            "location": event.location,
                            "severity": event.severity,
                            "description": event.description
                        })

            # Clear resolved events for expired tracks
            self.rule_manager.clear_resolved_events(active_ids)

            # Prepare features for real-time risk predictor model
            features = {
                "traffic_density": float(len(vehicles)),
                "average_speed": float(np.mean([v.speed for v in vehicles]) if vehicles else 45.0),
                "speed_variance": float(np.var([v.speed for v in vehicles]) if vehicles else 5.0),
                "near_miss_count": float(len(near_miss_incidents)),
                "junction_occupancy": float(occupancies.get("R5", 0)),
                "average_travel_time": float(self.region_mapping.get_average_dwell_time("R5")),
                "stationary_count": float(len(self.stationary_detector.stationary_vehicles)),
                "lane_change_count": float(len(self.direction_tracker.direction_vectors))
            }

            # Predict risk using ML Models if enabled
            if self.enableRiskPrediction and self.risk_predictor and self.risk_explainer:
                risk_score, risk_level, proba = self.risk_predictor.predict_risk(features)
                contributions = self.risk_explainer.explain_risk(features)
                
                # Form explanation string (top 3 features)
                sorted_contrib = sorted(contributions.items(), key=lambda item: abs(item[1]), reverse=True)[:3]
                explanation_str = ", ".join([f"{k}: {'+' if v > 0 else ''}{v:.2f}" for k, v in sorted_contrib])
                
                # Telegram Alert for high risk
                if risk_level in ["High", "Critical"] and self.frameCount % 60 == 0:
                    self.telegram_alerts.send_risk_alert(
                        risk_score=risk_score,
                        risk_level=risk_level,
                        camera_id=self.sourceId
                    )
            else:
                risk_score = 0.0
                risk_level = "Low"
                explanation_str = "Risk prediction disabled."

            # Update live state properties
            with self.status_lock:
                self.frameCount += 1
                self.activeVehiclesCount = len(vehicles)
                self.riskScore = risk_score
                self.riskLevel = risk_level
                self.explanation_str = explanation_str
                # Compute actual loop FPS
                elapsed = time.time() - frame_start_time
                self.fps = 1.0 / (elapsed + 1e-6)

            # Compile telemetry dictionary
            current_hour = datetime.now().hour
            is_peak = (7 <= current_hour <= 9) or (16 <= current_hour <= 19)
            telemetry_data = {
                "timestamp": epochTime,
                "currentTime": timestamp_str,
                "sourceId": self.sourceId,
                "overallRiskScore": risk_score,
                "overallRiskLevel": risk_level,
                "riskExplanations": explanation_str,
                "totalVehiclesDetected": len(vehicles),
                "peakHourStatus": "Peak" if is_peak else "Off-Peak",
                "regionOccupancies": occupancies,
                "violationsCount": len(violations)
            }

            # Push telemetry to database/dashboard
            if self.pushToThingsBoard:
                try:
                    self.thingsBoardOperations.pushTelemetry(telemetry_data)
                except Exception as e:
                    print(f"Error pushing to ThingsBoard: {e}")

            if self.pushToMongo and self.mongoDbCollection:
                try:
                    self.mongoDbCollection.insert_one(telemetry_data)
                except Exception as e:
                    print(f"Error pushing to MongoDB: {e}")

            if self.pushToLocalJson:
                try:
                    os.makedirs(os.path.dirname(self.localJsonPath), exist_ok=True)
                    with open(self.localJsonPath, "a") as f:
                        f.write(json.dumps(telemetry_data) + "\n")
                except Exception as e:
                    print(f"Error pushing to Local JSON: {e}")

            # Prepare preview frame with overlays
            annotated_frame = frame.copy()
            if self.debugDrawPolygons:
                annotated_frame = draw_regions(annotated_frame, self.regions, occupancies=occupancies)
            for vehicle in vehicles:
                x1, y1, x2, y2 = map(int, vehicle.coordinates)
                label = f"ID:{vehicle.vehicleId} | {vehicle.vehicleType}"
                color = (0, 255, 0)
                # Draw bounding box
                cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
                # Form backdrop badge
                (w, h), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
                ty = max(y1, h + 15)
                cv2.rectangle(annotated_frame, (x1, ty - h - 10), (x1 + w + 10, ty + baseline - 5), color, -1)
                # Contrast label text inside badge
                cv2.putText(annotated_frame, label, (x1 + 5, ty - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 2, cv2.LINE_AA)
            
            # Risk overlay
            risk_label = f"Risk: {risk_level} ({risk_score:.2f})"
            r_color = (0, 0, 255) if risk_level in ["High", "Critical"] else (0, 255, 0)
            (w, h), baseline = cv2.getTextSize(risk_label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
            cv2.rectangle(annotated_frame, (15, 15), (20 + w + 10, 20 + h + 15), (15, 15, 15), -1)
            cv2.rectangle(annotated_frame, (15, 15), (20 + w + 10, 20 + h + 15), r_color, 1)
            cv2.putText(annotated_frame, risk_label, (25, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.7, r_color, 2, cv2.LINE_AA)

            _, jpeg = cv2.imencode('.jpg', cv2.resize(annotated_frame, (640, 360)))
            self.current_preview_frame = jpeg.tobytes()

            # Periodic Telegram Analytics Summary Dispatch
            if getattr(self, 'telegram_summary_interval', 0) > 0 and self.telegram_alerts:
                time_since_summary = time.time() - self.last_telegram_summary_time
                if time_since_summary >= self.telegram_summary_interval:
                    self.last_telegram_summary_time = time.time()
                    try:
                        region_details = []
                        for rid, count in occupancies.items():
                            if not rid.startswith("_"):
                                region_details.append(f"• {rid}: `{count} vehicles`")
                        region_txt = "\n".join(region_details) if region_details else "• None"
                        
                        summary_msg = (
                            f"📊 *Traffic Analytics Periodic Summary (Camera: {self.sourceId})*\n"
                            f"• *Active Vehicles currently detected:* `{len(vehicles)}`\n"
                            f"• *Current Risk Level:* `{risk_level}` (Score: `{risk_score:.2f}`)\n"
                            f"• *Accumulated frame count:* `{self.frameCount}`\n"
                            f"• *Current Pipeline processing rate:* `{self.fps:.1f} FPS`\n\n"
                            f"📍 *Region Occupancy:*\n{region_txt}\n\n"
                            f"🚨 *Total incident violations registered in session:* `{len(self.last_events)}`"
                        )
                        self.telegram_alerts.send_alert_async(summary_msg)
                    except Exception as ex:
                        print(f"Error compiling/sending periodic Telegram summary: {ex}")

            # Enforce pipeline frame interval pacing
            processing_time = time.time() - frame_start_time
            sleep_time = max(0.0, (1.0 / self.ffmpeg_frame_rate) - processing_time)
            time.sleep(sleep_time)
        
        # Cleanup
        self._terminate_ffmpeg_stream()
