import cv2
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
sensor_dll.Write16(VD65G4_RE7G_STATICS_ORIENTATION, VD65G4_REG_LUT_X_FLIP)

sensor_dll.Write16(VD65G4_REG_STATICS_DUSTER_CTRL, 0x33) # Add noise filtering
sensor_dll.Write8(VD65G4_REG_STATICS_EXPOSURE_USE_CASES, VD65G4_REG_LUT_TWO_EXPOSURE_HDR)
sensor_dll.Write8(VD65G4_REG_DYNAMICS_EXPOSURE_TARGET_PERCENTAGE_A, 12)  # Exposure target is done on the short with 2 exposures
long_to_medium_ratio = 8
medium_to_short_ratio = 16  # Not used in TWO_EXPOSURE_HDR
sensor_dll.Write32(VD65G4_REG_STATICS_EXPOSURE_HDR_FIX_RATIO, (long_to_medium_ratio << 16) + medium_to_short_ratio)

# Start the stream
sensor_dll.start_stream()

# Windows names
SHORT = "SHORT"
LONG = "LONG"
MERGED = "MERGED"

# Init window for stream
short_smart_imshow = SmartImshow(SHORT)
long_smart_imshow = SmartImshow(LONG)
merged_smart_imshow = SmartImshow(MERGED)

# Loop on frames
while 1:
    # Get frames
    metadata, image = sensor_dll.get_image()

    # Extract short
    short_from_input = image[0::2, 0::2]

    # Upscale short for merge
    short_up_scaled = short_from_input.repeat(2, axis=0).repeat(2, axis=1)

    # Filter the input by replacing the short with the average of the 3 long pixels
    long_from_input = np.copy(image)
    long_from_input[0::2, 0::2] = np.average([image[0::2, 1::2], image[1::2, 0::2], image[1::2, 1::2]], axis=0)

    # Exposure fusion using Mertens
    merge_mertens = cv2.createMergeMertens()
    res_mertens = merge_mertens.process([long_from_input, short_up_scaled])

    # Rescale mertens result on 10 bits
    hdr_image_arr = np.clip(res_mertens * (1<<10) / res_mertens.max(), 0, 1023).astype('uint16')

    # Show frames
    short_smart_imshow.set_image(short_from_input, bits_per_pixel)
    long_smart_imshow.set_image(long_from_input, bits_per_pixel)
    k = merged_smart_imshow.set_image(hdr_image_arr, 10)
    # Press ESC to Exit
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()
