import os
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow

bits_per_pixel = BITS_10

# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)

# Set the sensor configuration (VD55G1 specific)
# (x_start-6)%2 => 6
#sensor_dll.Write16(VD55G1_REG_CONTEXTS_X_START, 6)
# (y_start-8)%2 => 8
#sensor_dll.Write16(VD55G1_REG_CONTEXTS_Y_START, 6)
#(792-x_width)%4 => 788
#sensor_dll.Write16(VD55G1_REG_CONTEXTS_X_WIDTH, 788)
#(688-y_width)%4 => 684
#sensor_dll.Write16(VD55G1_REG_CONTEXTS_Y_HEIGHT, 684)
x_start = 6
y_start = 8
x_width = 768
y_height = 664
#x_start = 6
#y_start = 8
#x_width = 788
#y_height = 684

sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, x_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, y_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, x_width)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, y_height)

#sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_NORMAL_STREAMING)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_DIGITAL_BINNING_X2)
#sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_SUB_SAMPLING_X2)

#sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, 0x03)
#sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_NORMAL_STREAMING)
# orientation
# sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, 0x0001) #X flip
# sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, 0x0002) #Y flip
# sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, 0x0003) #XY flip

# Start the stream
sensor_dll.start_stream()

# Init window for stream
smart_imshow = SmartImshow(os.path.basename(__file__))

# Loop on frames
while 1:
    # Get frames
    metadata, image = sensor_dll.get_image()

    # Show frames
    k = smart_imshow.set_image(image, bits_per_pixel)
    # Press ESC to Exit
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()
