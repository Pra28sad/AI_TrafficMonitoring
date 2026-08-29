import os
import json
import requests
from dotenv import load_dotenv
from typing import Dict, Any, List, Optional

load_dotenv()

class ThingsboardOperations:
    def __init__(self, baseUrl: str, username: str, password: str, thingsboardDeviceId: str, edgeDeviceId: str):
        self.baseUrl = baseUrl
        self.username = username
        self.password = password
        self.thingsboardDeviceId = thingsboardDeviceId
        self.edgeDeviceId = edgeDeviceId
        self.authToken = self.getAuthToken()


    def getAuthToken(self) -> Optional[str]:
        url = f"{self.baseUrl}/api/auth/login"
        payload: Dict[str, str] = {
            "username": self.username,
            "password": self.password
        }
        headers: Dict[str, str] = {
            "accept": "application/json",
            "Content-Type": "application/json"
        }

        try:
            response: requests.Response = requests.post(url, json=payload, headers=headers, timeout=30)
            response.raise_for_status()
            return response.json().get("token")
        except requests.exceptions.RequestException as e:
            return str(f"Error during authentication: {e}")


    def getConfig(self) -> Optional[Dict[str, Any]]:
        if not self.authToken:
            return "Failed to obtain authentication token."
        print(self.baseUrl)

        url: str = f"{self.baseUrl}/api/plugins/telemetry/DEVICE/{self.thingsboardDeviceId}/values/attributes/SHARED_SCOPE"
        headers: Dict[str, str] = {
            "accept": "application/json",
            "X-Authorization": f"Bearer {self.authToken}"
        }

        try:
            response: requests.Response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            attributes: List[Dict[str, Any]] = response.json()
        except requests.exceptions.RequestException as e:
            return str(f"Error during attribute retrieval: {e}")

        transformedData: Dict[str, Any] = {}
        for attribute in attributes:
            key = attribute['key']
            value = attribute['value']

            if isinstance(value, dict):
                value = list(value.values())

            transformedData[key] = value
        return transformedData if transformedData else "No config data found"


    def updateAttributes(self, attributeKey: str, attributeValue: Any) -> str:
        if not self.authToken:
            return "Failed to obtain authentication token for updating attributes."

        url = f"{self.baseUrl}/api/plugins/telemetry/DEVICE/{self.thingsboardDeviceId}/SHARED_SCOPE"
        headers = {
            'accept': 'application/json',
            'Content-Type': 'application/json',
            'X-Authorization': f'Bearer {self.authToken}'
        }
        data = {
            attributeKey: attributeValue
        }
        try:
            response = requests.post(url, headers=headers, data=json.dumps(data), timeout=30)
            response.raise_for_status()
            return str(response.status_code)

        except requests.exceptions.RequestException as e:
            return str(f"Error during attribute update: {e}")


    def pushTelemetry(self, telemetryData: Dict[str, Any]) -> str:
        if not self.authToken:
            return "Failed to obtain authentication token for pushing telemetry."

        url: str = f"{self.baseUrl}/api/v1/{self.edgeDeviceId}/telemetry"
        headers: Dict[str, str] = {
            "Content-Type": "application/json",
        }

        try:
            response: requests.Response = requests.post(url, headers=headers, json=telemetryData, timeout=30)
            response.raise_for_status()
            return str(response.status_code)

        except requests.exceptions.RequestException as e:
            return str(f"Error during telemetry push: {e}")


def main():
    environment = os.getenv("env", "dev").lower()

    environments: Dict[str, Dict[str, Optional[str]]] = {
        "prod": {
            "baseUrl": os.getenv("PROD_BASE_URL"),
            "username": os.getenv("PROD_USERNAME"),
            "password": os.getenv("PROD_PASSWORD"),
        },
        "dev": {
            "baseUrl": os.getenv("DEV_BASE_URL"),
            "username": os.getenv("DEV_USERNAME"),
            "password": os.getenv("DEV_PASSWORD"),
        }
    }

    envConfig = environments.get(environment)
    if not envConfig:
        print(f"Error: Invalid environment '{environment}'. Must be 'prod' or 'dev'.")
        return

    baseUrl = envConfig.get("baseUrl")
    username = envConfig.get("username")
    password = envConfig.get("password")
    thingsboardDeviceId = "0dbd9330-bddb-11ef-9a3c-530c6da968fc"
    edgeDeviceId = "J3DGWW766K"

    if not all([baseUrl, username, password, thingsboardDeviceId, edgeDeviceId]):
        print("Error: Missing environment variables.")
        return

    tb = ThingsboardOperations(baseUrl, username, password, thingsboardDeviceId, edgeDeviceId)

    config = tb.getConfig()
    if config:
        print("Config:", config)

    update_result = tb.updateAttributes("mailDetails", "updatedValue")
    print("Update Attributes Result:", update_result)

    telemetry_result = tb.pushTelemetry({"temperature": 26.0, "humidity": 61.0})
    print("Push Telemetry Result:", telemetry_result)


if __name__ == "__main__":
    main()