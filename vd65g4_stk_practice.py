from pickletools import uint8

import cv2
import os
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow

bits_per_pixel = BITS_8

# Calculate Invert Gamma Table
inv_gamma_table = np.array([(i / 255.0) ** (1 / 2.2) * 255 for i in range(256)]).astype("uint8")
#inv_gamma_table = np.array([(i / 255.0) ** (1 / 3.0) * 255 for i in range(256)]).astype("uint8")
green_gain = 2
red_gain = 2
blue_gain = 2

analog_gain = 4
line_time_us = 8.96

exposure_lines_a = 4000 # 1000*8.9usec 8.9msec
#exposure_lines_a = 500 # 500*8.9usec 4.45msec
temperature = 0
mipi_data_rate = 0
ext_clock = 0


fps = 10
EXPOSURE_MODE = VD65G4_REG_LUT_MANUAL_MODE
#/EXPOSURE_MODE = VD65G4_REG_LUT_AUTOMATIC_MODE
max_exposure_time = 0
#orientation = VD65G4_REG_LUT_NO_FLIP
orientation = VD65G4_REG_LUT_Y_FLIP
# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

is_cut_3 = sensor_dll.Read16(VD65G4_REG_STATUS_DEVICE_REVISION) == 0x3030
assert is_cut_3 == True, "This script only works with cut 3 sensors"

fw_patch_rev = sensor_dll.Read16(VD65G4_REG_STATUS_FWPATCH_REVISION)
print("fw patch revision:",fw_patch_rev)

mipi_data_rate = sensor_dll.Read32(VD65G4_REG_SENSOR_SETTINGS_MIPI_DATA_RATE)  # Extend line length for the subtraction (8.96 us/line)
ext_clock = sensor_dll.Read32(VD65G4_REG_SENSOR_SETTINGS_EXT_CLOCK)  # Extend line length for the subtraction (8.96 us/line)

print(mipi_data_rate) #1200000000 ->1.2G
print(ext_clock) #12000000 ->12M
# pixel clock = 150Mhz

sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 1344)  # Extend line length for the subtraction (8.96 us/line)

# power consumption
sensor_dll._sensor_dll.get_total_power_consumption_mw.restype = ctypes.c_float

#sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 65535)  # Extend line length for the subtraction (8.96 us/line)
#sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 60000)  # Extend line length for the subtraction (8.96 us/line)
# line time 65535/150Mhz  => 436.9usec : Max
# line time 1344/150Mhz => 8.96usec  : Substraction
# line time 1128/150Mhz => 7.52usec   : Normal
frame_length = int(1e6 / (fps * line_time_us))
print(frame_length)

max_exposure_time = int(frame_length - (64))
sensor_dll.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH, frame_length)  # Extend line length for the subtraction (8.96 us/line)

# Set the sensor configuration (VD65G4 specific)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 800)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 700)
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 768)
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 664)
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 200)
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 175)
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 400)
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 350)



#sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 32)
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 32)

sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, orientation)
# Paterrn generator by JUSHIN
#sensor_dll.Write16(VD65G4_REG_STATICS_PATGEN_CTRL, ((0x22)<<4|0x01)) # digonal greyscale
#sensor_dll.Write16(VD65G4_REG_STATICS_PATGEN_CTRL, ((0x28)<<4|0x01)) # Pseudo random
sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_NORMAL_STREAMING)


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

#Duster ctrl -> Noise corretion, Ring_enable, Gaussian_mono5x5
#sensor_dll.Write16(VD65G4_REG_STATICS_DUSTER_CTRL,((0x1)<<5|(0x1)<<4|(0x1)<<3|(0x1)<<1|0x01))

#Pdestral
#sensor_dll.Write8(VD65G4_REG_STATICS_DARKCAL_CTRL, 0x01)
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_DARKCAL_PEDESTAL, 5)


sensor_dll.Write8(VD65G4_REG_STATICS_EXPOSURE_USE_CASES, 0x0)  # Single exposure

