import os
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow

bits_per_pixel = BITS_8


# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()


mipi_data_rate = sensor_dll.Read32(VD65G4_REG_SENSOR_SETTINGS_MIPI_DATA_RATE)  # Extend line length for the subtraction (8.96 us/line)
ext_clock = sensor_dll.Read32(VD65G4_REG_SENSOR_SETTINGS_EXT_CLOCK)  # Extend line length for the subtraction (8.96 us/line)

print(mipi_data_rate) #1200000000 ->1.2G
print(ext_clock) #12000000 ->12M
# pixel clock = 150Mhz

sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 1344)  # Extend line length for the subtraction (8.96 us/line)

# line time 1344/150Mhz => 8.96usec
frame_length = float(1 / (fps * line_time_us))
frame_length = int(frame_length * 10**6)
print(frame_length)

max_exposure_time = int(frame_length - (64))
sensor_dll.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH, frame_length)  # Extend line length for the subtraction (8.96 us/line)


# Set the sensor configuration (VD65G4 specific)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 800)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 700)
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)

# Subtraction
#sensor_dll.Write16(VD65G4_REG_STATICS_VT_SUB_WAIT, 512)
sensor_dll.Write16(VD65G4_REG_STATICS_VT_SUB_WAIT, 512)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE, VD65G4_REG_LUT_MANUAL_MODE)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_A, 512)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_VT_MODE, VD65G4_REG_LUT_SUBTRACTION)
#sensor_dll.Write8(VD65G4_REG_CONTEXTS_VT_MODE, VD65G4_REG_LUT_MULTI_EXPO)

#sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_0_CTRL, VD65G4_REG_LUT_PWM_STROBE)
#sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_1_CTRL, VD65G4_REG_LUT_PWM_STROBE)
#sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_2_CTRL, VD65G4_REG_LUT_PWM_STROBE)
#sensor_dll.Write8(VD65G4_REG_CONTEXTS_GPIO_3_CTRL, VD65G4_REG_LUT_PWM_STROBE)

sensor_dll.Write16(VD65G4_REG_CONTEXTS_DARKCAL_PEDESTAL, 300)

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
