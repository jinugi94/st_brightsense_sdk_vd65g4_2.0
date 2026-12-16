import os
import threading
from datetime import datetime

import cv2
import numpy as np

from image_sensor_python_sdk import *
from smart_imshow import SmartImshow
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame

bits_per_pixel = BITS_8

# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

is_cut_3 = sensor_dll.Read16(VD65G4_REG_STATUS_DEVICE_REVISION) == 0x3030
assert is_cut_3 == True, "This script only works with cut 3 sensors"

# Configure the sensor

x_start = 2
y_start = 2
x_width = 800
y_height = 700
orientation = VD65G4_REG_LUT_Y_FLIP

green_gain = 1
red_gain = 1
blue_gain = 1
count = 0
# Calculate Invert Gamma Table
#inv_gamma_table = np.array([(i / 255.0) ** (1 / 2.2) * 255 for i in range(256)]).astype("uint8")
inv_gamma_table = np.array([(i / 255.0) ** (1 / 1.2) * 255 for i in range(256)]).astype("uint8")
# Statics
sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 1344)  # Extend line length for the subtraction (8.96 us/line)
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, orientation)
sensor_dll.Write16(VD65G4_REG_STATICS_CONTEXT_NEXT_CONTEXT, 0xffff)  # Stop after a single frame
sensor_dll.Write16(VD65G4_REG_STATICS_CONTEXT_REPEAT_COUNT_CTX0, 1)

# Context 0, auto exposure A, 1 frame, full frame
sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE, VD65G4_REG_LUT_MANUAL_MODE)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_DARKCAL_PEDESTAL, 0)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, x_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, y_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, x_width)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, y_height)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_NORMAL_STREAMING)

sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_1_CTRL, VD65G4_REG_LUT_FSYNC_OUT)  # FSYNC

# power consumption
sensor_dll._sensor_dll.get_total_power_consumption_mw.restype = ctypes.c_float

# low power mode ??
sensor_dll.Write8(VD65G4_REG_STATICS_OIF_ULPM, 0x01)
sensor_dll.Write8(VD65G4_REG_ENABLE_LOW_POWER_MODE, 0x01)

# Capture thread in parallel with I2C command
def capture_thread_function(p_image):
    _metadata, _image = sensor_dll.get_image()
    p_image[0] = _image
    for i, (key, value) in enumerate(_metadata.items()):
        if (key == 'frame_counter'):
            print("frame count = ",{value})

# Get the stats from the sensor
def get_stats():

    ACCUMULATOR_NUMBER = 3
    GRID_SIZE = 16

    data = sensor_dll.read_burst(0xa90 if is_cut_3 else 0xa2c, ACCUMULATOR_NUMBER * GRID_SIZE * 2)
    accumulators = np.array(data, dtype=np.uint8).view(np.uint16).reshape(ACCUMULATOR_NUMBER, GRID_SIZE)

    return np.average(accumulators[0])/100, np.average(accumulators[1])/100, np.average(accumulators[2])/100

def apply_gains(blue_gain_float, red_gain_float, green_gain_float):
    # Group hold to apply all gains at the same time (useless if the sensor is stopped)
    # Gains are not dependent on the orientation
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 1)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0, int(green_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 2, int(red_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 4, int(blue_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 6, int(green_gain_float * 256))
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 0)

# Init window for stream
smart_imshow = SmartImshow(os.path.basename(__file__))

# Image recording configuration
recording_enabled = True
recorded_frame_count = 0
recording_directory = None

if recording_enabled:
    session_name = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    recording_directory = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "recordings",
        session_name,
    )
    os.makedirs(recording_directory, exist_ok=False)
    print(f"Recording images to: {recording_directory}")

