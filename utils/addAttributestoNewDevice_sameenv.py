import os
import json
import requests
from dotenv import load_dotenv
from typing import Dict, Any, List, Optional

load_dotenv()

class ThingsboardOperations:
    def __init__(self, baseUrl: str, username: str, password: str):
        self.baseUrl = baseUrl
        self.username = username
        self.password = password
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
            response: requests.Response = requests.post(url, json=payload, headers=headers)
            response.raise_for_status()
            return response.json().get("token")
        except requests.exceptions.RequestException as e:
            print(f"Error during authentication: {e}")
            return None


    def getAttributes(self, deviceId: str) -> Optional[Dict[str, Any]]:
        if not self.authToken:
            print("Failed to obtain authentication token.")
            return None

        url: str = f"{self.baseUrl}/api/plugins/telemetry/DEVICE/{deviceId}/values/attributes/SHARED_SCOPE"
        headers: Dict[str, str] = {
            "accept": "application/json",
            "X-Authorization": f"Bearer {self.authToken}"
        }

        try:
            response: requests.Response = requests.get(url, headers=headers)
            response.raise_for_status()
            attributes: List[Dict[str, Any]] = response.json()
        except requests.exceptions.RequestException as e:
            print(f"Error during attribute retrieval: {e}")
            return None

        transformedData: Dict[str, Any] = {}
        for attribute in attributes:
            key = attribute['key']
            value = attribute['value']

            # Handle cases where the value is a dictionary and needs to be converted to a list
            if isinstance(value, dict):
                value = list(value.values())

            transformedData[key] = value
        return transformedData if transformedData else None


    def updateAttributes(self, deviceId: str, attributes: Dict[str, Any]) -> bool:
        if not self.authToken:
            print("Failed to obtain authentication token for updating attributes.")
            return False
        url = f"{self.baseUrl}/api/plugins/telemetry/DEVICE/{deviceId}/SHARED_SCOPE"
        headers = {
            'accept': 'application/json',
            'Content-Type': 'application/json',
            'X-Authorization': f'Bearer {self.authToken}'
        }

        try:
            response = requests.post(url, headers=headers, data=json.dumps(attributes))
            response.raise_for_status()
            print(f"Attributes updated successfully. Status Code: {response.status_code}")
            return True

        except requests.exceptions.RequestException as e:
            print(f"Error during attribute update: {e}")
            return False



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

    if not all([baseUrl, username, password]):
        print("Error: Missing environment variables.")
        return
    

    # baseUrl="https://devices.antzsystems.com"
    # username="tenant@thingsboard.org"
    # password="tenant"
    tb = ThingsboardOperations(baseUrl, username, password)


    # Device IDs (Replace with your actual device IDs)
    # sourceDeviceId = os.getenv("SOURCE_DEVICE_ID")  #  Source device ID
    # targetDeviceId = os.getenv("TARGET_DEVICE_ID")  # Target device ID
    sourceDeviceId="9047f370-c288-11ef-8b4f-2ffa6ffba425"
    targetDeviceId="0e6fe650-c288-11ef-8b4f-2ffa6ffba425"

    if not all([sourceDeviceId, targetDeviceId]):
        print("Error: Missing source or target device ID in environment variables.")
        return

    # 1. Get Attributes from the Source Device
    sourceAttributes = tb.getAttributes(sourceDeviceId)

    if sourceAttributes:
        print("Source Device Attributes:", sourceAttributes)

        # 2. Push Attributes to the Target Device one by one
        update_success = True
        for key, value in sourceAttributes.items():
            # Skip any sensitive or device-specific attributes
            if key in ['deviceId', 'deviceKey', 'secretKey']:
                continue
                
            success = tb.updateAttributes(targetDeviceId, {key: value})
            if not success:
                update_success = False
                print(f"Failed to update attribute {key}")

        if update_success:
            print(f"Successfully pushed attributes from device {sourceDeviceId} to device {targetDeviceId}.")
        else:
            print(f"Failed to push attributes from device {sourceDeviceId} to device {targetDeviceId}.")
    else:
        print(f"Failed to retrieve attributes from source device {sourceDeviceId}.")


if __name__ == "__main__":
    main()