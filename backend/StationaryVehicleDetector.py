from typing import Dict, List, Tuple, Optional, Any
from datetime import datetime, timedelta
from mapperClasses.TrafficDataClasses import StationaryVehicleEvent

class StationaryVehicleDetector:
    def __init__(self, default_duration_seconds: float = 900.0) -> None:
        self.default_duration_seconds = default_duration_seconds
        # vehicleId -> {"regionId": str, "staticStartTime": datetime, "triggered": bool, "lastSeen": datetime}
        self.stationary_vehicles: Dict[int, Dict] = {}

    def update_vehicle_status(self, 
                              vehicle_id: int, 
                              region_id: str, 
                              movement_status: str, 
                              timestamp: datetime,
                              duration_threshold_seconds: Optional[float] = None) -> Optional[StationaryVehicleEvent]:
        """
        Updates status for a vehicle and checks if it qualifies as stationary.
        Returns a StationaryVehicleEvent if the threshold is crossed and it hasn't been triggered yet.
        """
        threshold = duration_threshold_seconds if duration_threshold_seconds is not None else self.default_duration_seconds
        
        if movement_status != "Static":
            # Vehicle is moving, resolve/remove it if it was tracked as stationary
            if vehicle_id in self.stationary_vehicles:
                record = self.stationary_vehicles[vehicle_id]
                if record["triggered"]:
                    # Create resolution event details
                    duration = (timestamp - record["staticStartTime"]).total_seconds()
                    event = StationaryVehicleEvent(
                        vehicleId=vehicle_id,
                        regionId=region_id or "Unknown",
                        startTime=record["staticStartTime"].strftime("%Y-%m-%d %H:%M:%S"),
                        endTime=timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                        duration=duration
                    )
                    del self.stationary_vehicles[vehicle_id]
                    return event
                del self.stationary_vehicles[vehicle_id]
            return None

        # Vehicle is static
        if vehicle_id not in self.stationary_vehicles:
            self.stationary_vehicles[vehicle_id] = {
                "regionId": region_id or "Unknown",
                "staticStartTime": timestamp,
                "triggered": False,
                "lastSeen": timestamp
            }
        else:
            self.stationary_vehicles[vehicle_id]["lastSeen"] = timestamp
            self.stationary_vehicles[vehicle_id]["regionId"] = region_id or "Unknown"

        record = self.stationary_vehicles[vehicle_id]
        duration = (timestamp - record["staticStartTime"]).total_seconds()

        if duration >= threshold and not record["triggered"]:
            record["triggered"] = True
            return StationaryVehicleEvent(
                vehicleId=vehicle_id,
                regionId=region_id or "Unknown",
                startTime=record["staticStartTime"].strftime("%Y-%m-%d %H:%M:%S"),
                endTime=None,
                duration=duration
            )

        return None

    def clean_expired_vehicles(self, active_vehicle_ids: List[int]) -> List[StationaryVehicleEvent]:
        """Cleans out vehicles that are no longer in the active frame."""
        resolved_events = []
        now = datetime.now()
        active_set = set(active_vehicle_ids)
        
        for vehicle_id in list(self.stationary_vehicles.keys()):
            if vehicle_id not in active_set:
                record = self.stationary_vehicles[vehicle_id]
                if record["triggered"]:
                    duration = (now - record["staticStartTime"]).total_seconds()
                    resolved_events.append(
                        StationaryVehicleEvent(
                            vehicleId=vehicle_id,
                            regionId=record["regionId"],
                            startTime=record["staticStartTime"].strftime("%Y-%m-%d %H:%M:%S"),
                            endTime=now.strftime("%Y-%m-%d %H:%M:%S"),
                            duration=duration
                        )
                    )
                del self.stationary_vehicles[vehicle_id]
                
        return resolved_events

    def update(self, vehicles: List[Any], current_time_epoch: float) -> List[StationaryVehicleEvent]:
        """Backwards compatibility helper for main.py."""
        now = datetime.fromtimestamp(current_time_epoch)
        events = []
        for vehicle in vehicles:
            event = self.update_vehicle_status(
                vehicle_id=vehicle.vehicleId,
                region_id=vehicle.detectedRegion,
                movement_status=vehicle.movementStatus,
                timestamp=now
            )
            if event:
                events.append(event)
        return events
