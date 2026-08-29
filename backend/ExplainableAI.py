from typing import Dict, List, Any
import numpy as np
from backend.feature_builder import FeatureBuilder

SHAP_AVAILABLE = False
try:
    import shap
    SHAP_AVAILABLE = True
except ImportError:
    print("SHAP package not available. Approximate explainer fallback will be used.")

class TrafficRiskExplainer:
    def __init__(self, model: Any) -> None:
        self.model = model
        self.explainer = None
        if SHAP_AVAILABLE and model is not None:
            try:
                # Tree-based explainer works for RF/XGBoost/LightGBM
                self.explainer = shap.TreeExplainer(self.model)
                print("SHAP TreeExplainer successfully initialized.")
            except Exception as e:
                print(f"Failed to initialize SHAP TreeExplainer: {e}. Using fallback explainer.")

    def explain_risk(self, features: Dict[str, float]) -> Dict[str, float]:
        """
        Calculates the SHAP values (feature contributions) for the risk prediction.
        Returns a dictionary mapping feature names to their relative contribution score.
        """
        feature_names = FeatureBuilder.FEATURE_NAMES
        
        if self.explainer is not None and SHAP_AVAILABLE:
            try:
                # Prepare features as array
                X = FeatureBuilder.to_array(features)
                
                # shap_values shape: (classes, samples, features) or (samples, features)
                shap_vals = self.explainer.shap_values(X)
                
                # Check formatting of SHAP output
                if isinstance(shap_vals, list):
                    # List of classes, let's take the high/critical risk classes (e.g., class 2 or 3)
                    # We average SHAP values for classes 2 (High) and 3 (Critical) to explain risk escalation
                    target_shap = (shap_vals[2][0] + shap_vals[3][0]) / 2.0
                elif isinstance(shap_vals, np.ndarray):
                    if len(shap_vals.shape) == 3:  # (classes, samples, features)
                        # Average SHAP values for High and Critical classes
                        target_shap = (shap_vals[2][0] + shap_vals[3][0]) / 2.0
                    else:  # (samples, features)
                        target_shap = shap_vals[0]
                else:
                    target_shap = shap_vals
                
                contributions = {}
                for name, val in zip(feature_names, target_shap):
                    contributions[name] = float(val)
                return contributions
                
            except Exception as e:
                print(f"Error during SHAP calculation: {e}. Using approximate fallback.")

        # Approximate fallback explainer (using standard feature weights and scales)
        # We estimate contribution based on how much the current value deviates from standard baseline
        baselines = {
            "traffic_density": 2.0,
            "average_speed": 40.0,
            "speed_variance": 5.0,
            "near_miss_count": 0.0,
            "junction_occupancy": 1.0,
            "average_travel_time": 25.0,
            "stationary_count": 0.0,
            "lane_change_count": 1.0
        }
        
        weights = {
            "traffic_density": 0.05,
            "average_speed": -0.01,  # lower speed is often more traffic/risk in congestion
            "speed_variance": 0.02,
            "near_miss_count": 0.35,
            "junction_occupancy": 0.08,
            "average_travel_time": 0.005,
            "stationary_count": 0.40,
            "lane_change_count": 0.03
        }

        contributions = {}
        for name in feature_names:
            val = features.get(name, 0.0)
            baseline = baselines.get(name, 0.0)
            weight = weights.get(name, 0.0)
            
            # Simple contribution: deviation * weight
            contrib = (val - baseline) * weight
            contributions[name] = round(float(contrib), 4)

        return contributions
