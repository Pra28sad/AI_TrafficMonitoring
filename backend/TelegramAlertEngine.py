import os
import requests
import threading
from typing import Dict, Any, Optional
from dotenv import load_dotenv

load_dotenv()

class TelegramAlertEngine:
    def __init__(self) -> None:
        self.bot_token: Optional[str] = os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id: Optional[str] = os.getenv("TELEGRAM_CHAT_ID")
        self.enabled: bool = bool(self.bot_token and self.chat_id)
        self.chat_ids: list[str] = []
        if self.enabled:
            self.chat_ids = [cid.strip() for cid in self.chat_id.split(",") if cid.strip()]
            print(f"Telegram Alert Engine initialized and enabled for {len(self.chat_ids)} chat IDs.")
        else:
            print("Telegram Alert Engine disabled (Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID in .env).")

    def _send_request(self, message: str) -> None:
        if not self.enabled:
            return
        
        for cid in self.chat_ids:
            url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            payload = {
                "chat_id": cid,
                "text": message,
                "parse_mode": "Markdown"
            }
            try:
                response = requests.post(url, json=payload, timeout=10)
                if response.status_code != 200:
                    print(f"Failed to send Telegram alert to {cid}: {response.text}")
            except Exception as e:
                print(f"Error sending Telegram alert to {cid}: {e}")

    def send_alert_async(self, message: str) -> None:
        """Sends the telegram alert asynchronously in a background thread to prevent pipeline blocking."""
        if not self.enabled:
            return
        thread = threading.Thread(target=self._send_request, args=(message,), daemon=True)
        thread.start()

    def send_traffic_event_alert(self, event_type: str, location: str, severity: str, description: str, camera_id: str = "Camera_01") -> None:
        """Formats and dispatches a structured event alert."""
        icon = "⚠"
        if event_type == "Accident":
            icon = "🚨 Accident Detected"
        elif event_type == "Wrong Way":
            icon = "⛔ Wrong Way Detection"
        elif event_type == "Congestion":
            icon = "🚗 Congestion Warning"
        elif event_type == "Stationary Vehicle":
            icon = "🛑 Stationary Vehicle Blockage"
        elif event_type == "Near Miss":
            icon = "⚡ Near Miss Incident"

        message = (
            f"{icon}\n\n"
            f"*Camera:* `{camera_id}`\n"
            f"*Region:* `{location}`\n"
            f"*Severity:* `{severity}`\n"
            f"*Description:* {description}\n"
        )
        self.send_alert_async(message)

    def send_risk_alert(self, risk_score: float, risk_level: str, camera_id: str = "Camera_01", region_id: str = "R5") -> None:
        """Formats and dispatches a high-risk prediction alert."""
        icon = "🔥 High Risk Detected" if risk_level in ["High", "Critical"] else "⚠ Risk Update"
        message = (
            f"{icon}\n\n"
            f"*Camera:* `{camera_id}`\n"
            f"*Region:* `{region_id}`\n"
            f"*Risk Score:* `{risk_score:.2f}`\n"
            f"*Risk Level:* `*{risk_level}*`\n"
        )
        self.send_alert_async(message)

    def _send_photo_request(self, photo_bytes: bytes, caption: str) -> None:
        for cid in self.chat_ids:
            url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
            files = {
                "photo": ("accident.jpg", photo_bytes, "image/jpeg")
            }
            data = {
                "chat_id": cid,
                "caption": caption,
                "parse_mode": "Markdown"
            }
            try:
                response = requests.post(url, files=files, data=data, timeout=15)
                if response.status_code != 200:
                    print(f"Failed to send Telegram photo alert to {cid}: {response.text}")
            except Exception as e:
                print(f"Error sending Telegram photo alert to {cid}: {e}")

    def send_photo_async(self, photo_bytes: bytes, caption: str) -> None:
        """Sends the photo asynchronously in a background thread."""
        if not self.enabled:
            return
        thread = threading.Thread(target=self._send_photo_request, args=(photo_bytes, caption), daemon=True)
        thread.start()

    def send_incident_alert(self, event, camera_id: str = "Camera_01", frame_bytes: Optional[bytes] = None) -> None:
        """Helper to send a TrafficEvent object directly with optional photo."""
        icon = "⚠"
        if event.eventType == "Accident":
            icon = "🚨 Accident Detected"
        elif event.eventType == "Wrong Way":
            icon = "⛔ Wrong Way Detection"
        elif event.eventType == "Congestion":
            icon = "🚗 Congestion Warning"
        elif event.eventType == "Stationary Vehicle":
            icon = "🛑 Stationary Vehicle Blockage"
        elif event.eventType == "Near Miss":
            icon = "⚡ Near Miss Incident"

        message = (
            f"{icon}\n\n"
            f"*Camera:* `{camera_id}`\n"
            f"*Region:* `{event.location}`\n"
            f"*Severity:* `{event.severity}`\n"
            f"*Description:* {event.description}\n"
        )
        
        if frame_bytes is not None:
            self.send_photo_async(frame_bytes, message)
        else:
            self.send_alert_async(message)


