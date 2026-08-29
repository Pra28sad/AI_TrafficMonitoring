import os
import requests #type: ignore
import time
from dotenv import load_dotenv #type: ignore

load_dotenv()

def uploadToServer(url, accessKey, filePaths, path):
    startTime = time.time()
    payload = {'path': path}
    files = [('files[]', (os.path.basename(file), open(file, 'rb'), 'image/png')) for file in filePaths]
    headers = {'X-Access-Key': accessKey}
    response = requests.post(url, headers=headers, data=payload, files=files)
    endTime = time.time()
    timeTaken = endTime - startTime
    print(response)
    if response.status_code == 200:
        responseData = response.json()
        return {
            "status": responseData.get("success", False),
            "url": responseData["data"][0]["path"] if "data" in responseData else None,
            "timeTaken": timeTaken,
            "message": responseData.get("message", "No message")
        }
    else:
        return {
            "status": False,
            "url": None,
            "timeTaken": timeTaken,
            "message": "Failed to upload file"
        }

if __name__ == "__main__":
    url = os.getenv("UPLOAD_URL")
    accessKey = os.getenv("ACCESS_KEY")
    filePaths = ['weights/yolov8s.pt']
    path = 'ml/weights'
    result = uploadToServer(url, accessKey, filePaths, path)
    print(result)


