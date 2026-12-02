import os
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *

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

# Bypass digital
sensor_dll.Write16(VD65G4_REG_STATICS_DARKCAL_CTRL, 0x42)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_DARKCAL_PEDESTAL, 0x0000)
sensor_dll.Write16(VD65G4_REG_STATICS_DUSTER_CTRL, 0x0000)

# Start the stream
sensor_dll.start_stream()

raw_images = []

# Grab N first frames
for i in range(10):
    raw_images.append(sensor_dll.get_raw_image())

# Split images
for frame in raw_images:
    x_size = np.uint16(frame[VD65G4_REG_STATUS_X_SIZE]) + 256*np.uint16(frame[VD65G4_REG_STATUS_X_SIZE+1])
    y_size = np.uint16(frame[VD65G4_REG_STATUS_Y_SIZE]) + 256*np.uint16(frame[VD65G4_REG_STATUS_Y_SIZE+1])
    x_size_in_bytes = int(5*x_size/4)
    frame_counter = np.uint16(frame[VD65G4_REG_STATUS_FRAME_COUNTER]) + 256*np.uint16(frame[VD65G4_REG_STATUS_FRAME_COUNTER+1])
    exposure = np.uint16(frame[VD65G4_REG_STATUS_VT_COARSE_EXP_LINES_A]) + 256*np.uint16(frame[VD65G4_REG_STATUS_VT_COARSE_EXP_LINES_A+1])
    raw10_data = frame[x_size_in_bytes:].reshape((y_size, -1))
    decoded_image = sensor_dll.decode_raw_10(raw10_data)

    print(frame_counter, exposure, np.average(decoded_image))

sensor_dll.stop_stream()
sensor_dll.deinit_board()
