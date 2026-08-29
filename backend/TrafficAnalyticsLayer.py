from typing import Dict, List, Tuple, Any, Optional
from datetime import datetime
from collections import Counter, defaultdict

class TrafficAnalyticsLayer:
    def __init__(self) -> None:
        self.cumulative_vehicles: int = 0
        self.vehicle_types_history: Counter = Counter()
        self.direction_distribution: Counter = Counter()
        self.travel_times: List[float] = []
        self.hourly_volume: Dict[int, int] = defaultdict(int)
        self.region_history_occupancy: Dict[str, List[int]] = defaultdict(list)
        self.lane_vehicle_counts: Dict[str, int] = defaultdict(int)

    def register_vehicle(self, vehicle_type: str) -> None:
        self.cumulative_vehicles += 1
        self.vehicle_types_history[vehicle_type] += 1
        
        # Track hourly volume
        current_hour = datetime.now().hour
        self.hourly_volume[current_hour] += 1

    def register_direction(self, direction_label: str) -> None:
        if direction_label:
            self.direction_distribution[direction_label] += 1

    def register_travel_time(self, travel_time: float) -> None:
        if travel_time > 0:
            self.travel_times.append(travel_time)

    def log_occupancies(self, region_occupancy: Dict[str, int]) -> None:
        """Logs historical occupancies for trends analysis."""
        for region, count in region_occupancy.items():
            self.region_history_occupancy[region].append(count)
            # Limit history to last 100 entries to avoid overflow
            if len(self.region_history_occupancy[region]) > 100:
                self.region_history_occupancy[region].pop(0)

    def get_average_travel_time(self) -> float:
        if not self.travel_times:
            return 0.0
        return sum(self.travel_times) / len(self.travel_times)

    def get_lane_utilization(self, region_occupancy: Dict[str, int]) -> Dict[str, float]:
        """Calculates lane utilization percentage based on active region occupancies."""
        total_active = sum(region_occupancy.values())
        if total_active == 0:
            return {region: 0.0 for region in region_occupancy}
        
        return {
            region: round((count / total_active) * 100.0, 2)
            for region, count in region_occupancy.items()
        }

    def get_peak_hours(self) -> Dict[str, Any]:
        """Identifies peak traffic hours and their counts."""
        if not self.hourly_volume:
            return {"peak_hour": None, "volume": 0}
        
        peak_hour = max(self.hourly_volume, key=self.hourly_volume.get)
        return {
            "peak_hour": f"{peak_hour:02d}:00 - {peak_hour+1:02d}:00",
            "volume": self.hourly_volume[peak_hour],
            "all_hourly_distribution": dict(self.hourly_volume)
        }

    def get_congestion_trends(self) -> Dict[str, Any]:
        """Calculates historical congestion trends per region."""
        trends = {}
        for region, occupancy_list in self.region_history_occupancy.items():
            if not occupancy_list:
                trends[region] = "Low"
                continue
            avg_occupancy = sum(occupancy_list) / len(occupancy_list)
            if avg_occupancy > 5.0:
                trends[region] = "Critical"
            elif avg_occupancy > 3.0:
                trends[region] = "High"
            elif avg_occupancy > 1.5:
                trends[region] = "Medium"
            else:
                trends[region] = "Low"
        return trends

    def generate_report(self, region_occupancy: Dict[str, int]) -> Dict[str, Any]:
        return {
            "cumulativeVolume": self.cumulative_vehicles,
            "vehicleTypeDistribution": dict(self.vehicle_types_history),
            "directionDistribution": dict(self.direction_distribution),
            "averageTravelTime": round(self.get_average_travel_time(), 2),
            "currentRegionOccupancy": region_occupancy,
            "laneUtilization": self.get_lane_utilization(region_occupancy),
            "peakHours": self.get_peak_hours(),
            "congestionTrends": self.get_congestion_trends()
        }

    def reset(self) -> None:
        self.cumulative_vehicles = 0
        self.vehicle_types_history.clear()
        self.direction_distribution.clear()
        self.travel_times.clear()
        self.hourly_volume.clear()
        self.region_history_occupancy.clear()
        self.lane_vehicle_counts.clear()
