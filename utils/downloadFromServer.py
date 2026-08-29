import requests
import os
import datetime

index_file="https://uatapi.antz.ril.com/api/image/download/uploaded/file?path=uploads/extra/ml/weights/2025-03-13/index_1741845404.index"
json_file="https://uatapi.antz.ril.com/api/image/download/uploaded/file?path=uploads/extra/ml/weights/2025-03-13/json_1741845319.json"
downloadUrl = "https://uatapi.antz.ril.com/api/image/download/uploaded/file?path=uploads/extra/ml/2025-03-10/index_1741597020.index"
outputFolder = "weights"


def downloadFile(downloadUrl, outputFolder):
    try:
        filename = os.path.basename(downloadUrl)
        outputPath = os.path.join(outputFolder, filename)
        absolutePath = os.path.abspath(outputPath)

        if os.path.exists(absolutePath):
            print(f"File already exists at: {absolutePath}")
            return absolutePath

        response = requests.get(downloadUrl)
        response.raise_for_status()

        os.makedirs(outputFolder, exist_ok=True)

        with open(absolutePath, "wb") as file:
            file.write(response.content)

        return absolutePath

    except requests.exceptions.RequestException as e:
        print(f"Request Exception: {e}")
        return None

    except Exception as e:
        print(f"General Exception: {e}")
        return None


def downloadFileToPath(downloadUrl, outputFilePath):
    try:
        absolutePath = outputFilePath

        if os.path.exists(absolutePath):
            print(f"File already exists at: {absolutePath}")
            return absolutePath

        response = requests.get(downloadUrl)
        response.raise_for_status()

        with open(absolutePath, "wb") as file:
            file.write(response.content)

        return absolutePath

    except requests.exceptions.RequestException as e:
        print(f"Request Exception: {e}")
        return None

    except Exception as e:
        print(f"General Exception: {e}")
        return None



def downloadWithRetries(downloadUrl, outputFolder, maxRetries = 3):
    
    if not os.path.exists(outputFolder):
        os.makedirs(outputFolder)

    filename = os.path.basename(downloadUrl)
    outputPath = os.path.join(outputFolder, filename)
    absolutePath = os.path.abspath(outputPath)
    directory = "/".join(absolutePath.split("/")[:-1])
    file_name = absolutePath.split("/")[-1]
    extension = file_name.split(".")[-1]
    file_name = file_name.split(".")[0].split("_")[:-1]
    new_file_name = "_".join(file_name) + "." + extension
    new_file_path = os.path.join(directory, new_file_name)

    # if os.path.exists(new_file_path):
    #     print(f"File already exists at: {new_file_path}")
    #     return new_file_path
    # else:
    #     print(f"File does not exist at: {new_file_path}")

    # if os.path.exists(absolutePath):
    #     print(f"File already exists at: {absolutePath}")
    #     return absolutePath

    for _ in range(maxRetries):
        filePath = downloadFileToPath(downloadUrl, new_file_path)

        print(new_file_path)

        if filePath:
            return filePath
        
    return None



def downloadMultipleFiles(files, outputFolder):
    outputFiles = []
    for file in files:
        filePath = downloadWithRetries(file, outputFolder)

        if filePath:
            print(f"File downloaded successfully to: {filePath}")
            outputFiles.append(filePath)
        else:
            print("Download failed.")
    return outputFiles


if __name__ == "__main__":
    filePath = downloadWithRetries(index_file, outputFolder)

    if filePath:
        print(f"File downloaded successfully to: {filePath}")
    else:
        print("Download failed.")
    filePath = downloadWithRetries(json_file, outputFolder)

    if filePath:
        print(f"File downloaded successfully to: {filePath}")
    else:
        print("Download failed.")