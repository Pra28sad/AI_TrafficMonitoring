import requests
import os
from tqdm import tqdm
import datetime

serverUrl = "https://uatapi.antz.ril.com/api/v1/upload/large/file"
folderPath = "ml/weights"
localPath = "images/repeated_data/videos/b-12 leopard_trailMap_20250516_154824.mp4"
chunkSize = 50 * 1024 * 1024
accessKey = "az6519c66ec5a096.40716680"
maxRetries = 3


def uploadFileInChunks(filePath, folderPath, accessKey):
    fileSize = os.path.getsize(filePath)
    totalChunks = (fileSize + chunkSize - 1) // chunkSize
    fileName = os.path.basename(filePath)
    finalResponse = None

    print(f"\nUploading {filePath} ({fileSize / (1024 * 1024):.2f} MB) to {folderPath} in {totalChunks} chunks...\n")

    headers = {
        "X-Access-Key": accessKey
    }

    with open(filePath, "rb") as file, tqdm(total=fileSize, unit="B", unit_scale=True, desc=f"Uploading {fileName}") as progressBar:
        for chunkIndex in range(totalChunks):
            chunk = file.read(chunkSize)
            
            files = {
                "file": (fileName, chunk)
            }
            data = {
                "chunkIndex": chunkIndex,
                "totalChunks": totalChunks,
                "fileName": fileName,
                "folderPath": folderPath
            }

            retries = 0
            while retries < maxRetries:
                try:
                    response = requests.post(serverUrl, files=files, data=data, headers=headers)
                except requests.exceptions.RequestException as e:
                    print(f"\n⚠ Request Exception: {e}")
                    retries += 1
                    print(f"⚠ Error uploading chunk {chunkIndex + 1} (Attempt {retries}/{maxRetries}): Connection Error")
                    continue

                print(f"\n--- Chunk {chunkIndex + 1} - Attempt {retries + 1} Response ---")
                print(f"Status Code: {response.status_code}")
                print(f"Headers: {response.headers}")
                print(f"Raw Response Content (Decoded): {response.text}")

                if response.status_code == 200:
                    progressBar.update(len(chunk))
                    if chunkIndex == totalChunks - 1:
                        finalResponse = response.text
                    break
                else:
                    print(f"⚠ Error uploading chunk {chunkIndex + 1} (Attempt {retries + 1}/{maxRetries}): {response.text}")
                    retries += 1

            if retries == maxRetries:
                print(f"\n❌ Failed to upload chunk {chunkIndex + 1} after {maxRetries} retries. Aborting upload.")
                return False

    if finalResponse:
        print("\n🎉 Final API Response:")
        print(finalResponse)
        return True
    else:
        return False
        

def uploadAllFilesInFolder(localFolderPath, folderPath, accessKey):
    uploaded_count = 0
    failed_count = 0

    print(f"Starting upload process for folder: {localFolderPath}")
    for filename in os.listdir(localFolderPath):
        filePath = os.path.join(localFolderPath, filename)
        if os.path.isfile(filePath):
            print(f"Attempting to upload {filename}...")
            if uploadFileInChunks(filePath, folderPath, accessKey):
                uploaded_count += 1
                print(f"Successfully uploaded {filename}")
            else:
                failed_count += 1
                print(f"Failed to upload {filename}")
        else:
            print(f"Skipping {filename} as it is not a file.") # skip subfolders

    print("\n--- Upload Summary ---")
    print(f"Successfully uploaded: {uploaded_count} files")
    print(f"Failed to upload: {failed_count} files")


def uploadPath(localPath, folderPath, accessKey):
    if os.path.isfile(localPath):
        # Single file upload
        print(f"Starting upload process for file: {localPath}")
        if uploadFileInChunks(localPath, folderPath, accessKey):
            print(f"Successfully uploaded {localPath}")
        else:
            print(f"Failed to upload {localPath}")

    elif os.path.isdir(localPath):
        # Upload all files in the folder
        uploadAllFilesInFolder(localPath, folderPath, accessKey)
    else:
        print(f"Error: {localPath} is not a valid file or directory.")


# Example usage:
uploadPath(localPath, folderPath, accessKey)