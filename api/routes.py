import os
import cv2
import yaml
import base64
import asyncio
import numpy as np
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# Try importing the global processor
from backend.processor import AnalyticsProcessor

router = APIRouter()

# Global reference to our stream processor (legacy single processor mode)
processor_instance: Optional[AnalyticsProcessor] = None

# Multi-processor registry for concurrent multi-source stream processing
processors_dict: Dict[str, AnalyticsProcessor] = {}

class SourceRequest(BaseModel):
    rtsp_url: str

class StartStreamRequest(BaseModel):
    camera_id: Optional[str] = None
    rtsp_url: Optional[str] = None

class StopStreamRequest(BaseModel):
    camera_id: Optional[str] = None

class ConfigSaveRequest(BaseModel):
    camera_id: str
    regions: Dict[str, Any]
    rules: Dict[str, Any]
    rtsp_url: Optional[str] = None
    telegram_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    mongodb_uri: Optional[str] = None
    push_to_mongodb: Optional[bool] = None
    push_to_local_json: Optional[bool] = None
    save_images: Optional[bool] = None
    enable_risk_prediction: Optional[bool] = False

def is_multi_source_enabled() -> bool:
    return os.getenv("ENABLE_MULTI_SOURCE", "False").lower() in ("true", "1")

def get_processor(camera_id: Optional[str] = None) -> Optional[AnalyticsProcessor]:
    global processor_instance
    if not is_multi_source_enabled():
        return processor_instance
    cid = camera_id or os.getenv("SOURCE_ID", "camera_general")
    return processors_dict.get(cid)

def get_camera_source_url(camera_id: str) -> Optional[str]:
    rules_path = "config/traffic_rules.yaml"
    if os.path.exists(rules_path):
        try:
            with open(rules_path, "r") as f:
                rules = yaml.safe_load(f) or {}
                if "cameras" in rules and camera_id in rules["cameras"]:
                    return rules["cameras"][camera_id].get("video_source")
        except Exception:
            pass
    return None

@router.post("/api/capture-frame")
async def capture_frame(request: SourceRequest):
    """
    Grabs a single frame from the video path or RTSP URL and returns it as a Base64-encoded string.
    """
    url = request.rtsp_url.strip()
    if not url:
        raise HTTPException(status_code=400, detail="Invalid stream source URL.")

    # OpenCV Capture
    cap = cv2.VideoCapture(url)
    if not cap.isOpened():
        raise HTTPException(status_code=400, detail=f"Unable to open stream at {url}")

    # Read a frame (try multiple times in case of slow connection/buffering)
    frame = None
    for _ in range(10):
        ret, temp_frame = cap.read()
        if ret and temp_frame is not None:
            frame = temp_frame
            break
        await asyncio.sleep(0.1)

    cap.release()

    if frame is None:
        raise HTTPException(status_code=500, detail="Failed to capture frame from stream source.")

    # Resize to max width 1280 to save network bandwidth and canvas rendering speed
    h, w = frame.shape[:2]
    if w > 1280:
        new_w = 1280
        new_h = int((h / w) * 1280)
        frame = cv2.resize(frame, (new_w, new_h))

    # Convert to base64
    _, jpeg = cv2.imencode('.jpg', frame)
    base64_str = base64.b64encode(jpeg.tobytes()).decode('utf-8')
    
    return {
        "width": frame.shape[1],
        "height": frame.shape[0],
        "image": f"data:image/jpeg;base64,{base64_str}"
    }

