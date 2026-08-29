import os
import joblib
from typing import Tuple
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier

from sklearn.model_selection import train_test_split
from backend.feature_builder import FeatureBuilder

# Try importing XGBoost and LightGBM; fallback gracefully if not installed
XGB_AVAILABLE = False
LGB_AVAILABLE = False

try:
    from xgboost import XGBClassifier
    XGB_AVAILABLE = True
except ImportError:
    print("XGBoost not installed. Fallback mock will be trained.")

try:
    from lightgbm import LGBMClassifier
    LGB_AVAILABLE = True
except ImportError:
    print("LightGBM not installed. Fallback mock will be trained.")


def generate_synthetic_data(num_samples: int = 1000) -> Tuple[pd.DataFrame, np.ndarray]:
    """
    Generates synthetic traffic feature data labeled with risk scores:
    0: Low, 1: Medium, 2: High, 3: Critical
    """
    np.random.seed(42)
    
    # Generate random features
    traffic_density = np.random.poisson(lam=4.0, size=num_samples)
    average_speed = np.random.normal(loc=45.0, scale=15.0, size=num_samples)
    average_speed = np.clip(average_speed, 0.0, 120.0)
    speed_variance = np.random.exponential(scale=20.0, size=num_samples)
    near_miss_count = np.random.poisson(lam=0.2, size=num_samples)
    junction_occupancy = np.random.poisson(lam=2.0, size=num_samples)
    average_travel_time = np.random.normal(loc=30.0, scale=10.0, size=num_samples)
    average_travel_time = np.clip(average_travel_time, 5.0, 300.0)
    stationary_count = np.random.poisson(lam=0.1, size=num_samples)
    lane_change_count = np.random.poisson(lam=1.5, size=num_samples)

    data = pd.DataFrame({
        "traffic_density": traffic_density,
        "average_speed": average_speed,
        "speed_variance": speed_variance,
        "near_miss_count": near_miss_count,
        "junction_occupancy": junction_occupancy,
        "average_travel_time": average_travel_time,
        "stationary_count": stationary_count,
        "lane_change_count": lane_change_count
    })

    # Scoring criteria for Risk Label
    score = (
        traffic_density * 0.5 + 
        (speed_variance / 10.0) * 0.8 + 
        near_miss_count * 3.0 + 
        junction_occupancy * 1.0 + 
        (average_travel_time / 20.0) * 0.5 + 
        stationary_count * 4.0 + 
        lane_change_count * 0.5
    )
    
    # Speed variance combined with low average speed is high risk (congestion blocking)
    congestion_risk = ((average_speed < 15.0) & (traffic_density > 6.0)).astype(int) * 3.0
    score += congestion_risk

    # Mapping score to label
    labels = np.zeros(num_samples, dtype=int)
    labels[score > 4.0] = 1   # Medium
    labels[score > 8.0] = 2   # High
    labels[score > 13.0] = 3  # Critical

    return data, labels


def train_and_save_models() -> None:
    os.makedirs("weights", exist_ok=True)
    
    print("Generating training dataset...")
    X, y = generate_synthetic_data(1200)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    # 1. Train Random Forest
    print("Training Random Forest Classifier...")
    rf = RandomForestClassifier(n_estimators=100, max_depth=8, random_state=42)
    rf.fit(X_train, y_train)
    rf_acc = rf.score(X_test, y_test)
    print(f"Random Forest Test Accuracy: {rf_acc:.2%}")
    joblib.dump(rf, "weights/random_forest_risk_model.joblib")

    # 2. Train XGBoost
    if XGB_AVAILABLE:
        print("Training XGBoost Classifier...")
        xgb = XGBClassifier(n_estimators=100, max_depth=6, learning_rate=0.1, random_state=42)
        xgb.fit(X_train, y_train)
        xgb_acc = xgb.score(X_test, y_test)
        print(f"XGBoost Test Accuracy: {xgb_acc:.2%}")
        joblib.dump(xgb, "weights/xgboost_risk_model.joblib")
    else:
        # Fallback to copy of Random Forest model
        print("Saving Random Forest as fallback for XGBoost...")
        joblib.dump(rf, "weights/xgboost_risk_model.joblib")

    # 3. Train LightGBM
    if LGB_AVAILABLE:
        print("Training LightGBM Classifier...")
        lgb = LGBMClassifier(n_estimators=100, max_depth=6, learning_rate=0.1, random_state=42, verbose=-1)
        lgb.fit(X_train, y_train)
        lgb_acc = lgb.score(X_test, y_test)
        print(f"LightGBM Test Accuracy: {lgb_acc:.2%}")
        joblib.dump(lgb, "weights/lightgbm_risk_model.joblib")
    else:
        # Fallback to copy of Random Forest model
        print("Saving Random Forest as fallback for LightGBM...")
        joblib.dump(rf, "weights/lightgbm_risk_model.joblib")

    print("All models successfully trained and saved under weights/")


if __name__ == "__main__":
    train_and_save_models()
