import os

from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow
import cv2
import threading

bits_per_pixel = BITS_10

# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

# Slave mode
slave_mode = 2

# Set the sensor configuration (VD65G4 specific)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 800)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 700)
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
sensor_dll.Write8(VD65G4_REG_STATICS_VT_CTRL, slave_mode)

# Start the stream
sensor_dll.start_stream()

# Init window for stream with a blank image
smart_imshow = SmartImshow(os.path.basename(__file__))
metadata = None
image = np.zeros((700, 800), np.uint8)
smart_imshow.set_image(image)


# Capture thread in parallel with I2C command
def capture_thread_function(p_image):
    _metadata, _image = sensor_dll.get_image()
    p_image[0] = _image


# Loop on frames
while 1:
    k = cv2.waitKeyEx(1)
    # Press ENTER to have a new frame
    if k == 13:
        # Get frame request in a thread then run I2C command request
        image_list = [0]
        x = threading.Thread(target=capture_thread_function, args=(image_list, ))
        x.start()
        sensor_dll.Write8(VD65G4_REG_CMD_STREAMING, 2)
        x.join()
        image = image_list[0]

        # Show captured frames
        smart_imshow.set_image(image, bits_per_pixel)
    # Press ESC to Exit
    if k == 27:
        break


sensor_dll.stop_stream()
sensor_dll.deinit_board()
