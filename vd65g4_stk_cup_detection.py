import os
import cv2
import numpy as np
from collections import deque

from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow


bits_per_pixel = BITS_8

# -----------------------------
# Init sensor board
# -----------------------------
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

# Sensor configuration
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 800)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 700)
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)

# Start stream
sensor_dll.start_stream()

# Display helper
smart_imshow = SmartImshow(os.path.basename(__file__))

# Optional temporal buffer
frames = deque(maxlen=3)


def ellipse_center(det):
    if det["ellipse"] is not None:
        return det["ellipse"][0]
    x, y, w, h = det["bbox"]
    return (x + w / 2.0, y + h / 2.0)


def remove_duplicates_by_center(detections, distance_threshold=20):
    if not detections:
        return []

    detections = sorted(detections, key=lambda d: d["score"], reverse=True)
    filtered = []

    for det in detections:
        cx1, cy1 = ellipse_center(det)
        keep = True

        for kept in filtered:
            cx2, cy2 = ellipse_center(kept)
            dist = np.hypot(cx1 - cx2, cy1 - cy2)

            if dist < distance_threshold:
                keep = False
                break

        if keep:
            filtered.append(det)

    return filtered

def box_iou(box_a, box_b):
    x1, y1, w1, h1 = box_a
    x2, y2, w2, h2 = box_b

    xa = max(x1, x2)
    ya = max(y1, y2)
    xb = min(x1 + w1, x2 + w2)
    yb = min(y1 + h1, y2 + h2)

    inter_w = max(0, xb - xa)
    inter_h = max(0, yb - ya)
    inter_area = inter_w * inter_h

    area_a = w1 * h1
    area_b = w2 * h2
    union_area = area_a + area_b - inter_area

    if union_area == 0:
        return 0.0

    return inter_area / float(union_area)


def remove_duplicate_detections(detections, iou_threshold=0.4):
    if not detections:
        return []

    detections = sorted(detections, key=lambda d: d["area"], reverse=True)
    filtered = []

    for det in detections:
        keep = True
        for kept in filtered:
            if box_iou(det["bbox"], kept["bbox"]) > iou_threshold:
                keep = False
                break
        if keep:
            filtered.append(det)

    return filtered

