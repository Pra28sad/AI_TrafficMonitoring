import os
import joblib
import numpy as np
from typing import Dict, Tuple, Any, Optional
from backend.feature_builder import FeatureBuilder

class TrafficRiskPredictor:
    def __init__(self, model_type: str = "xgboost", weights_dir: str = "weights") -> None:
        self.model_type = model_type.lower()
        self.weights_dir = weights_dir
        self.model = None
        self.load_model()

    def load_model(self) -> None:
        filename = f"{self.model_type}_risk_model.joblib"
        if self.model_type == "randomforest" or self.model_type == "random_forest":
            filename = "random_forest_risk_model.joblib"
            
        path = os.path.join(self.weights_dir, filename)
        if os.path.exists(path):
            try:
                self.model = joblib.load(path)
                print(f"Successfully loaded risk predictor model: {path}")
            except Exception as e:
                print(f"Error loading model from {path}: {e}. Falling back to rule-based risk estimator.")
        else:
            print(f"Model path {path} does not exist. Falling back to rule-based risk estimator.")

    def fallback_rule_risk(self, features: Dict[str, float]) -> Tuple[float, str]:
        """Rule-based risk scoring fallback if ML models are missing."""
        density = features.get("traffic_density", 0.0)
        speed_var = features.get("speed_variance", 0.0)
        near_miss = features.get("near_miss_count", 0.0)
        junction = features.get("junction_occupancy", 0.0)
        stationary = features.get("stationary_count", 0.0)
        lane_change = features.get("lane_change_count", 0.0)

        # Simple linear combination mapped to 0-1
        score = (
            density * 0.04 +
            (speed_var / 50.0) * 0.15 +
            near_miss * 0.35 +
            junction * 0.08 +
            stationary * 0.40 +
            lane_change * 0.02
        )
        score = min(1.0, max(0.0, score))
        
        if score > 0.75:
            level = "Critical"
        elif score > 0.50:
            level = "High"
        elif score > 0.25:
            level = "Medium"
        else:
            level = "Low"
            
        return score, level

    def predict_risk(self, features: Dict[str, float]) -> Tuple[float, str, np.ndarray]:
        """
        Predicts continuous risk score, level, and returns the probabilities.
        """
        if self.model is None:
            score, level = self.fallback_rule_risk(features)
            # Dummy probability array for SHAP
            return score, level, np.array([[1.0, 0.0, 0.0, 0.0]])

        try:
            # Prepare feature array
            X = FeatureBuilder.to_array(features)
            
            # Predict probabilities for classes 0, 1, 2, 3
            proba = self.model.predict_proba(X)[0]
            
            # Continuous risk calculation: probability-weighted score
            # Low: 0.05, Medium: 0.3, High: 0.7, Critical: 0.95
            score = float(proba[0] * 0.05 + proba[1] * 0.30 + proba[2] * 0.70 + proba[3] * 0.95)
            score = min(1.0, max(0.0, score))
            
            # Map score to levels
            if score > 0.75:
                level = "Critical"
            elif score > 0.50:
                level = "High"
            elif score > 0.25:
                level = "Medium"
            else:
                level = "Low"
                
            return score, level, proba
        except Exception as e:
            print(f"Error predicting risk with model: {e}. Using fallback.")
            score, level = self.fallback_rule_risk(features)
            return score, level, np.array([[1.0, 0.0, 0.0, 0.0]])
