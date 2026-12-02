from vd65g4_constants import *
from image_sensor_python_sdk import SensorDll, BITS_10, BITS_8
from math import gcd


def decode_frame(raw_frame, *args):
    # Decode status line
    x_size = int(raw_frame[VD65G4_REG_STATUS_X_SIZE]) + 256 * int(raw_frame[VD65G4_REG_STATUS_X_SIZE + 1])
    y_size = int(raw_frame[VD65G4_REG_STATUS_Y_SIZE]) + 256 * int(raw_frame[VD65G4_REG_STATUS_Y_SIZE + 1])
    bits_per_pixel = int(raw_frame[VD65G4_REG_STATUS_FORMAT_CTRL])
    frame_counter = int(raw_frame[VD65G4_REG_STATUS_FRAME_COUNTER]) + 256 * int(raw_frame[VD65G4_REG_STATUS_FRAME_COUNTER + 1])
    current_context = int(raw_frame[VD65G4_REG_STATUS_CURRENT_CONTEXT])
    analog_gain = int(raw_frame[VD65G4_REG_STATUS_EXPOSURE_ANALOG_GAIN])
    coarse_exp_lines_a = int(raw_frame[VD65G4_REG_STATUS_VT_COARSE_EXP_LINES_A])
    coarse_exp_lines_b = int(raw_frame[VD65G4_REG_STATUS_VT_COARSE_EXP_LINES_B])
    temperature = int(raw_frame[VD65G4_REG_STATUS_TEMPERATURE])
    #exposure_coarse_exp_lines_a = int(raw_frame[VD55G1_REG_STATUS_EXPOSURE_COARSE_EXP_LINES_A])
    assert bits_per_pixel in [BITS_8, BITS_10], f"Unsupported bits per pixel: {bits_per_pixel}"

    # Check that the frame width can be sent by 4-bytes packet
    cx3_limits = gcd(bits_per_pixel, 32)
    assert (x_size * bits_per_pixel) % 32 == 0, (f"frame width must be a multiple of {32 // cx3_limits} "
                                                 f"when working with {bits_per_pixel} bits due to cx3 limitations")

    x_size_in_bytes = int(bits_per_pixel * x_size / 8)
    status_line_number = 512 // x_size_in_bytes + 1

    image_buffer = raw_frame[status_line_number*x_size_in_bytes:].reshape((y_size, -1))

    if bits_per_pixel == BITS_10:
        decoded_image = SensorDll.decode_raw_10(image_buffer)
    else:
        decoded_image = image_buffer

    # Generate metadata
    metadata = {
        'width': x_size,
        'height': y_size,
        'bits_per_pixels': bits_per_pixel,
        'frame_counter': frame_counter,
        'current_context': current_context,
        'analog_gain':analog_gain,
        #'exposure_coarse_exp_lines_a':exposure_coarse_exp_lines_a,
        'coarse_exp_lines_a':coarse_exp_lines_a,
        'coarse_exp_lines_b': coarse_exp_lines_b,
        'temperature': temperature,
    }

    return metadata, decoded_image
