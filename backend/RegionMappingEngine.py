import yaml
import os
from typing import Dict, List, Tuple, Optional, Any
from shapely.geometry import Point, Polygon
from datetime import datetime

class RegionMappingEngine:
    def __init__(self, config_path: str = "config/cameraRegions.yaml") -> None:
        self.config_path = config_path
        self.camera_regions: Dict[str, Dict[str, Polygon]] = {}
        self.camera_raw_coords: Dict[str, Dict[str, List[List[float]]]] = {}
        self.vehicle_states: Dict[int, Dict[str, Any]] = {}  # vehicleId -> state
        self.region_occupancy: Dict[str, Dict[str, int]] = {}  # cameraId -> regionId -> count
        self.load_regions()

    def load_regions(self) -> None:
        if not os.path.exists(self.config_path):
            print(f"Warning: Region config file {self.config_path} not found.")
            return

        try:
            with open(self.config_path, "r") as f:
                data = yaml.safe_load(f)
            
            if not data:
                return

            for camera_id, regions_dict in data.items():
                camera_id_str = str(camera_id)
                self.camera_regions[camera_id_str] = {}
                self.camera_raw_coords[camera_id_str] = {}
                self.region_occupancy[camera_id_str] = {}
                
                for region_name, coords in regions_dict.items():
                    if region_name == "boundaries":
                        # Boundaries polygon
                        self.camera_regions[camera_id_str]["_boundaries"] = Polygon(coords)
                        self.camera_raw_coords[camera_id_str]["_boundaries"] = coords
                    else:
                        if isinstance(coords, list) and len(coords) >= 3:
                            self.camera_regions[camera_id_str][region_name] = Polygon(coords)
                            self.camera_raw_coords[camera_id_str][region_name] = coords
                            self.region_occupancy[camera_id_str][region_name] = 0
        except Exception as e:
            print(f"Error loading camera regions: {e}")

    def _get_effective_camera_id(self, camera_id: str) -> str:
        camera_id_str = str(camera_id)
        if camera_id_str in self.camera_regions:
            return camera_id_str
        return "general"

    def get_vehicle_region(self, camera_id: str, point: Tuple[float, float]) -> Optional[str]:
        """Returns the region name that contains the given point."""
        camera_id_str = self._get_effective_camera_id(camera_id)
        if camera_id_str not in self.camera_regions:
            return None
        
        pt = Point(point)
        for region_name, polygon in self.camera_regions[camera_id_str].items():
            if region_name.startswith("_"):
                continue
            if polygon.contains(pt):
                return region_name
        return None

    def update_vehicle(self, camera_id: str, vehicle_id: int, center_point: Tuple[float, float], timestamp: datetime) -> Dict[str, Any]:
        """
        Updates the vehicle's spatial state and returns region analytics.
        Tracks:
        - Current region
        - Transition path
        - Dwell time
        - Travel times
        """
        camera_id_str = str(camera_id)
        current_region = self.get_vehicle_region(camera_id_str, center_point)
        
        if vehicle_id not in self.vehicle_states:
            self.vehicle_states[vehicle_id] = {
                "cameraId": camera_id_str,
                "firstSeen": timestamp,
                "lastSeen": timestamp,
                "entryRegion": current_region,
                "exitRegion": current_region,
                "transitions": [current_region] if current_region else [],
                "regionTimestamps": {current_region: timestamp} if current_region else {},
                "dwellTimes": {},  # region -> seconds
                "lastRegion": current_region
            }
        
        state = self.vehicle_states[vehicle_id]
        state["lastSeen"] = timestamp
        
        prev_region = state["lastRegion"]
        if current_region != prev_region:
            # Vehicle transitioned regions
            if prev_region:
                # Calculate dwell time in previous region
                entry_time = state["regionTimestamps"].get(prev_region)
                if entry_time:
                    dwell = (timestamp - entry_time).total_seconds()
                    state["dwellTimes"][prev_region] = state["dwellTimes"].get(prev_region, 0.0) + dwell
            
            if current_region:
                state["regionTimestamps"][current_region] = timestamp
                if current_region not in state["transitions"]:
                    state["transitions"].append(current_region)
            
            state["lastRegion"] = current_region
            if current_region:
                state["exitRegion"] = current_region
        else:
            # Still in the same region, update ongoing dwell time
            if current_region:
                entry_time = state["regionTimestamps"].get(current_region)
                if entry_time:
                    dwell = (timestamp - entry_time).total_seconds()
                    state["dwellTimes"][current_region] = state["dwellTimes"].get(current_region, 0.0) + dwell
                    state["regionTimestamps"][current_region] = timestamp  # reset checkpoint

        # Update transitions to exclude None
        state["transitions"] = [r for r in state["transitions"] if r is not None]
        return state

    def update_occupancy(self, camera_id: str, active_vehicles: List[Tuple[int, Tuple[float, float]]]) -> Dict[str, int]:
        """
        Recalculates occupancy for all regions of a camera based on current active vehicles.
        active_vehicles: List of (vehicleId, centerPoint)
        """
        camera_id_str = self._get_effective_camera_id(camera_id)
        if camera_id_str not in self.region_occupancy:
            self.region_occupancy[camera_id_str] = {}
        
        # Reset occupancies
        for region in self.region_occupancy[camera_id_str]:
            self.region_occupancy[camera_id_str][region] = 0
            
        for veh_id, center in active_vehicles:
            region = self.get_vehicle_region(camera_id_str, center)
            if region and region in self.region_occupancy[camera_id_str]:
                self.region_occupancy[camera_id_str][region] += 1
                
        return self.region_occupancy[camera_id_str]

    def get_region_occupancy(self, camera_id: str) -> Dict[str, int]:
        camera_id_str = self._get_effective_camera_id(camera_id)
        return self.region_occupancy.get(camera_id_str, {})

    def get_vehicle_analytics(self, vehicle_id: int) -> Optional[Dict[str, Any]]:
        return self.vehicle_states.get(vehicle_id)

    def clean_old_vehicles(self, max_idle_seconds: float = 30.0) -> None:
        """Cleans vehicles that haven't been seen recently to free memory."""
        now = datetime.now()
        to_delete = []
        for veh_id, state in self.vehicle_states.items():
            if (now - state["lastSeen"]).total_seconds() > max_idle_seconds:
                to_delete.append(veh_id)
        
        for veh_id in to_delete:
            del self.vehicle_states[veh_id]

    @property
    def regions(self) -> Dict[str, Polygon]:
        effective_id = self._get_effective_camera_id("general")
        if effective_id in self.camera_regions:
            return self.camera_regions[effective_id]
        return {}

    def update_vehicles(self, vehicles: List[Any], camera_id: str = "general") -> None:
        """Helper for main.py pipeline loop to update multiple vehicles."""
        active_vehicles = []
        effective_id = self._get_effective_camera_id(camera_id)
        for vehicle in vehicles:
            cx, cy = vehicle.centers
            state = self.update_vehicle(effective_id, vehicle.vehicleId, (cx, cy), datetime.now())
            vehicle.detectedRegion = state.get("lastRegion")
            if vehicle.vehicleId != -1:
                active_vehicles.append((vehicle.vehicleId, (cx, cy)))
        self.update_occupancy(effective_id, active_vehicles)

    def get_occupancies(self, camera_id: str = "general") -> Dict[str, int]:
        """Helper for main.py rule checking to get active occupancies."""
        effective_id = self._get_effective_camera_id(camera_id)
        return self.get_region_occupancy(effective_id)

    def get_average_dwell_time(self, region_id: str) -> float:
        """Helper to compute average dwell time in seconds for a given region."""
        dwells = []
        for state in self.vehicle_states.values():
            if region_id in state.get("dwellTimes", {}):
                dwells.append(state["dwellTimes"][region_id])
        if not dwells:
            return 0.0
        return sum(dwells) / len(dwells)
