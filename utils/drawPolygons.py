import cv2
import numpy as np


def draw_boundaries(frame, boundaries, color=(0, 0, 255), thickness=2):
    """Draw the 'boundaries' polygon if not empty/None."""
    if not boundaries:
        return frame
    
    pts = np.array(boundaries, np.int32).reshape((-1, 1, 2))
    cv2.polylines(frame, [pts], True, color, thickness)
    
    cx, cy = np.mean(pts[:, 0, :], axis=0).astype(int)
    cv2.putText(frame, "Boundaries", (cx, cy), cv2.FONT_HERSHEY_SIMPLEX,
                0.7, (255, 255, 255), 2, cv2.LINE_AA)
    return frame


def draw_camera_view(frame, coords, color=(255, 0, 0), thickness=2):
    """Draw the 'cameraViewMappingCoordinates' polygon if not empty/None."""
    if not coords:
        return frame
    
    pts = np.array(coords, np.int32).reshape((-1, 1, 2))
    cv2.polylines(frame, [pts], True, color, thickness)
    
    cx, cy = np.mean(pts[:, 0, :], axis=0).astype(int)
    cv2.putText(frame, "Camera View", (cx, cy), cv2.FONT_HERSHEY_SIMPLEX,
                0.7, (255, 255, 255), 2, cv2.LINE_AA)
    return frame


def draw_bird_eye_view(frame, coords, color=(0, 255, 0), thickness=2):
    """Draw the 'birdEyeViewMappingCoordinates' polygon if not empty/None."""
    if not coords:
        return frame
    
    pts = np.array(coords, np.int32).reshape((-1, 1, 2))
    cv2.polylines(frame, [pts], True, color, thickness)
    
    cx, cy = np.mean(pts[:, 0, :], axis=0).astype(int)
    cv2.putText(frame, "Bird Eye View", (cx, cy), cv2.FONT_HERSHEY_SIMPLEX,
                0.7, (255, 255, 255), 2, cv2.LINE_AA)
    return frame


# def draw_regions(frame, regions, color=(0, 255, 255), thickness=2):
#     """
#     Draw polygons from 'regions' list if not empty/None.
#     regions = [{"RegionName": [[x,y], [x,y], ...]}, {...}]
#     """
#     if not regions:
#         return frame
    
#     for region in regions:
#         for name, coords in region.items():
#             if not coords:
#                 continue
#             pts = np.array(coords, np.int32).reshape((-1, 1, 2))
#             cv2.polylines(frame, [pts], True, color, thickness)
            
#             cx, cy = np.mean(pts[:, 0, :], axis=0).astype(int)
#             cv2.putText(frame, name, (cx, cy), cv2.FONT_HERSHEY_SIMPLEX,
#                         0.6, (255, 255, 255), 2, cv2.LINE_AA)
#     return frame

def draw_regions(frame, regions, color=(255, 191, 0), thickness=2, occupancies=None):
    """
    Draw polygons from 'regions'.
    - Can be a dict {name: coords}
    - Or a list of dicts [{name: coords}, ...]
    """
    if not regions:
        return frame

    # If it's a string by mistake, skip
    if isinstance(regions, str):
        return frame

    # Normalize to list of dicts
    if isinstance(regions, dict):
        regions = [regions]

    for region in regions:
        if not isinstance(region, dict):
            continue  # skip invalid entries

        for name, coords in region.items():
            if not coords:
                continue
            try:
                pts = np.array(coords, np.int32).reshape((-1, 1, 2))
                
                # Determine colors based on region ID to match frontend:
                # boundaries: red (68, 68, 239) BGR
                # R5: orange (11, 158, 245) BGR
                # others: cyan (212, 182, 6) BGR
                if name.lower() == 'boundaries':
                    r_color = (68, 68, 239)
                elif name.upper() == 'R5':
                    r_color = (11, 158, 245)
                else:
                    r_color = (212, 182, 6)
                
                cv2.polylines(frame, [pts], True, r_color, thickness)

                # Draw semi-transparent overlay fill
                overlay = frame.copy()
                cv2.fillPoly(overlay, [pts], r_color)
                cv2.addWeighted(overlay, 0.12, frame, 0.88, 0, frame)

                cx, cy = np.mean(pts[:, 0, :], axis=0).astype(int)
                count = occupancies.get(name, 0) if occupancies else 0
                label_txt = f"{name} ({count})"
                
                # Dynamic backdrop size
                (w, h), baseline = cv2.getTextSize(label_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
                # Draw black badge box
                cv2.rectangle(frame, (cx - 5, cy - h - 10), (cx + w + 5, cy + baseline), (15, 15, 15), -1)
                cv2.rectangle(frame, (cx - 5, cy - h - 10), (cx + w + 5, cy + baseline), r_color, 1)
                # Draw text inside box
                cv2.putText(frame, label_txt, (cx, cy - 2), cv2.FONT_HERSHEY_SIMPLEX,
                            0.55, (255, 255, 255), 2, cv2.LINE_AA)
            except Exception as e:
                print(f"Skipping region {name} due to error: {e}")

    return frame
