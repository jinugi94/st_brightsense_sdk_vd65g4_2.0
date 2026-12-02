import os
import cv2

from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow

bits_per_pixel = BITS_8

# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

is_cut_3 = sensor_dll.Read16(VD65G4_REG_STATUS_DEVICE_REVISION) == 0x3030
assert is_cut_3 == True, "This script only works with cut 3 sensors"

# Configure the sensor

x_start = 82
y_start = 30
x_width = 640
y_height = 640
orientation = VD65G4_REG_LUT_NO_FLIP

green_gain = 1
red_gain = 1
blue_gain = 1

# Configure sensor in triple exposure mode for stats
max_exposure = 1000
exposure_ratio = 10
exposure_A = max_exposure // exposure_ratio // exposure_ratio
exposure_B = max_exposure // exposure_ratio
exposure_C = max_exposure

sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, orientation)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE, VD65G4_REG_LUT_MANUAL_MODE)
sensor_dll.Write8(VD65G4_REG_STATICS_EXPOSURE_USE_CASES, 0x3)  # Triple exposure
sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_A, exposure_A)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_B, exposure_B)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_C, exposure_C)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_DARKCAL_PEDESTAL, 0)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, x_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, y_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, x_width)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, y_height)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_NORMAL_STREAMING)
sensor_dll.Write8(0x976, 0)  # Disable Low power mode for stats

# Channel stat CTRL (Target is to have CH_0 -> Green A, CH_1 -> Green B, CH_2 -> Green C)
if orientation == VD65G4_REG_LUT_NO_FLIP:
    # 0x3c131602 -> Pattern QUAD, 0->6, 1->3, 2->12
    sensor_dll.Write32(0x4a4, 0x3c131602)
elif orientation == VD65G4_REG_LUT_X_FLIP:
    # 0x3f101502 -> Pattern QUAD, 0->5, 1->0, 2->15
    sensor_dll.Write32(0x4a4, 0x3f101502    )
elif orientation == VD65G4_REG_LUT_Y_FLIP:
    # 0x301f1a02 -> Pattern QUAD, 0->10, 1->15, 2->0
    sensor_dll.Write32(0x4a4, 0x301f1a02)
elif orientation == VD65G4_REG_LUT_XY_FLIP:
    # 0x33101902 -> Pattern RGB, 0->9, 1->0, 2->3
    sensor_dll.Write32(0x4a4, 0x33101902)

# Init window for stream
smart_imshow = SmartImshow(os.path.basename(__file__))


# Start the stream
sensor_dll.start_stream()

# Loop on frames
while 1:

    def get_stats():
        accumulators = np.zeros((3, 16), np.uint16)

        ACCUMULATOR_NUMBER = 3
        GRID_SIZE = 16

        for acc_id in range(ACCUMULATOR_NUMBER):
            for i in range(GRID_SIZE):
                status_register_address = 0xa90 if is_cut_3 else 0xa2c
                accumulators[acc_id][i] = sensor_dll.Read16(status_register_address + i * 2 + acc_id * 0x20)

        return np.average(accumulators[0])/100, np.average(accumulators[1])/100, np.average(accumulators[2])/100

    # Get stats for different exposures
    sensor_stats_A, sensor_stats_B, sensor_stats_C = get_stats()

    # Get frames
    metadata, image = sensor_dll.get_image()

    # Overlay stats on image
    image_to_show = np.copy(image)
    cv2.putText(image_to_show, f"Stats: A={sensor_stats_A:.2f} B={sensor_stats_B:.2f} C={sensor_stats_C:.2f}",(20, 600), cv2.FONT_HERSHEY_SIMPLEX, 1, 255, 2)

    # Show frames
    k = smart_imshow.set_image(image_to_show, bits_per_pixel)
    # Press ESC to Exit
    if k == 27:
        break


sensor_dll.stop_stream()
sensor_dll.deinit_board()
