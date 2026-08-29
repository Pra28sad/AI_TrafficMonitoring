import cv2
import numpy as np
from typing import List, Tuple, Any

_iconSize: Tuple[int, int] = (150, 150)


def overlayLocationOnMap(mapImage: np.ndarray, points: List[List[float]], vehicleNames: List[str], icon: np.ndarray) -> np.ndarray:
    copyMapImage: np.ndarray = mapImage.copy()
    for i, point in enumerate(points):
        if i >= len(vehicleNames):
            break
        vehicleName: str = vehicleNames[i]
        point_tuple: Tuple[int, int] = tuple(map(int, point))
        cv2.putText(copyMapImage, vehicleName, (point_tuple[0], point_tuple[1] - 70), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 4)
        iconResized: np.ndarray = cv2.resize(icon, _iconSize)
        iconHeight: int
        iconWidth: int
        iconHeight, iconWidth = iconResized.shape[:2]
        topLeft: Tuple[int, int] = (point_tuple[0] - iconWidth // 2, point_tuple[1] - iconHeight // 2)

        if topLeft[0] < 0:
            iconResized = iconResized[:, abs(topLeft[0]):]
            topLeft = (0, topLeft[1])
        if topLeft[1] < 0:
            iconResized = iconResized[abs(topLeft[1]):, :]
            topLeft = (topLeft[0], 0)
        if topLeft[0] + iconWidth > copyMapImage.shape[1]:
            iconResized = iconResized[:, :copyMapImage.shape[1] - topLeft[0]]
        if topLeft[1] + iconHeight > copyMapImage.shape[0]:
            iconResized = iconResized[:copyMapImage.shape[0] - topLeft[1], :]
        iconHeight, iconWidth = iconResized.shape[:2]
        if iconWidth == 0 or iconHeight == 0:
            continue
        roi = copyMapImage[topLeft[1]:topLeft[1] + iconHeight, topLeft[0]:topLeft[0] + iconWidth]
        if iconResized.shape[2] == 4:
            iconRgb: np.ndarray = iconResized[:, :, :3]
            alphaChannel: np.ndarray = iconResized[:, :, 3]
            mask: np.ndarray = alphaChannel / 255.0
            maskInv: np.ndarray = 1.0 - mask
            for c in range(3):
                roi[:, :, c] = (mask * iconRgb[:, :, c] + maskInv * roi[:, :, c])
        else:
            copyMapImage[topLeft[1]:topLeft[1] + iconHeight, topLeft[0]:topLeft[0] + iconWidth] = iconResized
    return copyMapImage


if __name__ == "__main__":
    mapImage = cv2.imread("images/baseImages/map.png")
    icon = cv2.imread("images/baseImages/vehicleLogo.jpg", cv2.IMREAD_UNCHANGED)
    points = [[100, 100], [200, 200], [-20, 10], [1000, 1000]]
    vehicleNames = ["Car", "Truck", "Bus", "Motorcycle"]
    mapImageWithIcons = overlayLocationOnMap(mapImage, points, vehicleNames, icon)
    cv2.imshow("Map with Icons", mapImageWithIcons)
    cv2.waitKey(0)
    cv2.destroyAllWindows()