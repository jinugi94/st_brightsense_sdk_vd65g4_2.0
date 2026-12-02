from PIL import Image

from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *

bits_per_pixel = BITS_8


# Init the board
sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

# Set the sensor configuration (VD65G4 specific)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, 800)
sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, 700)
sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)

# Subtraction
sensor_dll.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE, VD65G4_REG_LUT_MANUAL_MODE)

# Start the stream
sensor_dll.start_stream()

# Loop on frames
list_images = []
for integration in range(1000, 2000, 100):

    # Set integration time
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_A, integration)

    # Get frames
    metadata, image = sensor_dll.get_image()
    print(integration, np.mean(image))
    list_images.append((integration, image))

# Saving image has to be done out of the grabbing loop.
# This reduces the computation time inside the loop and reduces the chance to skip a frame at high fps
for integration, image in list_images:
    png_image = Image.fromarray(image)
    png_image.save("img/VD65G4_int_%d.png" % integration)


sensor_dll.stop_stream()
sensor_dll.deinit_board()
