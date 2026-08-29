import json
import os
import random
import re
import shutil
import cv2
import numpy as np
import requests
import base64
import xml.etree.ElementTree as ET
from label_studio_sdk import Client
from PIL import Image
import io
import time
from typing import Any, Dict, List, Optional

class LabelStudioClient:
    def __init__(self, labelStudioUrl: str, apiKey: str, labelStudioClassificationProjectId: int, labelStudioDetectionProjectId: int):
        self.labelStudioUrl = labelStudioUrl
        self.apiKey = apiKey
        self.client = Client(url=labelStudioUrl, api_key=apiKey)
        self.session = requests.Session()
        self.session.headers.update({'Authorization': f'Token {apiKey}'})
        self.session.timeout = 200
        self.classificationProject = self.client.get_project(labelStudioClassificationProjectId)
        self.detectionProject = self.client.get_project(labelStudioDetectionProjectId)
        self.labelStudioClassificationProjectId = labelStudioClassificationProjectId
        self.labelStudioDetectionProjectId = labelStudioDetectionProjectId
        self.classificationLabelConfigCache = self.classificationProject.label_config
        self.detectionLabelConfigCache = self.detectionProject.label_config
        self.croppedImagesPath = "croppedImages"

    def _createLabelConfigFromClass(self, className: str) -> str:
        return f'''
        <View>
          <Image name="image" value="$image"/>
          <Choices name="label" toName="image">
            <Choice value="{className}"/>
          </Choices>
        </View>
        '''

    def _prepareClassificationTask(self, imageBytes: bytes, className: str) -> Dict[str, Any]:
        imageData = base64.b64encode(imageBytes).decode()
        return {
            'data': {'image': f'data:image/jpeg;base64,{imageData}'},
            'annotations': [{
                'result': [{
                    'from_name': 'label',
                    'to_name': 'image',
                    'type': 'choices',
                    'value': {'choices': [className]}
                }],
                "completed_by": 1
            }]
        }

    def _checkAndAddClassToDetectionProject(self, className: str) -> None:
        self.detectionProject.update(label_config=f'''
            <View>
            <Image name="image" value="$image"/>
            <RectangleLabels name="bboxes" toName="image">
                <Label value="{className}"/>
            </RectangleLabels>
            </View>
            ''')

    def _prepareDetectionTask(self, imageBytes: bytes, classNames: list[str], boundingBoxes: list[list[float]]):
        imageData = base64.b64encode(imageBytes).decode()
        annotations = []
        frameHeight = 702
        frameWidth = 1248
        for i in range(len(classNames)):
            xCenter = (boundingBoxes[i][0] + boundingBoxes[i][2]) / 2
            yCenter = (boundingBoxes[i][1] + boundingBoxes[i][3]) / 2
            width = boundingBoxes[i][2] - boundingBoxes[i][0]
            height = boundingBoxes[i][3] - boundingBoxes[i][1]
            annotation = {
                "original_width": 1248,
                "original_height": 702,
                "image_rotation": 0,
                'from_name': 'bboxes',
                'to_name': 'image',
                'type': 'rectanglelabels',
                'value': {
                    'x': (xCenter - width / 2) / frameWidth * 100,
                    'y': (yCenter - height / 2) / frameHeight * 100,
                    'width': width / frameWidth * 100,
                    'height': height / frameHeight * 100,
                    'rotation': 0,
                    "rectanglelabels": [classNames[i]]
                },
                'was_cancelled': False,
                'ground_truth': True,
                'origin': 'manual'
            }

            annotations.append(annotation)
        return {
            'data': {
                'image': f'data:image/jpeg;base64,{imageData}'
            },
            'annotations': [
                {
                    'result': annotations
                }
            ]
        }

    def _checkAndAddClassToClassificationProject(self, className: str) -> None:
        if not self.classificationLabelConfigCache:
            self.classificationLabelConfigCache = self.classificationProject.label_config

        labelConfig = self.classificationLabelConfigCache
        root = ET.fromstring(labelConfig)
        choicesElements = root.findall(".//Choices")
        existingClasses = [choice.get("value") for choices in choicesElements for choice in choices.findall("Choice")]

        if className not in existingClasses:
            newChoice = ET.Element('Choice', {'value': className})
            choicesElements[0].append(newChoice)

            newLabelConfig = ET.tostring(root, encoding='unicode')
            updateUrl = f"{self.client.url}/api/projects/{self.labelStudioClassificationProjectId}/"
            headers = {
                'Authorization': f'Token {self.client.api_key}',
                'Content-Type': 'application/json'
            }
            response = self.session.patch(updateUrl, headers=headers, json={'label_config': newLabelConfig})

            if response.status_code == 200:
                self.classificationLabelConfigCache = newLabelConfig
            else:
                print(f"Failed to update classification label config: {response.status_code} {response.text}")

    def _uploadTaskToLabelStudio(self, task: Dict[str, Any], projectId: int) -> None:
        try:
            project = self.client.get_project(projectId)
            project.import_tasks([task])
            del task['data']
        except Exception as e:
            print(f'Failed to upload task: {e}')

    def getProjectLabels(self, projectId):
        project = self.client.get_project(projectId)
        labelConfig = project.label_config

        labels = re.findall(r'<Label value="(.*?)"', labelConfig)
        return labels


    def pushClassification(self, imageBytes: bytes, className: str) -> None:
        startTime = time.time()
        self._checkAndAddClassToClassificationProject(className)
        task = self._prepareClassificationTask(imageBytes, className)
        self._uploadTaskToLabelStudio(task, self.labelStudioClassificationProjectId)
        endTime = time.time()
        print(f'Time taken to execute pushClassification: {endTime - startTime:.2f} seconds')

    def addNewClasses(self, newClasses):
        if not self.detectionLabelConfigCache:
             self.detectionLabelConfigCache = self.detectionProject.label_config
        labelConfig = self.detectionLabelConfigCache
        root = ET.fromstring(labelConfig)

        rectangleLabels = root.find(".//RectangleLabels")
        if rectangleLabels is None:
            print("Error: <RectangleLabels> tag not found in label config.")
            return

        existingLabels = set(label.get("value") for label in rectangleLabels.findall("Label"))
        missingLabels = set(newClasses) - existingLabels

        if not missingLabels:
            return

        for label in missingLabels:
            newLabel = ET.SubElement(rectangleLabels, "Label")
            newLabel.set("value", label)
            newLabel.set("background", "#FFA39E")

        updatedLabelConfig = ET.tostring(root, encoding='unicode')

        response = self.client.make_request("PATCH", f"/api/projects/{self.labelStudioDetectionProjectId}/",
                                            json={"label_config": updatedLabelConfig})
        if response.status_code == 200:
            self.detectionLabelConfigCache = updatedLabelConfig
        else:
            print("Failed to update project:", response.text)

    def pushDetection(self, imageBytes: bytes, classNames: list[str], boundingBoxes: list[list[float]]) -> None:
        startTime = time.time()
        self.addNewClasses(classNames)
        task = self._prepareDetectionTask(imageBytes, classNames, boundingBoxes)
        self._uploadTaskToLabelStudio(task, self.labelStudioDetectionProjectId)
        endTime = time.time()
        print(f'Time taken to execute pushDetection: {endTime - startTime:.2f} seconds')

    def send_to_label_studio(self, trackerId: int) -> None:
        all_images = os.listdir(os.path.join(self.croppedImagesPath, str(trackerId)))
        for image in all_images:
            imagePath = os.path.join(self.croppedImagesPath, str(trackerId), image)
            imageBytes = imageToBytes(imagePath)
            self.pushClassification(imageBytes, "unknown")

        shutil.rmtree(os.path.join(self.croppedImagesPath, str(trackerId)))

