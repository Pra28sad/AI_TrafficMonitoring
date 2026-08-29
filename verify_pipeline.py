import os
import sys
import unittest
from datetime import datetime

# Add project root to sys.path
sys.path.append(os.path.abspath("o:/Desktop/antz_edgedevice_animal_monitoring/moonitoring_code"))

# Patch dotenv load_dotenv to prevent test environment variables from being overwritten by .env file
import dotenv
dotenv.load_dotenv = lambda *args, **kwargs: None

from backend.processor import AnalyticsProcessor
from mapperClasses.TrafficDataClasses import Vehicle


class TestTrafficPipeline(unittest.TestCase):
    def test_processor_initialization(self):
        print("\n--- Testing AnalyticsProcessor Initialization ---")
        os.environ["SOURCE_ID"] = "test_traffic_node"
        os.environ["ENABLE_RISK_PREDICTION"] = "True"
        
        processor = AnalyticsProcessor()
        print(f"DEBUG: os.environ.get('ENABLE_RISK_PREDICTION') = {os.environ.get('ENABLE_RISK_PREDICTION')}")
        print(f"DEBUG: processor.enableRiskPrediction = {processor.enableRiskPrediction}")
        print(f"DEBUG: processor.risk_predictor = {processor.risk_predictor}")
        processor.reload_config_values()
        print(f"DEBUG post-reload: processor.enableRiskPrediction = {processor.enableRiskPrediction}")
        print(f"DEBUG post-reload: processor.risk_predictor = {processor.risk_predictor}")
        
        self.assertIsNotNone(processor)
        self.assertIsNotNone(processor.rule_manager)
        self.assertIsNotNone(processor.region_mapping)
        self.assertIsNotNone(processor.risk_predictor)

        print("AnalyticsProcessor initialized successfully with all sub-engines!")

    def test_mock_frame_processing(self):
        print("\n--- Testing Mock Frame Processing in Engines ---")
        os.environ["SOURCE_ID"] = "general"
        processor = AnalyticsProcessor()
        
        # Build mock vehicles
        v1 = Vehicle(
            vehicleId=1,
            vehicleType="car",
            confidence=0.92,
            coordinates=[100.0, 100.0, 150.0, 150.0],
            centers=[125.0, 125.0],
            speed=0.0
        )
        v2 = Vehicle(
            vehicleId=2,
            vehicleType="truck",
            confidence=0.88,
            coordinates=[102.0, 102.0, 152.0, 152.0],
            centers=[127.0, 127.0],
            speed=0.0
        )
        vehicles = [v1, v2]
        
        # 1. Verify region mapping updates
        print("1. Testing region mapping...")
        processor.region_mapping.update_vehicles(vehicles, camera_id="general")
        self.assertEqual(v1.detectedRegion, "R1")
        self.assertEqual(v2.detectedRegion, "R1")
        
        # 2. Verify stationary status
        print("2. Testing stationary vehicle status...")
        now = datetime.now()
        v1.movementStatus = "Static"
        event = processor.stationary_detector.update_vehicle_status(1, "R1", "Static", now)
        self.assertIsNone(event) # No event yet (threshold is 15s)
        
        # 3. Verify near miss detection
        print("3. Testing near miss detection...")
        histories = {
            1: [[125.0, 125.0], [125.0, 125.0]],
            2: [[127.0, 127.0], [127.0, 127.0]]
        }
        near_misses = processor.near_miss_detector.detect_near_misses(vehicles, histories, fps=10.0)
        self.assertEqual(len(near_misses), 0) # speed is virtually zero, so no near miss
        
        # 4. Verify accident detection
        print("4. Testing accident detection...")
        accidents = processor.accident_detector.detect_accidents(vehicles, now)
        self.assertEqual(len(accidents), 0)
        
        # 5. Verify rule manager congestion evaluation
        print("5. Testing congestion rule evaluation...")
        processor.rule_manager.rule_engine.rules = {
            "congestion": {
                "R1": {"threshold": 2}
            }
        }
        congestion_events = processor.rule_manager.evaluate_region_congestion("R1", 6)
        self.assertEqual(len(congestion_events), 1)
        self.assertEqual(congestion_events[0].eventType, "Congestion")
        
        print("Mock frame processing tests completed successfully!")

if __name__ == "__main__":
    unittest.main()
