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

x_start = 2
y_start = 2
x_width = 800
y_height = 700
orientation = VD65G4_REG_LUT_Y_FLIP

green_gain = 1
red_gain = 1
blue_gain = 1

# Calculate Invert Gamma Table
inv_gamma_table = np.array([(i / 255.0) ** (1 / 2.2) * 255 for i in range(256)]).astype("uint8")

# Context 0, auto exposure A, 1 frame, full frame
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, orientation)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE, VD65G4_REG_LUT_AUTOMATIC_MODE)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_DARKCAL_PEDESTAL, 0)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, x_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, y_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, x_width)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, y_height)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_NORMAL_STREAMING)
sensor_dll.Write8(0x976, 0)  # Disable Low power mode for stats
sensor_dll.Write8(VD65G4_REG_DYNAMICS_EXPOSURE_TARGET_PERCENTAGE_A, 30)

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


# Get the stats from the sensor
def get_stats():
    accumulators = np.zeros((3, 16), np.uint16)

    ACCUMULATOR_NUMBER = 3
    GRID_SIZE = 16

    for acc_id in range(ACCUMULATOR_NUMBER):
        for i in range(GRID_SIZE):
            status_register_address = 0xa90 if is_cut_3 else 0xa2c
            accumulators[acc_id][i] = sensor_dll.Read16(status_register_address + i * 2 + acc_id * 0x20)

    return np.average(accumulators[0]) / 100, np.average(accumulators[1]) / 100, np.average(accumulators[2]) / 100


def apply_gains(blue_gain_float, red_gain_float, green_gain_float):
    # Group hold to apply all gains at the same time (useless if the sensor is stopped)
    # Gains are not dependent on the orientation
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 1)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0, int(green_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 2, int(red_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 4, int(blue_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 6, int(green_gain_float * 256))
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 0)


def set_manual_exposure(exposure_time_ms, analog_gain):
    # Group hold to apply all gains at the same time (useless if the sensor is stopped)
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 1)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_EXPOSURE_TIME, int(exposure_time_ms * 150000 / 1344))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_ANALOG_GAIN, int(analog_gain * 32 / (32 - 1)))
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 0)


# Start the stream
sensor_dll.start_stream()

# Init window for stream
smart_imshow = SmartImshow(os.path.basename(__file__))
frame_counter = 0

# Loop on frames
while 1:

    # Compute new gains for white balance
    sensor_stats_green, sensor_stats_blue, sensor_stats_red = get_stats()

    # Apply gains for next iteration
    if frame_counter < 2:
        frame_counter += 1
    else:
        frame_counter = 0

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

        apply_gains(blue_gain, red_gain, green_gain)

    # Colorize the image
    metadata, image_bayer = sensor_dll.get_image()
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

    
    #image_yuv420 = cv2.cvtColor(demosaiced_img, cv2.COLOR_RGB2YUV_I420)
    #demosaiced_img = cv2.cvtColor(image_yuv420, cv2.COLOR_YUV2RGB_I420)
    # Color matrix
    saturation = 0.15
    color_matrix = np.array([
        [1. + 2 * saturation, -saturation, -saturation],
        [-saturation, 1. + 2 * saturation, -saturation],
        [-saturation, -saturation, 1. + 2 * saturation],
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

    

    # Convert RGB to planar YUV 4:2:0: Y plane, then U, then V.
    # Both image dimensions must be even.
    #image_yuv420 = cv2.cvtColor(image_to_show, cv2.COLOR_BGR2YUV_I420)

    # pixel_clcok=150MH, Line_Length=1344
    exp_ms = 1344 / 150000 * sensor_dll.Read16(0x0000 + 0x0054)
    a_gain = 32 / (32 - sensor_dll.Read16(0x0000 + 0x0056))

    # Show captured frames
    cv2.putText(image_to_show, f"DGain: B={blue_gain:.2f} R={red_gain:.2f} G={green_gain:.2f}", (20, 500),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.putText(image_to_show, f"AE: Exp_ms={exp_ms:.2f}, AGain={a_gain:.2f}", (20, 550), cv2.FONT_HERSHEY_SIMPLEX, 1,
                (255, 255, 255), 2)
    cv2.putText(image_to_show, f"Stats: B={sensor_stats_blue:.2f} R={sensor_stats_red:.2f} G={sensor_stats_green:.2f}",
                (20, 600), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    smart_imshow.set_image(image_to_show, bits_per_pixel)
    #smart_imshow.set_image(image_yuv420, bits_per_pixel)

    # Press ESC to Exit
    k = cv2.waitKeyEx(1)
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()
