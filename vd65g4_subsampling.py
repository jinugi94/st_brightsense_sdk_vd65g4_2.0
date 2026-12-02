import cv2
import os
from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow

bits_per_pixel = BITS_10


exposure_lines_a = 1000 # 1000*8.9usec 8.9msec
#exposure_lines_a = 500 # 500*8.9usec 4.45msec
temperature = 0
mipi_data_rate = 0
ext_clock = 0
fps = 1
green_gain = 2
red_gain = 2
blue_gain = 2

analog_gain = 2
line_time_us = 8.96

EXPOSURE_MODE = VD65G4_REG_LUT_MANUAL_MODE
#EXPOSURE_MODE = VD65G4_REG_LUT_AUTOMATIC_MODE
max_exposure_time = 0
orientation = VD65G4_REG_LUT_NO_FLIP

# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

# power consumption
sensor_dll._sensor_dll.get_total_power_consumption_mw.restype = ctypes.c_float

sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)

# Set the sensor configuration (VD55G1 specific)
# (x_start-6)%4 => 6
# (y_start-8)%4 => 8
#(792-x_width)%8 => 768
#(688-y_width)%8 => 664

x_start = 6
y_start = 8
x_width = 768
y_height = 664

sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, x_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, y_start)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, x_width)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, y_height)

#sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_SUB_SAMPLING_X2)
#sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_SUB_SAMPLING_X4)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_SUB_SAMPLING_X8)

mipi_data_rate = sensor_dll.Read32(VD65G4_REG_SENSOR_SETTINGS_MIPI_DATA_RATE)  # Extend line length for the subtraction (8.96 us/line)
ext_clock = sensor_dll.Read32(VD65G4_REG_SENSOR_SETTINGS_EXT_CLOCK)  # Extend line length for the subtraction (8.96 us/line)

print(mipi_data_rate) #1200000000 ->1.2G
print(ext_clock) #12000000 ->12M
# pixel clock = 150Mhz

sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 1344)  # Extend line length for the subtraction (8.96 us/line)

#sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 65535)  # Extend line length for the subtraction (8.96 us/line)
#sensor_dll.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 60000)  # Extend line length for the subtraction (8.96 us/line)
# line time 65535/150Mhz  => 436.9usec : Max
# line time 1344/150Mhz => 8.96usec  : Substraction
# line time 1128/150Mhz => 7.52usec   : Normal
frame_length = int(1e6 / (fps * line_time_us))
print(frame_length)

max_exposure_time = int(frame_length - (64))
sensor_dll.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH, frame_length)  # Extend line length for the subtraction (8.96 us/line)
sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE, EXPOSURE_MODE)
#sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, 0x03)
#sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_NORMAL_STREAMING)
# orientation
# sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, 0x0001) #X flip
# sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, 0x0002) #Y flip
# sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, 0x0003) #XY flip


sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_A, exposure_lines_a)

# Start the stream
sensor_dll.start_stream()

# Init window for stream
smart_imshow = SmartImshow(os.path.basename(__file__))


# Loop on frames
while 1:
    # Get frames
    metadata, image = sensor_dll.get_image()

    # Show frames
    data = sensor_dll._sensor_dll.get_total_power_consumption_mw()

    # cv2.putText(image_to_show, f"Exposure: {coarse_exp_lines_a:.2f} ms",(20, 300), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    # cv2.putText(image_to_show, f"context ={current_context}", (20, 300),
    #           cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
    # cv2.putText(image_to_show, f"Gain: B={blue_gain:.2f} R={red_gain:.2f} G={green_gain:.2f}", (20, 400),
    #            cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    # cv2.putText(image_to_show, f"Stats: B={sensor_stats_blue:.2f} R={sensor_stats_red:.2f} G={sensor_stats_green:.2f}",
    #            (20, 500), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    # cv2.putText(image_to_show, f"Analog gain={analog_gain:.2f} exposure={coarse_exp_lines_a:.2f}ms ",
    #            (20, 600), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)

    cv2.putText(image, f"Power consumption : {data:.2f} mW", (20, 650), cv2.FONT_HERSHEY_SIMPLEX, 1,
                (255, 255, 255), 2)
    print(data)
    k = smart_imshow.set_image(image, bits_per_pixel)
    # Press ESC to Exit
    if k == 27:
        break

sensor_dll.stop_stream()
sensor_dll.deinit_board()
