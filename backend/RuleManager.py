from typing import Dict, List, Set, Optional, Tuple
from datetime import datetime
from backend.RuleEngine import RuleEngine
from mapperClasses.TrafficDataClasses import TrafficEvent

class RuleManager:
    def __init__(self, rules_config_path: str = "config/traffic_rules.yaml") -> None:
        self.engine = RuleEngine(rules_config_path)
        self.rule_engine = self.engine  # backward compatibility for older references
        self.active_events: Dict[str, TrafficEvent] = {}  # eventId -> event
        self.triggered_vehicle_events: Dict[str, Set[int]] = {
            "Wrong Way": set(),
            "Stationary Vehicle": set(),
            "Near Miss": set(),
            "Accident": set(),
            "Restricted Intrusion": set()
        }
        self.counted_gate_vehicles: Dict[str, Set[int]] = {}
        self.gate_counts: Dict[str, Dict[str, int]] = {}

    def evaluate_vehicle_transitions(self, vehicle_id: int, transitions: List[str]) -> List[TrafficEvent]:
        """Evaluates wrong way and direction flow rules for a vehicle's transition history."""
        events = []
        
        # Check Wrong Way
        if vehicle_id not in self.triggered_vehicle_events["Wrong Way"]:
            ww_event = self.engine.check_wrong_way(vehicle_id, transitions)
            if ww_event:
                events.append(ww_event)
                self.active_events[ww_event.eventId] = ww_event
                self.triggered_vehicle_events["Wrong Way"].add(vehicle_id)
                
        # Update Gate traversals
        self.evaluate_gate_traversals(vehicle_id, transitions)
        return events

    def evaluate_restricted_entry(self, vehicle_id: int, region_id: str) -> List[TrafficEvent]:
        """Evaluates restricted area boundaries and triggers security alerts."""
        events = []
        if vehicle_id not in self.triggered_vehicle_events["Restricted Intrusion"]:
            re_event = self.engine.check_restricted_entry(vehicle_id, region_id)
            if re_event:
                events.append(re_event)
                self.active_events[re_event.eventId] = re_event
                self.triggered_vehicle_events["Restricted Intrusion"].add(vehicle_id)
        return events

    def evaluate_gate_traversals(self, vehicle_id: int, transitions: List[str]) -> None:
        """Tracks vehicle transitions through region gates to update counts."""
        region_types = self.engine.rules.get("region_types", {})
        gates = self.engine.rules.get("gates", {})
        
        for region in transitions:
            rtype = region_types.get(region, "")
            if rtype == "gate" or "road" in region.lower() or "gate" in region.lower():
                if region not in self.counted_gate_vehicles:
                    self.counted_gate_vehicles[region] = set()
                
                if vehicle_id not in self.counted_gate_vehicles[region]:
                    direction = gates.get(region, "in").lower()
                    if region not in self.gate_counts:
                        self.gate_counts[region] = {"in": 0, "out": 0}
                    self.gate_counts[region][direction] = self.gate_counts[region].get(direction, 0) + 1
                    self.counted_gate_vehicles[region].add(vehicle_id)


    def evaluate_region_congestion(self, region_id: str, vehicle_count: int) -> List[TrafficEvent]:
        """Evaluates region congestion rules."""
        events = []
        congestion_event = self.engine.check_congestion(region_id, vehicle_count)
        
        # Check if we already have an active congestion event for this region
        existing_event = None
        for eid, ev in list(self.active_events.items()):
            if ev.eventType == "Congestion" and ev.location == region_id:
                existing_event = ev
                break
                
        if congestion_event:
            if not existing_event:
                events.append(congestion_event)
                self.active_events[congestion_event.eventId] = congestion_event
        else:
            # If congestion cleared, remove from active
            if existing_event:
                del self.active_events[existing_event.eventId]
                
        return events

    def evaluate_stationary_vehicle(self, vehicle_id: int, region_id: str, duration_seconds: float) -> List[TrafficEvent]:
        """Evaluates stationary rules."""
        events = []
        if vehicle_id not in self.triggered_vehicle_events["Stationary Vehicle"]:
            stat_event = self.engine.check_stationary(vehicle_id, region_id, duration_seconds)
            if stat_event:
                events.append(stat_event)
                self.active_events[stat_event.eventId] = stat_event
                self.triggered_vehicle_events["Stationary Vehicle"].add(vehicle_id)
        return events

    def evaluate_near_miss(self, vehicle_id_1: int, vehicle_id_2: int, ttc: float, distance: float, location: str) -> List[TrafficEvent]:
        """Evaluates near miss rules."""
        events = []
        pair_key = f"{min(vehicle_id_1, vehicle_id_2)}-{max(vehicle_id_1, vehicle_id_2)}"
        
        # Avoid duplicate near miss triggers within short window
        already_triggered = False
        for ev in self.active_events.values():
            if ev.eventType == "Near Miss" and set(ev.vehicleIds) == {vehicle_id_1, vehicle_id_2}:
                already_triggered = True
                break
                
        if not already_triggered:
            nm_event = self.engine.check_near_miss(vehicle_id_1, vehicle_id_2, ttc, distance, location)
            if nm_event:
                events.append(nm_event)
                self.active_events[nm_event.eventId] = nm_event
        return events

    def evaluate_accident(self, vehicle_ids: List[int], iou: float, location: str) -> List[TrafficEvent]:
        """Evaluates and triggers accident events."""
        events = []
        vehicle_set = set(vehicle_ids)
        
        already_triggered = False
        for ev in self.active_events.values():
            if ev.eventType == "Accident" and set(ev.vehicleIds).intersection(vehicle_set):
                already_triggered = True
                break
                
        if not already_triggered:
            acc_event = self.engine.check_accident(vehicle_ids, iou, location)
            if acc_event:
                events.append(acc_event)
                self.active_events[acc_event.eventId] = acc_event
        return events

    def clear_resolved_events(self, active_vehicle_ids: List[int]) -> None:
        """Resolves events for vehicles that are no longer active in the camera feed."""
        active_set = set(active_vehicle_ids)
        
        # Clean up tracked vehicles that left the scene
        for event_type in self.triggered_vehicle_events:
            for veh_id in list(self.triggered_vehicle_events[event_type]):
                if veh_id not in active_set:
                    self.triggered_vehicle_events[event_type].remove(veh_id)
                    
        # Remove active events associated with expired vehicles
        to_remove = []
        for eid, event in self.active_events.items():
            if event.vehicleIds and not any(v in active_set for v in event.vehicleIds):
                # For non-stationary/accident events, clear them if vehicle leaves
                if event.eventType not in ["Accident"]:
                    to_remove.append(eid)
                    
        for eid in to_remove:
            del self.active_events[eid]

    def register_and_evaluate_event(self, event: TrafficEvent) -> bool:
        """
        Registers an event in active_events.
        Returns True if this is a new event (i.e. not previously active), False otherwise.
        """
        if event.eventId in self.active_events:
            return False
        self.active_events[event.eventId] = event
        return True
