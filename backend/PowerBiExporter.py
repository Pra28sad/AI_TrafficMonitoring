import os
import csv
from typing import Dict, List, Any, Optional
from datetime import datetime

class PowerBiExporter:
    def __init__(self, output_dir: str = "outputs/powerbi") -> None:
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)
        self.headers = {
            "vehicle_events": ["vehicleId", "eventType", "timestamp", "details"],
            "traffic_events": ["eventId", "eventType", "timestamp", "location", "severity", "description"],
            "region_analytics": ["timestamp", "regionId", "occupancy", "travelTime", "utilization"],
            "risk_scores": ["timestamp", "riskScore", "riskLevel", "explanation"],
            "congestion_analytics": ["timestamp", "regionId", "vehicleCount", "threshold", "congestionLevel"]
        }
        self.initialize_files()

    def initialize_files(self) -> None:
        """Creates the CSV files and writes headers if they do not already exist."""
        for table_name, header_list in self.headers.items():
            filepath = os.path.join(self.output_dir, f"{table_name}.csv")
            if not os.path.exists(filepath):
                try:
                    with open(filepath, "w", newline="", encoding="utf-8") as f:
                        writer = csv.writer(f)
                        writer.writerow(header_list)
                except Exception as e:
                    print(f"Error creating CSV file {filepath}: {e}")

    def append_row(self, table_name: str, row: List[Any]) -> None:
        """Appends a single row to the target CSV table."""
        filepath = os.path.join(self.output_dir, f"{table_name}.csv")
        try:
            with open(filepath, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(row)
        except Exception as e:
            print(f"Error appending to CSV file {filepath}: {e}")

    def log_vehicle_event(self, vehicle_id: int, event_type: str, timestamp: str, details: str) -> None:
        row = [vehicle_id, event_type, timestamp, details]
        self.append_row("vehicle_events", row)

    def log_traffic_event(self, event_id: str, event_type: str, timestamp: str, location: str, severity: str, description: str) -> None:
        row = [event_id, event_type, timestamp, location, severity, description]
        self.append_row("traffic_events", row)

    def log_region_analytics(self, timestamp: str, region_id: str, occupancy: int, travel_time: float, utilization: float) -> None:
        row = [timestamp, region_id, occupancy, travel_time, utilization]
        self.append_row("region_analytics", row)

    def log_risk_score(self, timestamp: str, risk_score: float, risk_level: str, explanation: str) -> None:
        row = [timestamp, risk_score, risk_level, explanation]
        self.append_row("risk_scores", row)

    def log_congestion_analytics(self, timestamp: str, region_id: str, vehicle_count: int, threshold: int, congestion_level: str) -> None:
        row = [timestamp, region_id, vehicle_count, threshold, congestion_level]
        self.append_row("congestion_analytics", row)
