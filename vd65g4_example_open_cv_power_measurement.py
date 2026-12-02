import ctypes
import os
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow

bits_per_pixel = BITS_10

# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

# Set the sensor configuration (VD65G4 specific)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 800)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 700)
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
sensor_dll._sensor_dll.get_total_power_consumption_mw.restype = ctypes.c_float

# Start the stream
sensor_dll.start_stream()

# Init window for stream
smart_imshow = SmartImshow(os.path.basename(__file__))
#sensor_dll._sensor_dll.configure_ina(ctypes.c_uint8(0x00),ctypes.c_uint8(0x00))
# Loop on frames
while 1:
    # Get frames
    metadata, image = sensor_dll.get_image()
    data=sensor_dll._sensor_dll.get_total_power_consumption_mw()

    print (data)
    # Show frames
    k = smart_imshow.set_image(image, bits_per_pixel)
    # Press ESC to Exit
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()
