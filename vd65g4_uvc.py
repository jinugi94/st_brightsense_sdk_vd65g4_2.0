# https://github.com/letmaik/pyvirtualcam
# Dependency : Need to install OBS, https://obsproject.com/
import pyvirtualcam

from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
import cv2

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

with pyvirtualcam.Camera(width=800, height=700, fps=20) as cam:
    print(f'Using virtual camera: {cam.device}')
    while True:
        metadata, image = sensor_dll.get_image()
        frame = cv2.cvtColor(image,cv2.COLOR_GRAY2RGB)
        cam.send(frame)
        cam.sleep_until_next_frame()