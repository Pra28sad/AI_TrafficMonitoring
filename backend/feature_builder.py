from typing import Dict, List, Any
import numpy as np

class FeatureBuilder:
    FEATURE_NAMES = [
        "traffic_density",
        "average_speed",
        "speed_variance",
        "near_miss_count",
        "junction_occupancy",
        "average_travel_time",
        "stationary_count",
        "lane_change_count"
    ]

    @staticmethod
    def build_features(
        active_vehicles_count: int,
        vehicle_speeds: List[float],
        near_miss_count: int,
        junction_occupancy: int,
        average_travel_time: float,
        stationary_count: int,
        lane_change_count: int
    ) -> Dict[str, float]:
        """
        Builds a dictionary of features for the risk prediction models.
        """
        # Average speed
        avg_speed = float(np.mean(vehicle_speeds)) if vehicle_speeds else 0.0
        # Speed variance
        speed_var = float(np.var(vehicle_speeds)) if len(vehicle_speeds) > 1 else 0.0
        
        feature_dict = {
            "traffic_density": float(active_vehicles_count),
            "average_speed": avg_speed,
            "speed_variance": speed_var,
            "near_miss_count": float(near_miss_count),
            "junction_occupancy": float(junction_occupancy),
            "average_travel_time": float(average_travel_time),
            "stationary_count": float(stationary_count),
            "lane_change_count": float(lane_change_count)
        }
        
        return feature_dict

    @classmethod
    def to_array(cls, feature_dict: Dict[str, float]) -> np.ndarray:
        """Converts feature dictionary to a sorted numpy array for model input."""
        return np.array([[feature_dict[name] for name in cls.FEATURE_NAMES]], dtype=np.float32)
