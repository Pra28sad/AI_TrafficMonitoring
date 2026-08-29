import cv2
from typing import List, Tuple
from mapperClasses.TrafficDataClasses import Vehicle

def detect(model, # The YOLO model object
            frame, # Input image frame
            logs: bool, # Verbosity flag for model.track
            target_classes: List[str] = ["car", "truck", "bus", "motorcycle", "bicycle"], # List of class names to detect
            confidence_threshold: float = 0.4
            ) -> List[Vehicle]:
    """
    Detects and tracks vehicles in a frame using a YOLO model,
    filtering for specific target classes.

    Args:
        model: The loaded YOLO model instance (ultralytics).
        frame: The input image frame (numpy array).
        logs: Boolean flag to enable/disable verbose logging from model.track.
        target_classes: A list of strings representing the vehicle classes to detect.

    Returns:
        A list of Vehicle objects for detected objects belonging
        to the target_classes and meeting the confidence threshold.
    """

    # Run YOLO detection and tracking
    results = model.track(frame, persist=True, verbose=logs, conf=confidence_threshold)

    # Ensure results are not empty and contain detections
    if not results or not results[0].boxes:
        return [] # No detections found

    detectionResult = results[0]
    names = model.names # Class names mapping {index: 'name'}
    boxes = detectionResult.boxes # Access bounding box data

    # Extract data for all detections passing the confidence threshold
    cls_indices = boxes.cls.cpu().numpy() if boxes.cls is not None else []
    all_coordinates = boxes.xyxy.cpu().numpy().tolist() if boxes.xyxy is not None else []
    all_confidences = boxes.conf.cpu().numpy().tolist() if boxes.conf is not None else []
    # Handle cases where tracking IDs might not be present
    all_trackerIds = boxes.id.cpu().numpy().tolist() if boxes.id is not None else [-1] * len(cls_indices)

    # --- Filtering Step ---
    vehicles: List[Vehicle] = []
    for i in range(len(cls_indices)):
        class_index = int(cls_indices[i])
        detected_class_name = names[class_index]

        # Check if the detected class is in our target list
        if detected_class_name in target_classes or not target_classes:
            coords = all_coordinates[i]
            center_x = (coords[0] + coords[2]) / 2
            center_y = (coords[1] + coords[3]) / 2
            tracker_id = int(all_trackerIds[i]) if all_trackerIds[i] != -1 else -1

            vehicle = Vehicle(
                vehicleId=tracker_id,
                vehicleType=detected_class_name,
                confidence=float(all_confidences[i]),
                coordinates=coords,
                centers=[center_x, center_y],
                speed=0.0
            )
            vehicles.append(vehicle)

    return vehicles

def visualizeDetections(frame, vehicles: List[Vehicle]):
    for vehicle in vehicles:
        x1, y1, x2, y2 = map(int, vehicle.coordinates)
        label = f"{vehicle.vehicleType} ({vehicle.confidence * 100:.1f}%) ID:{int(vehicle.vehicleId)}"
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
    return frame

def runDetection(modelPath, videoPath):
    from ultralytics import YOLO
    model = YOLO(modelPath)
    cap = cv2.VideoCapture(videoPath)
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        vehicles = detect(model, frame, logs=False)
        frameWithDetections = visualizeDetections(frame, vehicles)
        cv2.imshow("Detections", frameWithDetections)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    runDetection('weights/yolov8s.pt', 'videos/traffic.mp4')