#if(max_exposure_time < exposure_lines_a):
#    exposure_lines_a = max_exposure_time -1
print("max exposure:",max_exposure_time)
print("exposure:",exposure_lines_a)

sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_A, exposure_lines_a)

manual_analog_gain = int(32 * (1 - 1 / analog_gain))

sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_ANALOG_GAIN, manual_analog_gain)

#sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0, int(1 * 256))
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 2, int(1 * 256))
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 4, int(1 * 256))
#sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 6, int(1 * 256))

#Exposure mode

sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE, EXPOSURE_MODE)

# Auto exposer configuration
if (EXPOSURE_MODE == VD65G4_REG_LUT_AUTOMATIC_MODE):
    #EXPOSURE_LEAK_PROPORTION_A -> smooth small exposure changes
    #EXPOSURE_STEP_PROPORTION_A ->
    #EXPOSURE_COMPILER_CONTROL_B
    #EXPOSURE_COMPENSATION_B
    #EXPOSURE_TARGET_PERCENTAGE_B
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_EXPOSURE_TARGET_PERCENTAGE_A, 40)
    #sensor_dll.Write8(VD65G4_REG_DYNAMICS_EXPOSURE_LEAK_PROPORTION_A, 0xFFFF)
    #sensor_dll.Write8(VD65G4_REG_DYNAMICS_EXPOSURE_STEP_PROPORTION_A, 0xFFFF)
    #sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_STATS_ACTIVE_ZONE, 0xFFFF)


def leak_prop_to_reg(leak_prop: float) -> int:
    """
    Convert leak proportion (float) to 16-bit 1.15 fixed point value.
    Uses shifts/bit ops.
    """
    if leak_prop < 0:
        leak_prop = 0.0
    if leak_prop > 1.999969482421875:  # just below 2 for 1.15 format
        leak_prop = 1.999969482421875

    # scale to fixed point
    raw = int(round(leak_prop * (1 << 15)))  # 1 << 15 == 2^15

    # keep only 16 bits
    reg_value = raw & 0xFFFF
    return reg_value

#leak_prop = leak_prop_to_reg(0.1)
#print(leak_prop)

#sensor_dll.Write16(VD65G4_REG_DYNAMICS_EXPOSURE_LEAK_PROPORTION_A, leak_prop)

def step_prop_to_reg(step_prop: float) -> int:
    """
    Convert exposure step proportion (float) to 16‑bit 8.8 fixed‑point value.
    Uses bit shifts / masks.
    """
    # 8.8 can represent 0 .. 255.996
    if step_prop < 0:
        step_prop = 0.0
    if step_prop > 255.996:  # just under 256
        step_prop = 255.996

    # scale to 8.8 fixed point: value * 2^8
    raw = int(round(step_prop * (1 << 8)))   # 1 << 8 == 256

    # keep only 16 bits
    reg_value = raw & 0xFFFF
    return reg_value

step_prop = step_prop_to_reg(1.0)
leak_prop = leak_prop_to_reg(0.0)
print("A leak_prop",leak_prop)
#sensor_dll.Write16(VD65G4_REG_DYNAMICS_EXPOSURE_LEAK_PROPORTION_A,leak_prop)
sensor_dll.Write16(VD65G4_REG_DYNAMICS_EXPOSURE_STEP_PROPORTION_A,step_prop)


sensor_dll.Write8(VD65G4_REG_CONTEXTS_MASK_FRAME_CTRL, 0)  # Mask frame, only stats are required
#sensor_dll.Write16(VD65G4_REG_STATICS_CONTEXT_NEXT_CONTEXT, 0xffff)  # Stop after a single frame
#sensor_dll.Write16(VD65G4_REG_STATICS_CONTEXT_REPEAT_COUNT_CTX0, 100)
# Start the stream

sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_0_CTRL, VD65G4_REG_LUT_PWM_STROBE)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_1_CTRL, VD65G4_REG_LUT_STROBE_MODE)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_2_CTRL, VD65G4_REG_LUT_VSYNC_OUT_MODE0)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_3_CTRL, 0x00)

