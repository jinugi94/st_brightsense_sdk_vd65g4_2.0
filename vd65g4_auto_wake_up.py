from time import sleep

import os
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow

# Initialize the sensor board using the adequate library name
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

bits_per_pixel = BITS_10

# Constants for AWU (Auto Wake-Up) configuration
AWU_ZONE = 2  # Number of zones to trigger the AWU detection
CTX_SIZE = 0x50  # Context size
AWU_CTX = 3 * CTX_SIZE  # Context offset for AWU

# Static configuration settings for the sensor
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 1344)  # Extend line length for the subtraction (9.96 us/line)
sensor_dll.Write16(VD65G4_REG_STATICS_EXPOSURE_USER_MAX_COARSE_INTEGRATION_LINES, 401)  # Limit exposure to 4ms (401 lines @ 9.96 us/line)
sensor_dll.Write16(VD65G4_REG_STATICS_AWU_DETECTION_THRESHOLD, 6 << 8)  # Increase the threshold to avoid wrong detection (To be tuned)
sensor_dll.Write16(VD65G4_REG_STATICS_AWU_CTRL, 0x142 + (AWU_ZONE << 11))  # Default values + number of zones needed to detect something
sensor_dll.Write16(VD65G4_REG_STATICS_AWU_FRAME_LENGTH_FOR_CONVERGENCE, 1673)  # Set frame length for 60 fps
sensor_dll.Write16(VD65G4_REG_STATICS_CONTEXT_NEXT_CONTEXT, 0xffff)  # Stop after AWU detection
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, 10)  # Set format control
sensor_dll.Write16(VD65G4_REG_DYNAMICS_EXPOSURE_TARGET_PERCENTAGE_A, 27)  # Set exposure target percentage

# Context 3/AWU configuration, stop after detection running at low frame rate
sensor_dll.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH + AWU_CTX, 22160)  # Set frame length for 6 FPS
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START + AWU_CTX, 2)  # Set X start position
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START + AWU_CTX, 2)  # Set Y start position
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH + AWU_CTX, 800)  # Set width of the context
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT + AWU_CTX, 700)  # Set height of the context
sensor_dll.Write8(VD65G4_REG_CONTEXTS_MASK_FRAME_CTRL + AWU_CTX, False)  # Disable mask frame control

sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_1_CTRL + AWU_CTX, VD65G4_REG_LUT_FSYNC_OUT); # (val=2) / UI.STREAM_CTX3.GPIO_0_CTRL.Mode, 0x2: STROBE
sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_0_CTRL+ AWU_CTX, 0xD); # (val=13) / UI.STREAM_CTX3.GPIO_1_CTRL.Mode, 0xD: AWU_DETECTION

# Start AWU (Auto Wake-Up) mode
sensor_dll.Write8(VD65G4_REG_CMD_STBY, VD65G4_REG_LUT_CMD_START_AWU)


# Initialize window for streaming using the script's filename
smart_imshow = SmartImshow(os.path.basename(__file__))

# Loop on frames
while 1:
    # Check AWU status
    awu_status = sensor_dll.Read32(VD65G4_REG_STATUS_AWU_STATUS)
    if awu_status & 0x10000:
        print("Motion detected, waiting 5 seconds before starting AWU again")
        sleep(5)
        sensor_dll.Write8(VD65G4_REG_CMD_STBY, VD65G4_REG_LUT_CMD_START_AWU)

    try:
        # Get frames
        metadata, image = sensor_dll.get_image()
        # Show frames
        k = smart_imshow.set_image(image, bits_per_pixel)
        # Press ESC to Exit
        if k == 27:
            break
    except AssertionError as e:
        # AWU should have been triggered
        pass

sensor_dll.stop_stream()
sensor_dll.deinit_board()