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
    cv2.drawContours(display_debug, contours, -1, (0,0,255), 4)
    return closed, edges, display_debug

while True:
    metadata, image = sensor_dll.get_image()

    # Convert Bayer to grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_BAYER_GB2GRAY)

    # Optional temporal smoothing

    closed, edges, display_debug = draw_contoures(gray)

    # Choose what to display:
    # debug_img for annotated grayscale image
    # edges for edge-only display
    # closed for post-morphology view
    k = smart_imshow.set_image(display_debug, bits_per_pixel)
    # ESC to exit
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()