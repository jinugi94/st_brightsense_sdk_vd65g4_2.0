from time import sleep, time
import os
import numpy as np
import cv2
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow


# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------
BITS_PER_PIXEL = BITS_10

AWU_ZONE = 2 # AWU detection zones count
AWU_THRESHOLD = 3 # AWU threshold
CTX_SIZE = 0x50
AWU_CTX = 3 * CTX_SIZE

AWU_DETECTED_BIT = 0x10000
ZONE_DETECTION = 0xFFFF
STREAM_DURATION_S = 10 # 10 sec

STATE_AWU_WAIT = "AWU_WAIT"
STATE_STREAMING = "STREAMING"

fps_convergence = 90 # 90hz
fps_detection = 1 # 3hz
fps_stream = 60 #60hz
line_time_us = 8.96 #8.96usec

orientation = VD65G4_REG_LUT_Y_FLIP
# -----------------------------------------------------------------------------
# Sensor configuration helpers
# -----------------------------------------------------------------------------

def configure_static_registers(sensor_dll):
    sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, BITS_PER_PIXEL)
    sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 1344)  # Extend line length for the subtraction (8.96 us/line)
    sensor_dll.Write16(VD65G4_REG_STATICS_EXPOSURE_USER_MAX_COARSE_INTEGRATION_LINES, 401)
    sensor_dll.Write16(VD65G4_REG_STATICS_AWU_DETECTION_THRESHOLD, AWU_THRESHOLD << 8) # 3.0
    sensor_dll.Write16(VD65G4_REG_STATICS_AWU_CTRL, 0x142 + (AWU_ZONE << 11))
    frame_length = int(1e6 / (fps_convergence * line_time_us))
    print(frame_length)
    sensor_dll.Write16(VD65G4_REG_STATICS_AWU_FRAME_LENGTH_FOR_CONVERGENCE, frame_length)
    sensor_dll.Write16(VD65G4_REG_STATICS_CONTEXT_REPEAT_COUNT_CTX3, 0x0000)
    sensor_dll.Write16(VD65G4_REG_STATICS_CONTEXT_REPEAT_COUNT_CTX0, 0x0000)
    sensor_dll.Write16(VD65G4_REG_STATICS_CONTEXT_NEXT_CONTEXT, 0xF110)
    sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, orientation)
    #sensor_dll.Write16(VD65G4_REG_DYNAMICS_EXPOSURE_TARGET_PERCENTAGE_A, 27)


def configure_awu_context(sensor_dll):

    frame_length = int(1e6 / (fps_detection * line_time_us))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH + AWU_CTX, frame_length)  # FPS
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START + AWU_CTX, 2)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START + AWU_CTX, 2)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH + AWU_CTX, 800)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT + AWU_CTX, 700)
    sensor_dll.Write8(VD65G4_REG_CONTEXTS_MASK_FRAME_CTRL + AWU_CTX, 1) # disable frame out during detection
    sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE + AWU_CTX, VD65G4_REG_LUT_AUTOMATIC_MODE)

    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_STATS_ACTIVE_ZONE  + AWU_CTX, 0xFFFF)
    sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_0_CTRL + AWU_CTX, 0xD)  # AWU_DETECTION
    sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_1_CTRL, 0x01)  # input

def configure_streaming_context(sensor_dll):
    """
    Replace/add the correct streaming context configuration here.
    This depends on which context you want to use for normal image streaming.
    """
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 800)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 700)
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_EXPOSURE_TARGET_PERCENTAGE_A, 60)
    sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE, VD65G4_REG_LUT_AUTOMATIC_MODE)

    frame_length = int(1e6 / (fps_stream * line_time_us))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH, frame_length)  # 6 FPS

    sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_0_CTRL, 0x1)  # input
    sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_1_CTRL, VD65G4_REG_LUT_FSYNC_OUT)  # FSYNC
    sensor_dll.Write8(VD65G4_REG_CMD_STBY, VD65G4_REG_LUT_CMD_START_STREAM)


