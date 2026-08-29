import yaml
import os
import uuid
from typing import Dict, List, Tuple, Optional, Any
from datetime import datetime
from mapperClasses.TrafficDataClasses import TrafficEvent

class RuleEngine:
    def __init__(self, rules_config_path: str = "config/traffic_rules.yaml") -> None:
        self.rules_config_path = rules_config_path
        self.rules: Dict[str, Any] = {}
        self.load_rules()

    def load_rules(self) -> None:
        if not os.path.exists(self.rules_config_path):
            print(f"Warning: Rules config {self.rules_config_path} not found.")
            return
        try:
            with open(self.rules_config_path, "r") as f:
                self.rules = yaml.safe_load(f) or {}
        except Exception as e:
            print(f"Error loading rules configuration: {e}")

    def check_flow_direction(self, transitions: List[str]) -> Optional[str]:
        """Checks if vehicle region transitions match a defined flow rule."""
        flow_rules = self.rules.get("flow_rules", [])
        # Check transitions suffix or subsequence
        for rule in flow_rules:
            seq = rule.get("sequence", [])
            if len(seq) > 0 and all(item in transitions for item in seq):
                # Check order: find index of each element in transitions
                try:
                    indices = [transitions.index(item) for item in seq]
                    if indices == sorted(indices):
                        return rule.get("direction")
                except ValueError:
                    continue
        return None

    def check_wrong_way(self, vehicle_id: int, transitions: List[str]) -> Optional[TrafficEvent]:
        """Checks if the actual transitions match wrong way rules."""
        wrong_way_rules = self.rules.get("wrong_way_rules", [])
        for rule in wrong_way_rules:
            observed = rule.get("observed", [])
            # If the transitions contain the wrong way sequence in that order
            if len(observed) >= 2 and len(transitions) >= len(observed):
                # Check if observed sequence matches the trailing elements of transitions
                for i in range(len(transitions) - len(observed) + 1):
                    sub = transitions[i : i + len(observed)]
                    if sub == observed:
                        return TrafficEvent(
                            eventId=str(uuid.uuid4()),
                            eventType="Wrong Way",
                            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            location=f"Regions {observed}",
                            severity=rule.get("severity", "Critical"),
                            description=f"Wrong Way driving detected for vehicle {vehicle_id} matching sequence: {' -> '.join(observed)}",
                            vehicleIds=[vehicle_id]
                        )
        # Fallback to UI dict format
        ui_ww = self.rules.get("wrong_way", {})
        observed = ui_ww.get("invalid_sequence", [])
        if len(observed) >= 2 and len(transitions) >= len(observed):
            for i in range(len(transitions) - len(observed) + 1):
                sub = transitions[i : i + len(observed)]
                if sub == observed:
                    return TrafficEvent(
                        eventId=str(uuid.uuid4()),
                        eventType="Wrong Way",
                        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        location=f"Regions {observed}",
                        severity="Critical",
                        description=f"Wrong Way driving detected for vehicle {vehicle_id} matching sequence: {' -> '.join(observed)}",
                        vehicleIds=[vehicle_id]
                    )
        return None

    def check_congestion(self, region_id: str, vehicle_count: int) -> Optional[TrafficEvent]:
        """Checks if a region has exceeded its vehicle count threshold."""
        congestion_rules = self.rules.get("congestion_rules", [])
        for rule in congestion_rules:
            if rule.get("region") == region_id:
                threshold = rule.get("threshold", 5)
                if vehicle_count > threshold:
                    return TrafficEvent(
                        eventId=str(uuid.uuid4()),
                        eventType="Congestion",
                        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        location=region_id,
                        severity=rule.get("severity", "Medium"),
                        description=f"Congestion detected in region {region_id}. Count: {vehicle_count} (Threshold: {threshold})",
                        vehicleIds=[]
                    )
        # Fallback to UI dict format
        ui_congestion = self.rules.get("congestion", {})
        if region_id in ui_congestion:
            threshold = ui_congestion[region_id].get("threshold", 5)
            if vehicle_count > threshold:
                return TrafficEvent(
                    eventId=str(uuid.uuid4()),
                    eventType="Congestion",
                    timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    location=region_id,
                    severity="Medium",
                    description=f"Congestion detected in region {region_id}. Count: {vehicle_count} (Threshold: {threshold})",
                    vehicleIds=[]
                )
        return None

    def check_stationary(self, vehicle_id: int, region_id: str, duration_seconds: float) -> Optional[TrafficEvent]:
        """Checks if a vehicle has been stationary longer than the threshold."""
        config = self.rules.get("stationary_vehicle_rules", {})
        threshold = config.get("duration_threshold_seconds", 900)
        severity = config.get("severity", "High")
        
        # Fallback to UI config format
        ui_config = self.rules.get("stationary", {})
        if "duration_threshold" in ui_config:
            threshold = ui_config.get("duration_threshold", 15)
            severity = "High"
            
        if duration_seconds >= threshold:
            minutes = duration_seconds / 60.0
            return TrafficEvent(
                eventId=str(uuid.uuid4()),
                eventType="Stationary Vehicle",
                timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                location=region_id or "Unknown",
                severity=severity,
                description=f"Vehicle {vehicle_id} has been stationary in region {region_id} for {minutes:.1f} mins (Threshold: {threshold/60:.1f} mins)",
                vehicleIds=[vehicle_id]
            )
        return None

    def check_near_miss(self, vehicle_id_1: int, vehicle_id_2: int, ttc: float, distance: float, location_label: str) -> Optional[TrafficEvent]:
        """Checks if a near miss occurred between two vehicles."""
        config = self.rules.get("near_miss_rules", {})
        ttc_threshold = config.get("ttc_threshold_seconds", 1.5)
        
        if ttc > 0 and ttc < ttc_threshold:
            return TrafficEvent(
                eventId=str(uuid.uuid4()),
                eventType="Near Miss",
                timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                location=location_label,
                severity=config.get("severity", "High"),
                description=f"Near-miss detected between vehicle {vehicle_id_1} and {vehicle_id_2}. TTC: {ttc:.2f}s, distance: {distance:.1f}px",
                vehicleIds=[vehicle_id_1, vehicle_id_2]
            )
        return None

    def check_accident(self, vehicle_ids: List[int], iou: float, location_label: str) -> Optional[TrafficEvent]:
        """Checks if an accident occurred based on overlap and sudden stop."""
        config = self.rules.get("accident_rules", {})
        return TrafficEvent(
            eventId=str(uuid.uuid4()),
            eventType="Accident",
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            location=location_label,
            severity=config.get("severity", "Critical"),
            description=f"Accident detected involving vehicles {vehicle_ids}. Bounding box overlap IoU: {iou:.2f}",
            vehicleIds=vehicle_ids
        )

    def check_restricted_entry(self, vehicle_id: int, region_id: str) -> Optional[TrafficEvent]:
        """Checks if a vehicle entered a classified restricted zone."""
        region_types = self.rules.get("region_types", {})
        rtype = region_types.get(region_id, "").lower()
        if rtype == "restricted" or "restricted" in region_id.lower():
            return TrafficEvent(
                eventId=str(uuid.uuid4()),
                eventType="Restricted Intrusion",
                timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                location=region_id,
                severity="Critical",
                description=f"Security alert: vehicle {vehicle_id} entered restricted area: {region_id}",
                vehicleIds=[vehicle_id]
            )
        return None

