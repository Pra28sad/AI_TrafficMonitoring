import os
import json
import requests
import datetime
from dotenv import load_dotenv, set_key

load_dotenv()

PROD_BASE_URL = os.getenv("PROD_BASE_URL")
PROD_USERNAME = os.getenv("PROD_USERNAME")
PROD_PASSWORD = os.getenv("PROD_PASSWORD")

def getAuthToken(url, username, password):
    authUrl = f"{url}/api/auth/login"
    payload = json.dumps({"username": username, "password": password})
    headers = {"Content-Type": "application/json"}

    try:
        response = requests.post(authUrl, headers=headers, data=payload)
        response.raise_for_status()
        return response.json()["token"]
    except requests.exceptions.RequestException as e:
        print(f"Authentication failed: {e}")
        return None


def checkDeviceExists(accessToken):
    url = f"{PROD_BASE_URL}/api/v1/{accessToken}/telemetry"
    payload = {"deviceCheckPing": "deviceCheckPing"}

    try:
        response = requests.post(url, json=payload)

        if response.status_code == 200:
            return True
        elif response.status_code == 401:
            return False
        else:
            raise Exception(f"Unexpected HTTP status code: {response.status_code}")

    except requests.exceptions.RequestException as e:
        raise Exception(f"Network error: {e}")
    except Exception as e:
        raise Exception(f"An unexpected error occurred: {e}")

def checkDevice(deviceName, bearerToken):
    url = f"{PROD_BASE_URL}/api/tenant/devices?deviceName={deviceName}"

    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {bearerToken}'
    }

    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        print(response.json())
    except Exception as e:
        raise Exception(f"An unexpected error occurred: {e}")

def createDevice(deviceName, accessToken, bearerToken, deviceProfileId="1079a6f0-bdd0-11ef-8b4f-2ffa6ffba425"):
    url = f"{PROD_BASE_URL}/api/device-with-credentials"

    payload = json.dumps({
        "device": {
            "name": deviceName,
            "deviceProfileId": {
                "id": deviceProfileId,
                "entityType": "DEVICE_PROFILE"
            }
        },
        "credentials": {
            "credentialsType": "ACCESS_TOKEN",
            "credentialsId": accessToken
        }
    })
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {bearerToken}'
    }

    try:
        response = requests.post(url, headers=headers, data=payload)
        response.raise_for_status()
        data = response.json()
        return data["id"]["id"]
    except requests.exceptions.RequestException as e:
        raise Exception(f"Network error: {e}")
    except json.JSONDecodeError:
        raise Exception(f"Failed to decode JSON response: {response.text}")
    except KeyError:
        raise Exception(f"Missing 'id' field in the response: {response.text}")
    except Exception as e:
        raise Exception(f"An unexpected error occurred: {e}")


def checkAndCreateDevice(deviceName, accessToken, bearerToken, deviceProfileId="1079a6f0-bdd0-11ef-8b4f-2ffa6ffba425"):
    try:
        deviceExists = checkDeviceExists(accessToken)
        if deviceExists:
            return {"deviceExists": True}
        else:
            print("Device does not exist, creating...")
            deviceId = createDevice(deviceName, accessToken, bearerToken, deviceProfileId)
            if deviceId:
                print(f"Device created successfully with ID: {deviceId}")
                dotenv_path = '.env'
                set_key(dotenv_path, "DEVICE_ID", deviceId)
                print(f"DEVICE_ID added to .env file: {deviceId}")

                return {"deviceExists": False, "deviceId": deviceId}
            else:
                print("Device creation failed.")
                return {"deviceExists": False}
    except Exception as e:
        print(f"Error: {e}")
        return {"deviceExists": False}


bearerToken = getAuthToken(PROD_BASE_URL, PROD_USERNAME, PROD_PASSWORD)
deviceType = "AI Camera"
import getDeviceId
systemInformation = getDeviceId.getSystemInfo()
newDeviceAccessToken = systemInformation['deviceId']
print(newDeviceAccessToken)

if bearerToken:
    timestamp = datetime.datetime.now().strftime("%d_%m_%Y_%H_%M_%S")
    deviceName = f"Device_{timestamp}"
    result = checkAndCreateDevice(deviceName, newDeviceAccessToken, bearerToken,
                                  "1079a6f0-bdd0-11ef-8b4f-2ffa6ffba425")
    # out = checkDevice(deviceName, bearerToken)
    out = checkDevice('Device_26_02_2025_15_17_01', bearerToken)
    print(out)
    if result:
        if result.get("deviceExists"):
            print("Device already exists.")
        else:
            deviceId = result.get("deviceId")
            if deviceId:
                print(f"The device ID is: {deviceId}")
            else:
                print("Failed to create the device.")
    else:
        print("Failed to get device status.")
else:
    print("Failed to retrieve authentication token.  Device creation aborted.")