@router.get("/api/config")
async def get_config(camera_id: str = "general"):
    """
    Loads region configs and rules from local YAML configuration files.
    """
    camera_id = camera_id.strip() or "general"
    
    # 1. Load regions
    regions = {}
    regions_path = "config/cameraRegions.yaml"
    if os.path.exists(regions_path):
        try:
            with open(regions_path, "r") as f:
                data = yaml.safe_load(f) or {}
                regions = data.get(camera_id, data.get("general", {}))
        except Exception as e:
            print(f"Error reading cameraRegions.yaml: {e}")

    # 2. Load rules
    rules = {}
    rules_path = "config/traffic_rules.yaml"
    if os.path.exists(rules_path):
        try:
            with open(rules_path, "r") as f:
                data = yaml.safe_load(f) or {}
                if is_multi_source_enabled():
                    if "cameras" in data and camera_id in data["cameras"]:
                        rules = data["cameras"][camera_id].get("rules", {})
                    else:
                        rules = data # fallback
                else:
                    rules = data
        except Exception as e:
            print(f"Error reading traffic_rules.yaml: {e}")

    # 3. Load ENV variables for alerts / db
    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID", "")
    mongodb_uri = os.getenv("MONGODB_URI", "")
    push_to_mongodb = os.getenv("PUSH_TO_MONGODB", "False").lower() in ("true", "1")
    push_to_local_json = os.getenv("PUSH_TO_LOCAL_JSON", "False").lower() in ("true", "1")
    save_images = os.getenv("SAVE_IMAGES", "True").lower() in ("true", "1")
    enable_risk_prediction = os.getenv("ENABLE_RISK_PREDICTION", "False").lower() in ("true", "1")

    # 4. Extract lists of cameras if multi-source
    available_cameras = []
    camera_rtsp_url = ""
    if is_multi_source_enabled():
        camera_rtsp_url = get_camera_source_url(camera_id) or ""
        regions_path = "config/cameraRegions.yaml"
        if os.path.exists(regions_path):
            try:
                with open(regions_path, "r") as f:
                    reg_data = yaml.safe_load(f) or {}
                    available_cameras = list(reg_data.keys())
            except Exception:
                pass
        if not available_cameras and os.path.exists(rules_path):
            try:
                with open(rules_path, "r") as f:
                    rules_data = yaml.safe_load(f) or {}
                    if "cameras" in rules_data:
                        available_cameras = list(rules_data["cameras"].keys())
            except Exception:
                pass
        if not available_cameras:
            available_cameras = [camera_id]
    else:
        camera_rtsp_url = os.getenv("RTSP_URL", "")

    return {
        "camera_id": camera_id,
        "regions": regions,
        "rules": rules,
        "rtsp_url": camera_rtsp_url,
        "telegram_token": telegram_token,
        "telegram_chat_id": telegram_chat_id,
        "mongodb_uri": mongodb_uri,
        "push_to_mongodb": push_to_mongodb,
        "push_to_local_json": push_to_local_json,
        "save_images": save_images,
        "enable_risk_prediction": enable_risk_prediction,
        "enable_multi_source": is_multi_source_enabled(),
        "available_cameras": available_cameras
    }

@router.post("/api/config")
async def save_config(request: ConfigSaveRequest):
    """
    Saves region geometries and rules config, and updates local ENV file.
    """
    # 1. Save regions to cameraRegions.yaml
    regions_path = "config/cameraRegions.yaml"
    existing_regions = {}
    if os.path.exists(regions_path):
        try:
            with open(regions_path, "r") as f:
                existing_regions = yaml.safe_load(f) or {}
        except Exception:
            pass

    existing_regions[request.camera_id] = request.regions
    try:
        os.makedirs(os.path.dirname(regions_path), exist_ok=True)
        with open(regions_path, "w") as f:
            yaml.safe_dump(existing_regions, f, default_flow_style=False)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save camera regions: {e}")

    # 2. Save rules to traffic_rules.yaml
    rules_path = "config/traffic_rules.yaml"
    try:
        os.makedirs(os.path.dirname(rules_path), exist_ok=True)
        existing_rules = {}
        if os.path.exists(rules_path):
            with open(rules_path, "r") as f:
                existing_rules = yaml.safe_load(f) or {}
        
        if is_multi_source_enabled():
            if "cameras" not in existing_rules:
                existing_rules = {"cameras": {}}
            if request.camera_id not in existing_rules["cameras"]:
                existing_rules["cameras"][request.camera_id] = {}
            existing_rules["cameras"][request.camera_id]["rules"] = request.rules
            if request.rtsp_url:
                existing_rules["cameras"][request.camera_id]["video_source"] = request.rtsp_url
        else:
            existing_rules = request.rules

        with open(rules_path, "w") as f:
            yaml.safe_dump(existing_rules, f, default_flow_style=False)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save rules: {e}")

    # 3. Update .env variables
    env_path = ".env"
    env_lines = []
    if os.path.exists(env_path):
        try:
            with open(env_path, "r") as f:
                env_lines = f.readlines()
        except Exception:
            pass

    env_vars = {
        "SOURCE_ID": request.camera_id,
        "MONGODB_URI": request.mongodb_uri or "",
        "PUSH_TO_MONGODB": "True" if request.push_to_mongodb else "False",
        "PUSH_TO_LOCAL_JSON": "True" if request.push_to_local_json else "False",
        "SAVE_IMAGES": "True" if request.save_images else "False",
        "ENABLE_RISK_PREDICTION": "True" if request.enable_risk_prediction else "False"
    }
    if request.rtsp_url:
        env_vars["RTSP_URL"] = request.rtsp_url

    # Update or append environment lines
    updated_lines = []
    seen_keys = set()
    for line in env_lines:
        trimmed = line.strip()
        if trimmed and "=" in trimmed and not trimmed.startswith("#"):
            k, v = trimmed.split("=", 1)
            k = k.strip()
            if k in env_vars:
                updated_lines.append(f"{k}={env_vars[k]}\n")
                seen_keys.add(k)
                continue
        updated_lines.append(line)

    for k, v in env_vars.items():
        if k not in seen_keys:
            updated_lines.append(f"{k}={v}\n")

    try:
        with open(env_path, "w") as f:
            f.writelines(updated_lines)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update environmental config: {e}")

    # Reload configurations in OS environment
    for k, v in env_vars.items():
        os.environ[k] = v

    # Reload values inside current processors if running
    if is_multi_source_enabled():
        proc = processors_dict.get(request.camera_id)
        if proc:
            proc.reload_config_values()
    else:
        global processor_instance
        if processor_instance:
            processor_instance.reload_config_values()

    return {"status": "success", "message": "Configuration successfully persistent and reloaded."}

