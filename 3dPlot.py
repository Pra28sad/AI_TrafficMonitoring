import os
import gc
import cv2
import time
import colorsys
import matplotlib
import numpy as np
import urllib.parse
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


class Plot3D:
    def __init__(self, cameraParams, planePoints, outputDir="outputs"):
        self.cameraParams = cameraParams
        self.planePoints = planePoints
        self.outputDir = outputDir
        os.makedirs(self.outputDir, exist_ok=True)
        self.colorMap = {}
        self.usedColors = set()

    def generateDistinctColor(self):
        goldenRatio = 0.618033988749895

        for _ in range(20):
            hue = np.random.random()
            hue += goldenRatio
            hue %= 1

            rgb = colorsys.hsv_to_rgb(hue, 0.8, 0.95)
            colorName = f'#{int(rgb[0]*255):02x}{int(rgb[1]*255):02x}{int(rgb[2]*255):02x}'

            if colorName not in self.usedColors:
                self.usedColors.add(colorName)
                return colorName

        return f'#{np.random.randint(0, 256):02x}{np.random.randint(0, 256):02x}{np.random.randint(0, 256):02x}'

    def getColor(self, className):
        if className not in self.colorMap:
            self.colorMap[className] = self.generateDistinctColor()
        return self.colorMap[className]

    def create3DPlot(self, detections, labels):
        if detections.shape[1] == 0:
            return None

        plt.rcParams['figure.dpi'] = 100
        fig = plt.figure(figsize=(7.5, 5))

        ax1 = fig.add_subplot(111, projection='3d')
        ax1.set_xlim([0, self.cameraParams['width']])
        ax1.set_ylim([0, self.cameraParams['height']])
        ax1.set_zlim([0, self.cameraParams['height']])
        ax1.view_init(elev=20, azim=45)

        planePolygon = Poly3DCollection([self.planePoints], alpha=0.3, color="gray")
        ax1.add_collection3d(planePolygon)

        for i in range(len(self.planePoints)):
            p1 = self.planePoints[i]
            p2 = self.planePoints[(i + 1) % len(self.planePoints)]
            ax1.plot([p1[0], p2[0]], [p1[1], p2[1]], [p1[2], p2[2]],
                     color="black", alpha=0.5, linewidth=1)

        ax1.scatter(*self.cameraParams['pos'], color='green', s=100, label='Camera Position')

        for i in range(detections.shape[1]):
            point = detections[:, i]
            label = labels[i]
            color = self.getColor(label)

            ax1.plot([self.cameraParams['pos'][0], point[0]],
                     [self.cameraParams['pos'][1], point[1]],
                     [self.cameraParams['pos'][2], point[2]],
                     color=color, alpha=0.5)

            ax1.scatter(*point, color=color, s=100, label=f"{label}")

        ax1.set_xlabel(None)
        ax1.set_ylabel(None)
        ax1.set_zlabel(None)
        ax1.set_title("3D View Of Vehicle Location")
        ax1.grid(True)
        ax1.legend()

        plt.tight_layout()

        fig.canvas.draw()
        buf = fig.canvas.buffer_rgba()
        plotImage = np.asarray(buf)[:, :, :3]
        plotImage = cv2.resize(plotImage, (750, 500))
        plt.close(fig)
        del fig, ax1, planePolygon
        gc.collect()
        return plotImage

    def generate3DPlot(self, frame, vehicleName, centerX, centerY, width):
        detections = [(centerX, centerY, width)]
        labels = [vehicleName]

        detectedPoints = []
        for x, y, w in detections:
            centerX = x
            centerY = y
            point = np.array([centerX, centerY, w])
            detectedPoints.append(point)

        detectedPoints = np.array(detectedPoints).T if detectedPoints else np.zeros((3, 0))

        plotImage = self.create3DPlot(detectedPoints, labels)

        if plotImage is not None:
            return plotImage
        else:
            return frame

    def processVideo(self, videoPath, modelPath, confidenceThreshold=0.3, skipFrames=3, loopVideo=False, maxRetries=5, retryDelay=10, saveVideo=False):
        from ultralytics import YOLO
        model = YOLO(modelPath)

        cap = cv2.VideoCapture(videoPath)
        if not cap.isOpened():
            raise ValueError(f"Could not open video: {videoPath}")

        frameWidth = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        frameHeight = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        totalFrames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        isUrl = urllib.parse.urlparse(videoPath).scheme in ('http', 'https')

        frameCount = 0
        processedFrameCount = 0
        videoWriter = None

        outputVideoPath = os.path.join(self.outputDir, "3DOutput.mp4")

        if saveVideo and not isUrl:
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            videoWriter = cv2.VideoWriter(outputVideoPath, fourcc, fps, (frameWidth, frameHeight))

        while True:
            ret, frame = cap.read()
            if not ret:
                if loopVideo:
                    retries = 0
                    while retries < maxRetries:
                        cap.release()
                        print(f"Attempting to reconnect to video source in {retryDelay} seconds (Attempt {retries + 1}/{maxRetries})...")
                        time.sleep(retryDelay)
                        cap = cv2.VideoCapture(videoPath)
                        if cap.isOpened():
                            print("Successfully reconnected to video source.")
                            frameCount = 0
                            break
                        else:
                            print("Failed to reconnect.")
                            retries += 1

                    if not cap.isOpened():
                        print("Max reconnection attempts reached. Exiting.")
                        break
                    else:
                        continue
                else:
                    break

            frameCount += 1

            if frameCount % (skipFrames + 1) != 0:
                continue

            processedFrameCount += 1

            resizedFrame = cv2.resize(frame, (frameWidth, frameHeight))

            results = model(resizedFrame, conf=confidenceThreshold, verbose=False)

            for box in results[0].boxes:
                if float(box.conf) >= confidenceThreshold:
                    classId = int(box.cls)
                    vehicleName = model.names[classId]
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    centerX = (x1 + x2) / 2
                    centerY = (y1 + y2) / 2
                    width = (y2 - y1)

                    visualizedFrame = self.generate3DPlot(resizedFrame, vehicleName, centerX, centerY, width)

                    originalFramePath = os.path.join(self.outputDir, f"originalFrame_3D.jpg")
                    cv2.imwrite(originalFramePath, resizedFrame)

                    if visualizedFrame is not resizedFrame:
                        visualizedFramePath = os.path.join(self.outputDir, f"3DVisualizedFrame.jpg")
                        cv2.imwrite(visualizedFramePath, cv2.cvtColor(visualizedFrame, cv2.COLOR_RGB2BGR))

                    if saveVideo and not isUrl:
                        if videoWriter is not None:
                            if visualizedFrame.shape[:2] != (frameHeight, frameWidth):
                                visualizedFrame = cv2.resize(visualizedFrame, (frameWidth, frameHeight))

                            videoWriter.write(cv2.cvtColor(visualizedFrame, cv2.COLOR_RGB2BGR))
                    del visualizedFrame

                    break

            print(f"Frame {frameCount}; Processed: {processedFrameCount}")
            del results, frame, resizedFrame
            gc.collect()

        if videoWriter is not None:
            videoWriter.release()
            print(f"Saved video segment: {outputVideoPath}")

        cap.release()
        cv2.destroyAllWindows()
        print("Video processing complete.")


if __name__ == "__main__":
    cameraParams = {
        'height': 720,
        'width': 1280,
        'pos': np.array([640, 360, 720]),
        'angles': [-np.pi/3],
        'order': 'x'
    }

    planeHeight = cameraParams['height'] / 2
    planePoints = np.array([
        [0, 0, planeHeight],
        [cameraParams['width'], 0, planeHeight],
        [cameraParams['width'], cameraParams['height'], planeHeight],
        [0, cameraParams['height'], planeHeight]
    ])


    processor = Plot3D(
        cameraParams=cameraParams,
        planePoints=planePoints,
        outputDir="images"
    )

    # videoPath="http://127.0.0.1:8000/video"
    processor.processVideo(
        videoPath="videos/angel_15.mp4",
        modelPath="weights/yolov8s.pt",
        confidenceThreshold=0.3,
        skipFrames=3,
        loopVideo=False,
        saveVideo=True
    )