# low power mode ??
#sensor_dll.Write8(VD65G4_REG_STATICS_OIF_ULPM, 0x01)
#sensor_dll.Write8(VD65G4_REG_ENABLE_LOW_POWER_MODE, 0x01)

def apply_gains(blue_gain_float, red_gain_float, green_gain_float):
    # Group hold to apply all gains at the same time (useless if the sensor is stopped)
    # Gains are not dependent on the orientation
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 1)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0, int(green_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 2, int(red_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 4, int(blue_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 6, int(green_gain_float * 256))
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 0)

# Get the stats from the sensor
def get_stats():
    accumulators = np.zeros((3, 16), np.uint16)

    ACCUMULATOR_NUMBER = 3
    GRID_SIZE = 16

    for acc_id in range(ACCUMULATOR_NUMBER):
        for i in range(GRID_SIZE):
            status_register_address = 0xa90 if is_cut_3 else 0xa2c
            accumulators[acc_id][i] = sensor_dll.Read16(status_register_address + i * 2 + acc_id * 0x20)

    return np.average(accumulators[0])/100, np.average(accumulators[1])/100, np.average(accumulators[2])/100

sensor_dll.start_stream()

# Init window for stream
smart_imshow = SmartImshow(os.path.basename(__file__))
frame_counter = 0
# Loop on frames
#for i in range(100):
while 1:

    # Get frames
    sensor_stats_green, sensor_stats_blue, sensor_stats_red = get_stats()

    # Apply gains for next iteration
    if frame_counter < 2:
        frame_counter += 1
    else:
        frame_counter = 0
        #if (EXPOSURE_MODE == VD65G4_REG_LUT_MANUAL_MODE):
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
        print("blue_boost:", blue_boost)
        print("red_boost:", red_boost)
        print("green_boost:", green_boost)
        print("blue_gain:", blue_gain)
        print("red_gain:", red_gain)
        print("green_gain:", green_gain)

    metadata, image_bayer = sensor_dll.get_image()

    analog_gain = int(32/(32-metadata['analog_gain']))
    coarse_exp_lines_a = metadata['coarse_exp_lines_a']
    temperature = metadata['temperature']
    current_context = metadata['current_context']

    if(EXPOSURE_MODE == VD65G4_REG_LUT_AUTOMATIC_MODE):
        coarse_exp_lines_a = float((coarse_exp_lines_a * line_time_us)/1000)
    else:
        coarse_exp_lines_a = float((exposure_lines_a * line_time_us)/1000)

    #print(exposure_time_ms_a)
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

    #image_to_show = demosaiced_img
    # Show captured frames
    #cv2.putText(image_to_show, f"Temperature={temperature:.2f}deg c", (20, 300),
    #            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    #data = sensor_dll._sensor_dll.get_total_power_consumption_mw()

    #cv2.putText(image_to_show, f"Exposure: {coarse_exp_lines_a:.2f} ms",(20, 300), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    #cv2.putText(image_to_show, f"context ={current_context}", (20, 300),
    #           cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    #cv2.putText(image_to_show, f"Gain: B={blue_gain:.2f} R={red_gain:.2f} G={green_gain:.2f}", (20, 400),
    #            cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    #cv2.putText(image_to_show, f"Stats: B={sensor_stats_blue:.2f} R={sensor_stats_red:.2f} G={sensor_stats_green:.2f}",
    #            (20, 500), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.putText(image_to_show, f"Analog gain={analog_gain:.2f} exposure={coarse_exp_lines_a:.2f}ms ",
                (20, 600), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)

    #cv2.putText(image_to_show, f"Power consumption : {data:.2f} mW", (20, 650), cv2.FONT_HERSHEY_SIMPLEX, 1,
    #            (255, 255, 255), 2)

    # Show frames
    k = smart_imshow.set_image(image_to_show, bits_per_pixel)

    # Press ESC to Exit
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()