@router.post("/api/stream/start")
async def start_stream(request: Optional[StartStreamRequest] = None):
    """
    Spins up the analytics processor thread.
    """
    global processor_instance, processors_dict
    
    camera_id = (request.camera_id if request else None) or os.getenv("SOURCE_ID", "camera_general")
    rtsp_url = (request.rtsp_url if request else None) or get_camera_source_url(camera_id) or os.getenv("RTSP_URL")
    
    if is_multi_source_enabled():
        if camera_id in processors_dict and processors_dict[camera_id].is_running:
            return {"status": "already_running", "message": f"Processor for {camera_id} is already running."}
        
        proc = AnalyticsProcessor(source_id=camera_id, rtsp_url=rtsp_url)
        proc.reload_config_values()
        success = proc.start()
        if success:
            processors_dict[camera_id] = proc
            return {"status": "started", "message": f"Processor for {camera_id} started successfully."}
        else:
            raise HTTPException(status_code=500, detail=f"Failed to start processor stream for {camera_id}.")
    else:
        if processor_instance is None:
            processor_instance = AnalyticsProcessor()
        
        if processor_instance.is_running:
            return {"status": "already_running", "message": "Processor stream is already running."}
        
        processor_instance.reload_config_values()
        success = processor_instance.start()
        if success:
            return {"status": "started", "message": "Processor stream started successfully."}
        else:
            raise HTTPException(status_code=500, detail="Failed to start processor stream.")

@router.post("/api/stream/stop")
async def stop_stream(request: Optional[StopStreamRequest] = None):
    """
    Gracefully stops the analytics processor thread.
    """
    global processor_instance, processors_dict
    camera_id = (request.camera_id if request else None) or os.getenv("SOURCE_ID", "camera_general")
    
    if is_multi_source_enabled():
        proc = processors_dict.get(camera_id)
        if proc is None or not proc.is_running:
            return {"status": "not_running", "message": f"Processor for {camera_id} is not currently running."}
        
        success = proc.stop()
        if success:
            if camera_id in processors_dict:
                del processors_dict[camera_id]
            return {"status": "stopped", "message": f"Processor for {camera_id} stopped successfully."}
        else:
            raise HTTPException(status_code=500, detail=f"Failed to stop processor for {camera_id}.")
    else:
        if processor_instance is None or not processor_instance.is_running:
            return {"status": "not_running", "message": "Processor stream is not currently running."}

        success = processor_instance.stop()
        if success:
            return {"status": "stopped", "message": "Processor stream stopped successfully."}
        else:
            raise HTTPException(status_code=500, detail="Failed to stop processor stream.")

@router.get("/api/stream/status")
async def get_stream_status(camera_id: Optional[str] = None):
    """
    Queries real-time telemetry metrics of the active pipeline.
    """
    proc = get_processor(camera_id)
    if proc is None:
        return {"isRunning": False, "frameCount": 0, "fps": 0.0, "activeVehiclesCount": 0}
    return proc.get_status()

@router.get("/api/stream/preview")
async def get_stream_preview(camera_id: Optional[str] = None):
    """
    Returns an MJPEG stream preview of the active video pipeline.
    """
    proc = get_processor(camera_id)

    async def event_generator():
        while True:
            # Yield frame if processor is running
            if proc and proc.is_running and proc.current_preview_frame:
                frame = proc.current_preview_frame
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
            else:
                # Yield a placeholder black image if not running
                black_img = np.zeros((360, 640, 3), dtype=np.uint8)
                msg = f"STREAM STOPPED ({camera_id or 'default'})"
                cv2.putText(black_img, msg, (100, 190), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                _, jpeg = cv2.imencode('.jpg', black_img)
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
            await asyncio.sleep(0.08) # ~12 FPS preview refresh rate

    return StreamingResponse(
        event_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )

@router.get("/api/stream/live-raw")
async def get_stream_live_raw(camera_id: Optional[str] = None):
    """
    Returns an MJPEG stream of the raw configuration source frame shared from the processor.
    """
    proc = get_processor(camera_id)

    async def raw_generator():
        while True:
            # Yield raw frame if processor is running and has frame cached
            if proc and proc.is_running and hasattr(proc, 'current_raw_frame') and proc.current_raw_frame:
                frame = proc.current_raw_frame
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')
            else:
                # Yield a placeholder black image if not running
                black_img = np.zeros((360, 640, 3), dtype=np.uint8)
                msg = f"STREAM OFFLINE ({camera_id or 'default'})"
                cv2.putText(black_img, msg, (100, 190), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                _, jpeg = cv2.imencode('.jpg', black_img)
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
            await asyncio.sleep(0.08) # ~12 FPS preview refresh rate

    return StreamingResponse(
        raw_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )
