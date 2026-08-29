import os
import json
import requests
from dotenv import load_dotenv
from typing import Dict, Any, List, Optional

load_dotenv()

class ThingsboardOperations:
    def __init__(self, env_name: str, baseUrl: str, username: str, password: str):
        self.env_name = env_name
        self.baseUrl = baseUrl
        self.username = username
        self.password = password
        self.authToken = self._getAuthToken()
        if not self.authToken:
            print(f"Error: Failed to obtain authentication token for {self.env_name} environment.")

    def _getAuthToken(self) -> Optional[str]:
        url = f"{self.baseUrl}/api/auth/login"
        payload: Dict[str, str] = {
            "username": self.username,
            "password": self.password
        }
        headers: Dict[str, str] = {
            "accept": "application/json",
            "Content-Type": "application/json"
        }

        print(f"Attempting to authenticate with {self.env_name} environment at {self.baseUrl}...")
        try:
            response: requests.Response = requests.post(url, json=payload, headers=headers, timeout=10)
            response.raise_for_status()
            token = response.json().get("token")
            if token:
                print(f"Successfully authenticated with {self.env_name} environment.")
                return token
            else:
                print(f"Authentication failed for {self.env_name}: Token not found in response.")
                return None
        except requests.exceptions.Timeout:
            print(f"Error during authentication with {self.env_name}: Request timed out.")
            return None
        except requests.exceptions.RequestException as e:
            print(f"Error during authentication with {self.env_name}: {e}")
            if hasattr(e, 'response') and e.response is not None:
                try:
                    print(f"Response status: {e.response.status_code}")
                    print(f"Response body: {e.response.text}")
                except Exception:
                    pass
            return None

    def getAttributes(self, deviceId: str) -> Optional[Dict[str, Any]]:
        if not self.authToken:
            print(f"({self.env_name}) Cannot get attributes: No authentication token.")
            return None

        url: str = f"{self.baseUrl}/api/plugins/telemetry/DEVICE/{deviceId}/values/attributes/SHARED_SCOPE"
        headers: Dict[str, str] = {
            "accept": "application/json",
            "X-Authorization": f"Bearer {self.authToken}"
        }

        print(f"({self.env_name}) Getting attributes for device {deviceId}...")
        try:
            response: requests.Response = requests.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            attributes: List[Dict[str, Any]] = response.json()
            print(f"({self.env_name}) Successfully retrieved {len(attributes)} attributes for device {deviceId}.")
        except requests.exceptions.Timeout:
             print(f"Error during attribute retrieval from {self.env_name}: Request timed out.")
             return None
        except requests.exceptions.RequestException as e:
            print(f"Error during attribute retrieval from {self.env_name} for device {deviceId}: {e}")
            if hasattr(e, 'response') and e.response is not None:
                 try:
                     print(f"Response status: {e.response.status_code}")
                     print(f"Response body: {e.response.text}")
                 except Exception:
                     pass
            return None

        transformedData: Dict[str, Any] = {}
        for attribute in attributes:
            key = attribute.get('key')
            value = attribute.get('value')
            if key is None:
                print(f"({self.env_name}) Warning: Found attribute without a key for device {deviceId}. Skipping.")
                continue

            if isinstance(value, str):
                try:
                    if (value.startswith('{') and value.endswith('}')) or \
                       (value.startswith('[') and value.endswith(']')):
                         value = json.loads(value)
                except json.JSONDecodeError:
                    pass

            transformedData[key] = value

        return transformedData if transformedData else None

    def updateAttributes(self, deviceId: str, attributes: Dict[str, Any]) -> bool:
        if not self.authToken:
            print(f"({self.env_name}) Cannot update attributes: No authentication token.")
            return False
        if not attributes:
             print(f"({self.env_name}) No attributes provided to update for device {deviceId}.")
             return True

        url = f"{self.baseUrl}/api/plugins/telemetry/DEVICE/{deviceId}/SHARED_SCOPE"
        headers = {
            'accept': 'application/json',
            'Content-Type': 'application/json',
            'X-Authorization': f'Bearer {self.authToken}'
        }

        payload = json.dumps(attributes)

        print(f"({self.env_name}) Updating {len(attributes)} attributes for device {deviceId}...")
        try:
            response = requests.post(url, headers=headers, data=payload, timeout=15)
            response.raise_for_status()
            if response.status_code == 200:
                print(f"({self.env_name}) Attributes updated successfully for device {deviceId}. Status Code: {response.status_code}")
                return True
            else:
                print(f"({self.env_name}) Attribute update for device {deviceId} returned status {response.status_code}. Response: {response.text}")
                return False

        except requests.exceptions.Timeout:
             print(f"Error during attribute update for {self.env_name}: Request timed out.")
             return False
        except requests.exceptions.RequestException as e:
            print(f"Error during attribute update for {self.env_name} device {deviceId}: {e}")
            if hasattr(e, 'response') and e.response is not None:
                 try:
                     print(f"Response status: {e.response.status_code}")
                     print(f"Response body: {e.response.text}")
                 except Exception:
                     pass
            return False


def main():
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

    source_env_name = os.getenv("SOURCE_ENV", "prod").lower()
    target_env_name = os.getenv("TARGET_ENV", "prod").lower()

    print(f"Source Environment: {source_env_name}")
    print(f"Target Environment: {target_env_name}")

    source_config = environments.get(source_env_name)
    target_config = environments.get(target_env_name)

    if not source_config:
        print(f"Error: Invalid source environment '{source_env_name}'. Choose from: {list(environments.keys())}")
        return
    if not target_config:
        print(f"Error: Invalid target environment '{target_env_name}'. Choose from: {list(environments.keys())}")
        return

    source_baseUrl = source_config.get("baseUrl")
    source_username = source_config.get("username")
    source_password = source_config.get("password")
    if not all([source_baseUrl, source_username, source_password]):
        print(f"Error: Missing environment variables for source environment '{source_env_name}'. "
              f"Need {source_env_name.upper()}_BASE_URL, {source_env_name.upper()}_USERNAME, {source_env_name.upper()}_PASSWORD")
        return

    target_baseUrl = target_config.get("baseUrl")
    target_username = target_config.get("username")
    target_password = target_config.get("password")
    if not all([target_baseUrl, target_username, target_password]):
        print(f"Error: Missing environment variables for target environment '{target_env_name}'. "
              f"Need {target_env_name.upper()}_BASE_URL, {target_env_name.upper()}_USERNAME, {target_env_name.upper()}_PASSWORD")
        return

    sourceDeviceId = os.getenv("SOURCE_DEVICE_ID")
    targetDeviceId = os.getenv("TARGET_DEVICE_ID")

    # sourceDeviceId = "5ef827a0-5bf2-11f0-982e-79b9142a0f3b"
    # targetDeviceId = "a81674c0-6631-11f0-a9ee-1f425d621a0c"

    if not sourceDeviceId:
        print("Error: Missing SOURCE_DEVICE_ID environment variable.")
        return
    if not targetDeviceId:
        print("Error: Missing TARGET_DEVICE_ID environment variable.")
        return

    print(f"Source Device ID: {sourceDeviceId}")
    print(f"Target Device ID: {targetDeviceId}")

    try:
        source_tb = ThingsboardOperations(source_env_name, source_baseUrl, source_username, source_password)
        if not source_tb.authToken: return

        target_tb = ThingsboardOperations(target_env_name, target_baseUrl, target_username, target_password)
        if not target_tb.authToken: return

    except Exception as e:
        print(f"Error initializing Thingsboard clients: {e}")
        return

    print("-" * 20)
    sourceAttributes = source_tb.getAttributes(sourceDeviceId)

    if sourceAttributes:
        print(f"\nRetrieved {len(sourceAttributes)} attributes from Source ({source_env_name}) Device ({sourceDeviceId}):")

        attributes_to_push = {}
        skipped_keys = ['deviceId', 'deviceKey', 'secretKey', 'deviceName']
        for key, value in sourceAttributes.items():
            if key in skipped_keys:
                print(f" - Skipping attribute '{key}'")
                continue
            attributes_to_push[key] = value

        if not attributes_to_push:
             print("\nNo attributes eligible for pushing after filtering.")
             return

        print("-" * 20)
        print(f"\nAttempting to push {len(attributes_to_push)} attributes to Target ({target_env_name}) Device ({targetDeviceId})...")

        success = target_tb.updateAttributes(targetDeviceId, attributes_to_push)

        print("-" * 20)
        if success:
            print(f"\nSuccessfully pushed attributes from {source_env_name} device {sourceDeviceId} to {target_env_name} device {targetDeviceId}.")
        else:
            print(f"\nFailed to push attributes from {source_env_name} device {sourceDeviceId} to {target_env_name} device {targetDeviceId}.")
    else:
        print(f"\nFailed to retrieve attributes from source device {sourceDeviceId} in {source_env_name} environment.")
        print("-" * 20)


if __name__ == "__main__":
    main()