import os
import platform
import subprocess

def getSystemSerialRaspberryUbuntu():
    if os.path.exists('/proc/cpuinfo'):
        try:
            with open('/proc/cpuinfo', 'r') as file:
                for line in file:
                    if line.strip().startswith('Serial'):
                        return line.split(':')[-1].strip()
                return "SerialNumberNotFound"
        except Exception as e:
            return f"Error: {e}"
    else:
        try:
            process = subprocess.Popen("sudo systemd-machine-id-setup --print-machine-id", stdout=subprocess.PIPE, shell=True)
            output, error = process.communicate()
            if error:
                return f"Error: {error.decode('utf-8')}"
            else:
                return output.decode('utf-8').strip()
        except Exception as e:
            return f"Error: {e}"

def getSystemInfo():
    systemInfo = {"systemType": "Unknown", "deviceId": "Unknown"}
    systemName = platform.system()
    if systemName == "Darwin":
        systemInfo["systemType"] = "macOS"
        try:
            result = subprocess.check_output(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], text=True)
            for line in result.split("\n"):
                if "IOPlatformSerialNumber" in line:
                    systemInfo["deviceId"] = line.split('"')[-2]
                    break
        except Exception as e:
            systemInfo["deviceId"] = f"Error: {e}"
    elif systemName == "Linux":
        try:
            with open("/sys/firmware/devicetree/base/model", "r") as file:
                modelInfo = file.read().strip().lower()
                if "raspberry" in modelInfo:
                    systemInfo["systemType"] = "RaspberryPi"
                    systemInfo["deviceId"] = getSystemSerialRaspberryUbuntu()
                    return systemInfo
                elif "nvidia jetson" in modelInfo or "edge" in modelInfo:
                    systemInfo["systemType"] = "UbuntuEdgeDevice"
                else:
                    systemInfo["systemType"] = "UbuntuSystem"
        except Exception:
            systemInfo["systemType"] = "UbuntuSystem"
        idFiles = ["/var/lib/dbus/machine-id", "/etc/machine-id"]
        for idFile in idFiles:
            try:
                with open(idFile, "r") as file:
                    systemInfo["deviceId"] = file.read().strip()
                    break
            except Exception:
                pass
    return systemInfo

if __name__ == "__main__":
    systemInformation = getSystemInfo()
    print(f"SystemType: {systemInformation['systemType']}")
    print(f"DeviceId: {systemInformation['deviceId']}")