def imageToBytes(imagePath: str) -> bytes:
    img = cv2.imread(imagePath)
    _, buffer = cv2.imencode('.jpg', img)
    return buffer.tobytes()


if __name__ == "__main__":
    labelStudioUrl = 'https://52fb-116-50-70-25.ngrok-free.app'
    apiKey = '2fdb663487c454d4760470f89dc791b336557d24'
    labelStudioClassificationProjectId = 176
    labelStudioDetectionProjectId = 171
    imagePath = 'images/derivedImages/annotatedFrame.jpg'
    classLabel = 'aditya'


    # Example usage for Classification
    classificationClient = LabelStudioClient(labelStudioUrl, apiKey, labelStudioClassificationProjectId, labelStudioDetectionProjectId)
    imageBytes = imageToBytes(imagePath)
    classificationClient.pushClassification(imageBytes, "adii")


    # Example usage for Detection
    detectionClient = LabelStudioClient(labelStudioUrl, apiKey, labelStudioClassificationProjectId, labelStudioDetectionProjectId)
    boundingBoxes = [[869.49, 3.95, 970.11, 83.43], [329.15, 25.29, 445.66, 76.36]]
    classNames = ['class3', 'class2']
    detectionClient.pushDetection(imageBytes, classNames, boundingBoxes)