# Loop on frames
while 1:
    #Configure sensor in triple exposure mode for stats
    if (count > 255):
       count = 0

    #if (count > 3):
    #    break

    max_exposure = 1000
    exposure_ratio = 10
    exposure_A = max_exposure//exposure_ratio//exposure_ratio
    exposure_B = max_exposure//exposure_ratio
    exposure_C = max_exposure
    sensor_dll.Write8(VD65G4_REG_STATICS_EXPOSURE_USE_CASES, 0x3)  # Triple exposure
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_A, exposure_A)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_B, exposure_B)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_C, exposure_C)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH, y_height + max_exposure + 100) # Optimized for max exposure
    sensor_dll.Write8(VD65G4_REG_CONTEXTS_MASK_FRAME_CTRL, 1) # Mask frame, only stats are required
    apply_gains(1.0,1.0,1.0)

    # Channel stat CTRL (Target is to have CH_0 -> Green A, CH_1 -> Green B, CH_2 -> Green C)
    if orientation == VD65G4_REG_LUT_NO_FLIP:
        # 0x3c131602 -> Pattern QUAD, 0->6, 1->3, 2->12
        sensor_dll.Write32(0x4a4, 0x3c131602)
    elif orientation == VD65G4_REG_LUT_X_FLIP:
        # 0x3f101502 -> Pattern QUAD, 0->5, 1->0, 2->15
        sensor_dll.Write32(0x4a4, 0x3f101502)
    elif orientation == VD65G4_REG_LUT_Y_FLIP:
        # 0x301f1a02 -> Pattern QUAD, 0->10, 1->15, 2->0
        sensor_dll.Write32(0x4a4, 0x301f1a02)
    elif orientation == VD65G4_REG_LUT_XY_FLIP:
        # 0x33101902 -> Pattern RGB, 0->9, 1->0, 2->3
        sensor_dll.Write32(0x4a4, 0x33101902)

    # Start the stream and wait for stats to be ready
    sensor_dll.start_stream()
    sensor_dll.Wait8(VD65G4_REG_STATUS_SYSTEM_FSM, VD65G4_REG_LUT_SW_STBY, 1000, 10)

    # Get multiple exposure stats and compute the required exposure
    sensor_stats_A, sensor_stats_B, sensor_stats_C = get_stats()

    exposure_target = 200
    if sensor_stats_C < 200:
        if sensor_stats_C == 0:
            sensor_stats_C = 1
        required_exposure = int(exposure_target * exposure_C // sensor_stats_C)
    elif sensor_stats_B < 200:
        if sensor_stats_B == 0:
            sensor_stats_B = 1

        required_exposure = int(exposure_target * exposure_B // sensor_stats_B)
    else:
        if sensor_stats_A == 0:
            sensor_stats_A = 1
        required_exposure = int(exposure_target * exposure_A // sensor_stats_A)

    # Configure the sensor to output the image corrected exposed
    sensor_dll.Write8(VD65G4_REG_STATICS_EXPOSURE_USE_CASES, 0x0)  # Single exposure
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_A, required_exposure)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH, y_height + required_exposure + 100) # Optimized for required exposure
    sensor_dll.Write8(VD65G4_REG_CONTEXTS_MASK_FRAME_CTRL, 0)  # Output frame
    apply_gains(blue_gain, red_gain, green_gain)

    # Channel stat CTRL (Target is to have CH_0 -> Blue, CH_1 -> Red, CH_2 -> Green)
    if orientation == VD65G4_REG_LUT_NO_FLIP:
        # 0x30131101 -> Pattern RGB, 0->1, 1->3, 2->0
        sensor_dll.Write32(0x4a4, 0x30131101)
    elif orientation == VD65G4_REG_LUT_X_FLIP:
        # 0x31121001 -> Pattern RGB, 0->0, 1->2, 2->1
        sensor_dll.Write32(0x4a4, 0x31121001)
    elif orientation == VD65G4_REG_LUT_Y_FLIP:
        # 0x32111001 -> Pattern RGB, 0->0, 1->1, 2->2
        sensor_dll.Write32(0x4a4, 0x32111001)
    elif orientation == VD65G4_REG_LUT_XY_FLIP:
        # 0x33101101 -> Pattern RGB, 0->1, 1->0, 2->3
        sensor_dll.Write32(0x4a4, 0x33101101)

    # Get frame request in a thread then run I2C command request
    image_list = [0]
    x = threading.Thread(target=capture_thread_function, args=(image_list,))
    x.start()
    sensor_dll.start_stream()
    x.join()
    image_bayer = np.copy(image_list[0])

    # Compute new gains for white balance for next frame
    sensor_stats_green, sensor_stats_blue, sensor_stats_red = get_stats()

    if sensor_stats_red > 1 and sensor_stats_green > 1 and sensor_stats_blue > 1:
        max_channel_value = max(sensor_stats_blue, sensor_stats_red, sensor_stats_green)
        blue_boost = max_channel_value / sensor_stats_blue
        red_boost = max_channel_value / sensor_stats_red
        green_boost = max_channel_value / sensor_stats_green
        blue_gain *= blue_boost
        red_gain *= red_boost
        green_gain *= green_boost
        min_gain = min(blue_gain, red_gain, green_gain)
        blue_gain /= min_gain
        red_gain /= min_gain
        green_gain /= min_gain


    # Colorize the image
    if orientation == VD65G4_REG_LUT_NO_FLIP:
        demosaiced_img = cv2.cvtColor(image_bayer, cv2.COLOR_BAYER_RG2RGB)
    elif orientation == VD65G4_REG_LUT_X_FLIP:
        demosaiced_img = cv2.cvtColor(image_bayer, cv2.COLOR_BAYER_GR2RGB)
    elif orientation == VD65G4_REG_LUT_Y_FLIP:
        demosaiced_img = cv2.cvtColor(image_bayer, cv2.COLOR_BAYER_GB2RGB)
    elif orientation == VD65G4_REG_LUT_XY_FLIP:
        demosaiced_img = cv2.cvtColor(image_bayer, cv2.COLOR_BAYER_BG2RGB)
    else:
        raise ValueError(f"Unsupported orientation: {orientation}")

    # Color matrix
    saturation = 0.15
    color_matrix = np.array([
        [1.+ 2* saturation, -saturation, -saturation],
        [-saturation, 1.+ 2* saturation, -saturation],
        [-saturation, -saturation, 1.+ 2* saturation],
    ])

    # Reshape image to (H*W, 3) for matrix multiplication
    h, w, c = demosaiced_img.shape
    img_reshaped = demosaiced_img.reshape(-1, 3)

    # Apply color matrix (transpose if needed for BGR)
    img_transformed = np.dot(demosaiced_img, color_matrix.T)

    # Clip values to [0, 255] and reshape back
    img_transformed = np.clip(img_transformed, 0, 255).astype(np.uint8)
    img_transformed = img_transformed.reshape(h, w, 3)

    # image_to_show = img_transformed
    image_to_show = cv2.LUT(img_transformed, inv_gamma_table)

    # Record the processed image before adding diagnostic overlays.
    if recording_enabled:
        frame_number = recorded_frame_count + 1
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        image_filename = os.path.join(
            recording_directory,
            f"frame_{frame_number:06d}_{timestamp}.png",
        )

        try:
            # The demosaicing pipeline produces RGB; imwrite expects BGR.
            image_to_save = cv2.cvtColor(image_to_show, cv2.COLOR_RGB2BGR)
            saved = cv2.imwrite(
                image_filename,
                image_to_save,
                [cv2.IMWRITE_PNG_COMPRESSION, 3],
            )
            if not saved:
                raise OSError(f"Could not write image: {image_filename}")
        except (cv2.error, OSError) as error:
            # Keep live acquisition running if recording fails.
            recording_enabled = False
            print(f"Image recording disabled: {error}")
        else:
            recorded_frame_count = frame_number

    # Show captured frames
    cv2.putText(image_to_show, f"AE Stats: A={sensor_stats_A:.2f} B={sensor_stats_B:.2f} C={sensor_stats_C:.2f}",(20, 450), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.putText(image_to_show, f"Exposure: {required_exposure*8.96e-3:.2f} ms",(20, 500), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    #cv2.putText(image_to_show, f"Exposure: {required_exposure:.2f} ms",(20, 500), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    #cv2.putText(image_to_show, f"Exposure: {exp_ms:.2f} ms",(20, 500), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.putText(image_to_show, f"WB Stats: B={sensor_stats_blue:.2f} R={sensor_stats_red:.2f} G={sensor_stats_green:.2f}", (20, 550), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.putText(image_to_show, f"Gain: B={blue_gain:.2f} R={red_gain:.2f} G={green_gain:.2f}", (20, 600), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.putText(image_to_show, f"Power consumption : {data:.2f} mW", (20, 660), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)


    smart_imshow.set_image(image_to_show, bits_per_pixel)

    if recording_enabled:
        # Save the recorded frame
        frame_filename = os.path.join(recording_directory, f"frame_{recorded_frame_count:04d}.png")
        cv2.imwrite(frame_filename, image_to_show)
        recorded_frame_count += 1

    # Press ESC to Exit
    k = cv2.waitKeyEx(1000)
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()