def start_awu(sensor_dll):
    """
    Start AWU mode.
    """
    configure_awu_context(sensor_dll)
    sensor_dll.Write8(VD65G4_REG_CMD_STBY, VD65G4_REG_LUT_CMD_START_AWU)


def start_streaming(sensor_dll):
    """
    Start normal streaming mode.
    """
    configure_streaming_context(sensor_dll)
    sensor_dll.start_stream()


def stop_streaming(sensor_dll):
    """
    Stop streaming if your SDK/sensor requires it before returning to AWU.
    Replace with the proper command if needed.
    """
    try:
        sensor_dll.Write8(VD65G4_REG_CMD_STREAMING, VD65G4_REG_LUT_CMD_STOP_STREAM)
        sensor_dll.stop_stream()
    except Exception:
        pass

def create_awu_screen(width=800, height=700):
    img = np.zeros((height, width), dtype=np.uint8)

    cv2.putText(img, "AWU MODE", (180, 260),
                cv2.FONT_HERSHEY_SIMPLEX, 2.0, 255, 3, cv2.LINE_AA)

    cv2.putText(img, "Waiting for motion...", (150, 340),
                cv2.FONT_HERSHEY_SIMPLEX, 1.1, 220, 2, cv2.LINE_AA)

    cv2.putText(img, "Low power monitoring", (190, 400),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, 180, 2, cv2.LINE_AA)

    return img

# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------

sensor_dll = SensorDll(LIB_NAME, decode_frame)
smart_imshow = None

state = STATE_AWU_WAIT
#state = STATE_STREAMING
stream_start_time = None

awu_screen = create_awu_screen(800, 700)
sensor_dll.init_board()
is_cut_3 = sensor_dll.Read16(VD65G4_REG_STATUS_DEVICE_REVISION) == 0x3030
assert is_cut_3 == True, "This script only works with cut 3 sensors"


# power consumption
sensor_dll._sensor_dll.get_total_power_consumption_mw.restype = ctypes.c_float

configure_static_registers(sensor_dll)
#configure_awu_context(sensor_dll)

smart_imshow = SmartImshow(os.path.basename(__file__))

print("Starting in AWU mode...")
start_awu(sensor_dll)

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
def apply_gains(blue_gain_float, red_gain_float, green_gain_float):
    # Group hold to apply all gains at the same time (useless if the sensor is stopped)
    # Gains are not dependent on the orientation
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 1)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0, int(green_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 2, int(red_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 4, int(blue_gain_float * 256))
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 6, int(green_gain_float * 256))
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 0)

frame_counter = 0
while True:
    data = sensor_dll._sensor_dll.get_total_power_consumption_mw()
    print("Power consumption : %f" % data)
    if state == STATE_AWU_WAIT:
        key = smart_imshow.set_image(awu_screen, 8)
        awu_status = sensor_dll.Read32(VD65G4_REG_STATUS_AWU_STATUS)
        zone_detection = awu_status & ZONE_DETECTION

        if awu_status & AWU_DETECTED_BIT:
            print("AWU interrupt detected -> switching to streaming mode")
            print('Number of zones : %d' % bin(zone_detection).count('1'))
            # Optional: wait a short time for stabilization
            sleep(0.1)

            start_streaming(sensor_dll)

            state = STATE_STREAMING
            stream_start_time = time()

        else:
            sleep(0.01)

    elif state == STATE_STREAMING:

        elapsed = time() - stream_start_time

        if elapsed >= STREAM_DURATION_S:
            print("30 seconds elapsed -> returning to AWU mode")
            stop_streaming(sensor_dll)
            start_awu(sensor_dll)
            state = STATE_AWU_WAIT
            stream_start_time = None
            continue

        try:
            metadata, image = sensor_dll.get_image()
            key = smart_imshow.set_image(image, BITS_PER_PIXEL)

            if key == 27:
                print("ESC pressed, exiting.")
                break

        except AssertionError as e:
            print(f"Frame acquisition error during streaming: {e}")
            sleep(0.01)
            pass

sensor_dll.stop_stream()
sensor_dll.deinit_board()