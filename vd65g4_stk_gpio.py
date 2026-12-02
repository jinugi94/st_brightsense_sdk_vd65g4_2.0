import os
import cv2
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow

EXPOSURE_MODE = VD65G4_REG_LUT_MANUAL_MODE
#EXPOSURE_MODE = VD65G4_REG_LUT_AUTOMATIC_MODE

bits_per_pixel = BITS_8

line_time_us = 8.96
fps = 1

# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 1344)  # Extend line length for the subtraction (8.96 us/line)
# line time 65535/150Mhz  => 436.9usec : Max
# line time 1344/150Mhz => 8.96usec  : Substraction
# line time 1128/150Mhz => 7.52usec   : Normal
frame_length = int(1e6 / (fps * line_time_us))
print("frame_length:",frame_length)

max_exposure_time = int(frame_length - (64))
exposure_lines_a = 1000 # 1000*8.9usec 8.9msec
print("max exposure:",max_exposure_time)
print("exposure:",exposure_lines_a)

sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE, EXPOSURE_MODE)

sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_A, exposure_lines_a)

sensor_dll.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH, frame_length)  # Extend line length for the subtraction (8.96 us/line)

# Set the sensor configuration (VD65G4 specific)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 800)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 700)
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)

sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_0_CTRL, VD65G4_REG_LUT_VT_SLAVE_MODE)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_1_CTRL, VD65G4_REG_LUT_FSYNC_OUT)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_2_CTRL, VD65G4_REG_LUT_STROBE_MODE)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_3_CTRL, VD65G4_REG_LUT_VSYNC_OUT_MODE0)
# Start the stream
sensor_dll.start_stream()
# Init window for stream
smart_imshow = SmartImshow(os.path.basename(__file__))

# Loop on frames
blk_size = 9
C = 1
alpha = 0.5
mask = np.zeros

while 1:
    # Get frames
    metadata, image = sensor_dll.get_image()
    #print(image.shape)
    #print(image.size)
    # Show frames
    gray = cv2.cvtColor(image, cv2.COLOR_BAYER_GB2GRAY)
    color = cv2.cvtColor(image, cv2.COLOR_BAYER_RG2RGB)
    #print(image.shape)
    #print(image.size)
    # Masking
    #mask = np.zeros_like(gray)
    #cv2.circle(mask,(300,300), 100, (255,255,255),-1)
    #result = cv2.bitwise_and(gray,mask)

    # Threshold
    #result = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, blk_size, C)

    # Alpha blending
    #lion_gray = cv2.cvtColor(lion, cv2.COLOR_RGB2GRAY)
    #result = cv2.addWeighted(gray, 1 - alpha, lion_gray, alpha, 0)

    #print(_)
    # Show frames

    k = smart_imshow.set_image(gray, bits_per_pixel)
    # Press ESC to Exit
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()