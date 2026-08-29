from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any, Union

class TrafficCamera(BaseModel):
    cameraId: str
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    streamUrl: Optional[str] = None
    frameWidth: int = 1920
    frameHeight: int = 1080

class Vehicle(BaseModel):
    vehicleId: int
    vehicleType: str  # car, truck, bus, motorcycle, bicycle
    confidence: float
    coordinates: List[float]  # [x1, y1, x2, y2]
    centers: List[float]  # [cx, cy]
    speed: float = 0.0
    projectedCoordinates: Optional[List[float]] = None
    detectedRegion: Optional[str] = None
    movementStatus: Optional[str] = None  # Moving, Static

class VehicleTrack(BaseModel):
    vehicleId: int
    vehicleType: str
    bboxHistory: List[List[float]] = Field(default_factory=list)
    centerHistory: List[List[float]] = Field(default_factory=list)
    speedHistory: List[float] = Field(default_factory=list)
    timestamps: List[str] = Field(default_factory=list)

class Trajectory(BaseModel):
    vehicleId: int
    startPoint: List[float]
    endPoint: List[float]
    startTime: str
    endTime: str
    duration: float
    averageSpeed: float

class Region(BaseModel):
    regionId: str
    name: str
    polygon: List[List[float]]
    type: Optional[str] = "junction"  # entry, exit, junction, lane

class RegionEvent(BaseModel):
    eventId: str
    vehicleId: int
    vehicleType: str
    regionId: str
    eventType: str  # entry, exit
    timestamp: str

class TrafficEvent(BaseModel):
    eventId: str
    eventType: str  # Accident, Wrong Way, Congestion, Stationary Vehicle, Near Miss, High Risk
    timestamp: str
    location: Optional[str] = None
    severity: str  # Low, Medium, High, Critical
    description: str
    vehicleIds: List[int] = Field(default_factory=list)

class CongestionEvent(BaseModel):
    regionId: str
    vehicleCount: int
    threshold: int
    congestionLevel: str

class NearMissEvent(BaseModel):
    vehicleId1: int
    vehicleId2: int
    timeToCollision: float
    relativeSpeed: float
    distance: float
    location: List[float]
    severity: str

class AccidentEvent(BaseModel):
    vehicleIds: List[int]
    location: List[float]
    overlapIoU: float
    severity: str
    timestamp: str

class StationaryVehicleEvent(BaseModel):
    vehicleId: int
    regionId: str
    startTime: str
    endTime: Optional[str] = None
    duration: float  # seconds

class TrafficRisk(BaseModel):
    timestamp: str
    riskScore: float
    riskLevel: str  # Low, Medium, High, Critical
    featuresUsed: Dict[str, float]
    shapValues: Dict[str, float]

class TrafficAnalytics(BaseModel):
    sourceId: str
    currentTimestamp: int
    timestamp: str
    trafficVolume: int
    vehicleCounts: Dict[str, int]
    directionDistribution: Dict[str, int]
    averageTravelTime: float
    regionOccupancy: Dict[str, int]
    laneUtilization: Dict[str, float]
    peakHourAnalysis: Dict[str, Any] = Field(default_factory=dict)
    congestionTrends: Dict[str, Any] = Field(default_factory=dict)
    activeEvents: List[TrafficEvent] = Field(default_factory=list)