# 1st try
def detect_cup_candidates(gray):
    display_debug = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    blurred = cv2.GaussianBlur(gray, (7, 7), 0)
    edges = cv2.Canny(blurred, 40, 120)

    kernel = np.ones((5, 5), np.uint8)
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)

    contours, hierarchy = cv2.findContours(
        closed,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    detections = []
    img_area = gray.shape[0] * gray.shape[1]
    min_area = max(1200, int(img_area * 0.001))

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area:
            cv2.putText(
                display_debug,
                "area < min_area",
                (20, 500),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )
            continue

        peri = cv2.arcLength(cnt, True)
        if peri <= 0:
            cv2.putText(
                display_debug,
                "Peri <=0",
                (20, 520),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )
            continue

        x, y, w, h = cv2.boundingRect(cnt)
        if w < 25 or h < 25:
            cv2.putText(
                display_debug,
                "w < 25 or h < 25",
                (20, 540),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )
            continue

        aspect_ratio = w / float(h) if h > 0 else 0
        if not (0.8 < aspect_ratio < 1.25):
            cv2.putText(
                display_debug,
                "0.8 < aspect_ratio < 1.25",
                (20, 560),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )
            continue

        circularity = (4 * np.pi * area) / (peri * peri)

        hull = cv2.convexHull(cnt)
        hull_area = cv2.contourArea(hull)
        solidity = area / float(hull_area) if hull_area > 0 else 0

        rect_area = w * h
        extent = area / float(rect_area) if rect_area > 0 else 0

        ellipse = None
        ellipse_ratio = None

        if len(cnt) >= 5:
            ellipse = cv2.fitEllipse(cnt)
            (_, _), axes, _ = ellipse
            major_axis = max(axes)
            minor_axis = min(axes)
            ellipse_ratio = minor_axis / major_axis if major_axis > 0 else 0

        if not (0.75 < circularity < 1.10):
            cv2.putText(
                display_debug,
                "0.75 < circularity < 1.10",
                (20, 580),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )
            continue

        if solidity <= 0.85:
            cv2.putText(
                display_debug,
                "solidity <= 0.85",
                (20, 600),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )
            continue

        if not (0.60 < extent < 0.90):
            continue

        if ellipse_ratio is not None and ellipse_ratio < 0.55:
            cv2.putText(
                display_debug,
                "ellipse_ratio",
                (20, 620),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )
            continue

        detections.append({
            "bbox": (x, y, w, h),
            "area": area,
            "solidity": solidity,
            "extent": extent,
            "circularity": circularity,
            "ellipse": ellipse,
            "ellipse_ratio": ellipse_ratio,
            "contour": cnt
        })

    detections = remove_duplicate_detections(detections, iou_threshold=0.4)

    for det in detections:
        x, y, w, h = det["bbox"]
        ellipse = det["ellipse"]
        cnt = det["contour"]

        cv2.rectangle(display_debug, (x, y), (x + w, y + h), (0, 255, 0), 2)

        center_x, center_y = None, None

        if ellipse is not None:
            cv2.ellipse(display_debug, ellipse, (255, 0, 0), 2)
            center_x = int(ellipse[0][0])
            center_y = int(ellipse[0][1])
        else:
            M = cv2.moments(cnt)
            if M["m00"] != 0:
                center_x = int(M["m10"] / M["m00"])
                center_y = int(M["m01"] / M["m00"])

        if center_x is not None and center_y is not None:
            cv2.drawMarker(
                display_debug,
                (center_x, center_y),
                (0, 0, 255),
                markerType=cv2.MARKER_CROSS,
                markerSize=20,
                thickness=2
            )

            cv2.putText(
                display_debug,
                f"({center_x-x},{center_y-y})",
                (center_x + 10, center_y - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (0, 0, 255),
                1
            )

        cv2.putText(
            display_debug,
            "Cup Top",
            (x, max(20, y - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

        cv2.putText(
            display_debug,
            f"height={h} width={w}",
            (x, y + h + 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (0, 255, 255),
            1
        )

    return display_debug, detections,blurred, edges, closed


def detect_cup_candidates_handled(gray):
    display_debug = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    # Preprocessing
    blurred = cv2.GaussianBlur(gray, (7, 7), 0)
    edges = cv2.Canny(blurred, 40, 120)

    kernel = np.ones((5, 5), np.uint8)
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)

    # Tree retrieval helps capture inner/child contours such as rim/opening
    contours, hierarchy = cv2.findContours(
        closed,
        cv2.RETR_TREE,
        cv2.CHAIN_APPROX_SIMPLE
    )

    detections = []
    img_h, img_w = gray.shape[:2]
    print(f"img_h = {img_h}, img_w = {img_w}")
    img_area = img_h * img_w
    min_area = max(1200, int(img_area * 0.001))
    print(f"min_area = {min_area}, img_are = {img_area}")
    for i, cnt in enumerate(contours):
        area = cv2.contourArea(cnt)
        if area < min_area:
            continue

        x, y, w, h = cv2.boundingRect(cnt)
        if w < 25 or h < 25:
            continue

        peri = cv2.arcLength(cnt, True)
        if peri <= 0:
            continue

        # Keep circularity but relax it for handled/irregular contours
        circularity = (4 * np.pi * area) / (peri * peri)

        hull = cv2.convexHull(cnt)
        hull_area = cv2.contourArea(hull)
        solidity = area / float(hull_area) if hull_area > 0 else 0

        rect_area = w * h
        extent = area / float(rect_area) if rect_area > 0 else 0

        # Ellipse fit is now the main criterion
        ellipse = None
        ellipse_ratio = 0
        ellipse_area = 0
        area_to_ellipse = 0
        angle = 0

        if len(cnt) >= 5:
            try:
                ellipse = cv2.fitEllipse(cnt)
                (cx, cy), axes, angle = ellipse
                major = max(axes)
                minor = min(axes)

                if major <= 0 or minor <= 0:
                    continue

                ellipse_ratio = minor / major
                ellipse_area = np.pi * (major / 2.0) * (minor / 2.0)
                area_to_ellipse = area / ellipse_area if ellipse_area > 0 else 0
            except cv2.error:
                continue
        else:
            continue

        # Filter based primarily on ellipse plausibility
        # More tolerant than the previous "round compact blob" logic
        if major < 20 or minor < 15:
            continue

        # Ellipse not too flat
        if ellipse_ratio < 0.35:
            continue

        # Contour should have some meaningful shape support
        if circularity < 0.30:
            continue

        # Handles often reduce solidity, so keep this low enough
        if solidity < 0.55:
            continue

        # Extent can vary due to handle and perspective
        if extent < 0.30:
            continue

        # Area consistency with fitted ellipse:
        # if contour approximates an opening/rim, ratio should be plausible
        if not (0.35 < area_to_ellipse < 1.25):
            continue

        # Prefer contours that look like plausible cup openings
        # Higher score = better detection
        score = (
            2.5 * ellipse_ratio +
            1.5 * min(circularity, 1.0) +
            1.0 * solidity +
            1.0 * min(area_to_ellipse, 1.0)
        )

        # Bonus if contour has a parent or child, often useful for cup rim structures
        has_hierarchy_bonus = 0
        if hierarchy is not None:
            h = hierarchy[0][i]
            parent_idx = h[3]
            child_idx = h[2]
            if parent_idx != -1 or child_idx != -1:
                has_hierarchy_bonus = 0.3
                score += has_hierarchy_bonus

        detections.append({
            "bbox": (x, y, w, h),
            "area": area,
            "solidity": solidity,
            "extent": extent,
            "circularity": circularity,
            "ellipse": ellipse,
            "ellipse_ratio": ellipse_ratio,
            "ellipse_area": ellipse_area,
            "area_to_ellipse": area_to_ellipse,
            "score": score,
            "contour": cnt,
            "angle": angle
        })

    # Remove duplicates by center distance
    detections = remove_duplicates_by_center(detections, distance_threshold=22)

    # Draw results
    for det in detections:
        x, y, w, h = det["bbox"]
        cnt = det["contour"]
        ellipse = det["ellipse"]

        # Bounding box
        #cv2.rectangle(display_debug, (x, y), (x + w, y + h), (0, 255, 0), 2)
        x, y, w, h = cv2.boundingRect(cnt)
        if w < 25 or h < 25:
            continue
        center_x, center_y = None, None

        if ellipse is not None:
            cv2.ellipse(display_debug, ellipse, (255, 0, 0), 2)
            center_x = int(ellipse[0][0])
            center_y = int(ellipse[0][1])
        else:
            M = cv2.moments(cnt)
            if M["m00"] != 0:
                center_x = int(M["m10"] / M["m00"])
                center_y = int(M["m01"] / M["m00"])

        if center_x is not None and center_y is not None:
            cv2.drawMarker(
                display_debug,
                (center_x, center_y),
                (0, 0, 255),
                markerType=cv2.MARKER_CROSS,
                markerSize=20,
                thickness=2
            )

            cv2.putText(
                display_debug,
                f"({center_x},{center_y})",
                (center_x + 8, center_y - 8),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (0, 0, 255),
                1
            )

        cv2.putText(
            display_debug,
            "Cup Top",
            (x, max(20, y - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

        cv2.putText(
            display_debug,
            f"ER={det['ellipse_ratio']:.2f} C={det['circularity']:.2f}",
            (x, y + h + 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (0, 255, 255),
            1
        )

        cv2.putText(
            display_debug,
            f"S={det['solidity']:.2f} AE={det['area_to_ellipse']:.2f}",
            (x, y + h + 34),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (255, 255, 0),
            1
        )

    return display_debug, detections, blurred, edges, closed

# draw contours
def draw_contoures(gray):
    display_debug = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    blurred = cv2.GaussianBlur(display_debug, (7, 7), 0)
    edges = cv2.Canny(display_debug, 100, 200)

    kernel = np.ones((5, 5), np.uint8)
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)

    contours, hierarchy = cv2.findContours(
        edges,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )
    print('Number of object : %d'%(len(contours)))
    for i, cnt in enumerate(contours):
        hull = cv2.convexHull(cnt)
        cv2.drawContours(closed, [hull], -1, (0, 0, 255), 4)
        #cv2.drawContours(closed, [cnt], -1, (255,0,0), 4)
    return closed, edges

while True:
    metadata, image = sensor_dll.get_image()

    # Convert Bayer to grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_BAYER_GB2GRAY)

    # Optional temporal smoothing
    frames.append(gray)
    if len(frames) == 3:
        gray_proc = np.mean(np.stack(frames, axis=0), axis=0).astype(np.uint8)
    else:
        gray_proc = gray

    #closed, edges = draw_contoures(gray_proc)
    debug_img, detections, blurred, edges, closed = detect_cup_candidates(gray_proc)
    #debug_img, detections, blurred,edges, closed = detect_cup_candidates_handled(gray_proc)
    if detections:
        cv2.putText(debug_img, "Cup Detected", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)

    # Choose what to display:
    # debug_img for annotated grayscale image
    # edges for edge-only display
    # closed for post-morphology view
    k = smart_imshow.set_image(debug_img, bits_per_pixel)
    # ESC to exit
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()
