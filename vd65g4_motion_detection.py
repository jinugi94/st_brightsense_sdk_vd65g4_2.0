import os
import cv2
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow
from collections import deque

#lion = cv2.imread('img/lion.png')
#lion = cv2.resize(lion, (800, 700), interpolation=cv2.INTER_LINEAR)
bits_per_pixel = BITS_8
# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()
# Set the sensor configuration (VD65G4 specific)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 800)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 700)
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
# Start the stream
sensor_dll.start_stream()
# Init window for stream
smart_imshow = SmartImshow(os.path.basename(__file__))

# Loop on frames
blk_size = 9
C = 1
alpha = 0.5
mask = np.zeros
frames = deque(maxlen=3)
while 1:
    metadata, image = sensor_dll.get_image()
    gray = cv2.cvtColor(image, cv2.COLOR_BAYER_GB2GRAY)
    frames.append(gray)

    if len(frames) == 3:
        a, b, c = frames

        # 3-frame difference
        diff1 = cv2.absdiff(a, b)
        diff2 = cv2.absdiff(b, c)
        motion = cv2.bitwise_and(diff1, diff2)

        # Threshold to suppress small noise
        #_, motion_mask = cv2.threshold(motion, 25, 255, cv2.THRESH_BINARY)
        _, motion_mask = cv2.threshold(motion, 25, 255, cv2.THRESH_BINARY)
        # Optional cleanup
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        motion_mask = cv2.morphologyEx(motion_mask, cv2.MORPH_OPEN, kernel)
        motion_mask = cv2.morphologyEx(motion_mask, cv2.MORPH_DILATE, kernel)

        display = motion_mask

        # Detect if motion exists
        motion_pixels = cv2.countNonZero(motion_mask)
        if motion_pixels > 100:
            nzero = np.nonzero(display)
            cv2.rectangle(gray, (min(nzero[1]), min(nzero[0])),
                         (max(nzero[1]), max(nzero[0])), (255,0,0),2)
            cv2.putText(gray, "Motion Detected", (10,50),
                        cv2.FONT_HERSHEY_DUPLEX,2,(255,255,255))
            print("Motion detected")


    k = smart_imshow.set_image(gray, bits_per_pixel)
    # Press ESC to Exit
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()
