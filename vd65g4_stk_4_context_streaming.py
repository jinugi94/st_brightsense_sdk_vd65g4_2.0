
from pickletools import uint8
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow

import os
from dataclasses import dataclass
from typing import Dict, Tuple

import cv2
import numpy as np

from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import SensorDll
from smart_imshow import SmartImshow


# =============================================================================
# User configuration
# =============================================================================

BITS_PER_PIXEL = BITS_8

CTX_SIZE = 0x50
CTX0 = 0 * CTX_SIZE
CTX1 = 1 * CTX_SIZE
CTX2 = 2 * CTX_SIZE
CTX3 = 3 * CTX_SIZE

LINE_TIME_US = 8.96

INITIAL_GREEN_GAIN = 2.0
INITIAL_RED_GAIN = 2.0
INITIAL_BLUE_GAIN = 2.0

ANALOG_GAIN = 2.0
EXPOSURE_LINES_A = 1000

FPS_CTX0 = 10
FPS_CTX1 = 10
FPS_CTX2 = 10
FPS_CTX3 = 10

EXPOSURE_MODE = VD65G4_REG_LUT_AUTOMATIC_MODE
# EXPOSURE_MODE = VD65G4_REG_LUT_MANUAL_MODE

ORIENTATION = VD65G4_REG_LUT_Y_FLIP
SATURATION = 0.15

MIN_DIGITAL_GAIN = 1.0
MAX_DIGITAL_GAIN = 8.0

EXPOSURE_TARGET_PERCENT_A = 50
LEAK_PROPORTION_FLOAT = 2.1
STEP_PROPORTION_FLOAT = 2.1

DEVICE_REV_EXPECTED = 0x3030

CHANNEL_STAT_CTRL_REG = 0x4A4

DISPLAY_MAX_WIDTH = 1280
DISPLAY_MAX_HEIGHT = 800

HEADER_HEIGHT = 64
FOOTER_HEIGHT = 150


# =============================================================================
# Data classes
# =============================================================================

@dataclass(frozen=True)
class ContextConfig:
    base: int
    name: str
    x_start: int
    y_start: int
    width: int
    height: int
    fps: int
    readout_ctrl: int


@dataclass
class WhiteBalanceState:
    blue_gain: float = INITIAL_BLUE_GAIN
    red_gain: float = INITIAL_RED_GAIN
    green_gain: float = INITIAL_GREEN_GAIN


# =============================================================================
# Utility functions
# =============================================================================

def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(value, high))


def frame_length_from_fps(fps: int, line_time_us: float) -> int:
    return int(1e6 / (fps * line_time_us))


def leak_prop_to_reg(leak_prop: float) -> int:
    leak_prop = clamp(leak_prop, 0.0, 1.999969482421875)
    raw = int(round(leak_prop * (1 << 15)))
    return raw & 0xFFFF


def step_prop_to_reg(step_prop: float) -> int:
    step_prop = clamp(step_prop, 0.0, 255.996)
    raw = int(round(step_prop * (1 << 8)))
    return raw & 0xFFFF


def analog_gain_to_reg(analog_gain: float) -> int:
    if analog_gain <= 1.0:
        return 0
    reg = int(32 * (1 - 1 / analog_gain))
    return max(0, min(reg, 0xFFFF))


def metadata_analog_gain_to_float(raw_analog_gain: int) -> float:
    if raw_analog_gain >= 32:
        return float("inf")
    return 32 / (32 - raw_analog_gain)


def exposure_lines_to_ms(lines: int, line_time_us: float) -> float:
    return (lines * line_time_us) / 1000.0


def get_bayer_conversion_code(orientation: int) -> int:
    if orientation == VD65G4_REG_LUT_NO_FLIP:
        return cv2.COLOR_BAYER_RG2RGB
    if orientation == VD65G4_REG_LUT_X_FLIP:
        return cv2.COLOR_BAYER_GR2RGB
    if orientation == VD65G4_REG_LUT_Y_FLIP:
        return cv2.COLOR_BAYER_GB2RGB
    if orientation == VD65G4_REG_LUT_XY_FLIP:
        return cv2.COLOR_BAYER_BG2RGB
    raise ValueError(f"Unsupported orientation: {orientation}")


def get_channel_stat_ctrl_value(orientation: int) -> int:
    if orientation == VD65G4_REG_LUT_NO_FLIP:
        return 0x30131101
    if orientation == VD65G4_REG_LUT_X_FLIP:
        return 0x31121001
    if orientation == VD65G4_REG_LUT_Y_FLIP:
        return 0x32111001
    if orientation == VD65G4_REG_LUT_XY_FLIP:
        return 0x33101101
    raise ValueError(f"Unsupported orientation: {orientation}")


def apply_color_matrix(image_rgb: np.ndarray, saturation: float) -> np.ndarray:
    color_matrix = np.array([
        [1.0 + 2.0 * saturation, -saturation, -saturation],
        [-saturation, 1.0 + 2.0 * saturation, -saturation],
        [-saturation, -saturation, 1.0 + 2.0 * saturation],
    ], dtype=np.float32)
    awb_matrix = np.array([
        [1.50, 0.00, 0.00],  # B
        [0.00, 1.06, 0.00],  # G boosted
        [0.00, 0.00, 1.00],  # R slightly reduced
    ], dtype=np.float32)

    transformed = np.dot(image_rgb.astype(np.float32), awb_matrix.T)
    transformed = np.clip(transformed, 0, 255).astype(np.uint8)
    return transformed


def resize_for_display(image: np.ndarray, max_width: int, max_height: int) -> np.ndarray:
    h, w = image.shape[:2]
    scale = min(max_width / w, max_height / h, 1.0)
    new_w = max(1, int(w * scale))
    new_h = max(1, int(h * scale))
    return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)


def build_contexts() -> Tuple[ContextConfig, ...]:
    return (
        ContextConfig(
            base=CTX0,
            name="NORMAL",
            x_start=2,
            y_start=2,
            width=800,
            height=700,
            fps=FPS_CTX0,
            readout_ctrl=VD65G4_REG_LUT_NORMAL_STREAMING,
        ),
        ContextConfig(
            base=CTX1,
            name="BINNING",
            x_start=6,
            y_start=8,
            width=768,
            height=664,
            fps=FPS_CTX1,
            readout_ctrl=VD65G4_REG_LUT_DIGITAL_BINNING_X2,
        ),
        ContextConfig(
            base=CTX2,
            name="SUB-SAMPLING",
            x_start=6,
            y_start=8,
            width=768,
            height=664,
            fps=FPS_CTX2,
            readout_ctrl=VD65G4_REG_LUT_SUB_SAMPLING_X2,
        ),
        ContextConfig(
            base=CTX3,
            name="CROPPING",
            x_start=6,
            y_start=8,
            width=768,
            height=664,
            fps=FPS_CTX3,
            readout_ctrl=VD65G4_REG_LUT_NORMAL_STREAMING,
        ),
    )


def get_context_name(context_id: int, contexts: Tuple[ContextConfig, ...]) -> str:
    if 0 <= context_id < len(contexts):
        return contexts[context_id].name
    return f"UNKNOWN({context_id})"


def draw_label(
    img: np.ndarray,
    text: str,
    org: Tuple[int, int],
    color: Tuple[int, int, int] = (255, 255, 255),
    scale: float = 0.7,
    thickness: int = 2,
    bg_color: Tuple[int, int, int] = (0, 0, 0),
    padding: int = 4,
) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), baseline = cv2.getTextSize(text, font, scale, thickness)
    x, y = org

    cv2.rectangle(
        img,
        (x - padding, y - th - padding),
        (x + tw + padding, y + baseline + padding),
        bg_color,
        -1,
    )
    cv2.putText(img, text, (x, y), font, scale, color, thickness, cv2.LINE_AA)


# =============================================================================
# Sensor configuration helpers
# =============================================================================

def configure_global_settings(sensor: SensorDll, bits_per_pixel: int, orientation: int) -> None:
    sensor.Write16(VD65G4_REG_STATICS_LINE_LENGTH, 1344)
    sensor.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
    sensor.Write16(VD65G4_REG_STATICS_ORIENTATION, orientation)

    sensor.Write8(
        VD65G4_REG_STATICS_EXPOSURE_USE_CASES,
        VD65G4_REG_LUT_SINGLE_EXPOSURE_LDR,
    )

    sensor.Write16(VD65G4_REG_STATICS_CONTEXT_NEXT_CONTEXT, 0x0321)
    sensor.Write16(VD65G4_REG_STATICS_CONTEXT_REPEAT_COUNT_CTX0, 0x0001)
    sensor.Write16(VD65G4_REG_STATICS_CONTEXT_REPEAT_COUNT_CTX1, 0x0001)
    sensor.Write16(VD65G4_REG_STATICS_CONTEXT_REPEAT_COUNT_CTX2, 0x0001)
    sensor.Write16(VD65G4_REG_STATICS_CONTEXT_REPEAT_COUNT_CTX3, 0x0001)

    sensor.Write32(CHANNEL_STAT_CTRL_REG, get_channel_stat_ctrl_value(orientation))


def configure_context(sensor: SensorDll, ctx: ContextConfig, exposure_mode: int) -> None:
    frame_length = frame_length_from_fps(ctx.fps, LINE_TIME_US)

    sensor.Write16(VD65G4_REG_CONTEXTS_X_START + ctx.base, ctx.x_start)
    sensor.Write16(VD65G4_REG_CONTEXTS_Y_START + ctx.base, ctx.y_start)
    sensor.Write16(VD65G4_REG_CONTEXTS_X_WIDTH + ctx.base, ctx.width)
    sensor.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT + ctx.base, ctx.height)
    sensor.Write8(VD65G4_REG_CONTEXTS_EXPOSURE_MODE + ctx.base, exposure_mode)
    sensor.Write16(VD65G4_REG_CONTEXTS_FRAME_LENGTH + ctx.base, frame_length)

    sensor.Write8(VD65G4_REG_CONTEXTS_GPIO_0_CTRL + ctx.base, VD65G4_REG_LUT_FSYNC_OUT)
    sensor.Write8(VD65G4_REG_CONTEXTS_GPIO_1_CTRL + ctx.base, VD65G4_REG_LUT_STROBE_MODE)
    sensor.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL + ctx.base, ctx.readout_ctrl)

    print(f"[INFO] Context {ctx.name}: frame_length={frame_length}")


def configure_all_contexts(sensor: SensorDll, exposure_mode: int) -> Tuple[ContextConfig, ...]:
    contexts = build_contexts()
    for ctx in contexts:
        configure_context(sensor, ctx, exposure_mode)
    return contexts


def configure_exposure(sensor: SensorDll, exposure_mode: int, exposure_lines_a: int) -> None:
    sensor.Write8(VD65G4_REG_DYNAMICS_EXPOSURE_TARGET_PERCENTAGE_A, EXPOSURE_TARGET_PERCENT_A)

    if exposure_mode == VD65G4_REG_LUT_AUTOMATIC_MODE:
        leak_prop = leak_prop_to_reg(LEAK_PROPORTION_FLOAT)
        step_prop = step_prop_to_reg(STEP_PROPORTION_FLOAT)

        sensor.Write16(VD65G4_REG_DYNAMICS_EXPOSURE_LEAK_PROPORTION_A, leak_prop)

        if "VD65G4_REG_DYNAMICS_EXPOSURE_STEP_PROPORTION_A" in globals():
            sensor.Write16(VD65G4_REG_DYNAMICS_EXPOSURE_STEP_PROPORTION_A, step_prop)

        print("[INFO] Auto exposure enabled")
        print(f"[INFO] Exposure target percentage A = {EXPOSURE_TARGET_PERCENT_A}")
        print(f"[INFO] Leak proportion register = 0x{leak_prop:04X}")
        print(f"[INFO] Step proportion register = 0x{step_prop:04X}")
    else:
        for base in (CTX0, CTX1, CTX2, CTX3):
            sensor.Write16(
                VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_COARSE_EXPOSURE_LINES_A + base,
                exposure_lines_a
            )

        print("[INFO] Manual exposure enabled")
        print(f"[INFO] Coarse exposure lines A = {exposure_lines_a}")
        print(f"[INFO] Exposure time = {exposure_lines_to_ms(exposure_lines_a, LINE_TIME_US):.3f} ms")


def configure_analog_gain(sensor: SensorDll, analog_gain: float) -> None:
    reg_value = analog_gain_to_reg(analog_gain)
    for base in (CTX0, CTX1, CTX2, CTX3):
        sensor.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_ANALOG_GAIN + base, reg_value)

    print(f"[INFO] Manual analog gain float = {analog_gain}")
    print(f"[INFO] Manual analog gain reg   = {reg_value}")


def apply_digital_gains(sensor: SensorDll, ctx_base: int, blue_gain: float, red_gain: float, green_gain: float) -> None:
    sensor.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 1)
    try:
        sensor.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + ctx_base, int(green_gain * 256))
        sensor.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + ctx_base + 2, int(red_gain * 256))
        sensor.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + ctx_base + 4, int(blue_gain * 256))
        sensor.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + ctx_base + 6, int(green_gain * 256))
    finally:
        sensor.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 0)


# =============================================================================
# Sensor runtime helpers
# =============================================================================

def read_sensor_info(sensor: SensorDll) -> bool:
    is_cut_3 = sensor.Read16(VD65G4_REG_STATUS_DEVICE_REVISION) == DEVICE_REV_EXPECTED
    assert is_cut_3, "This script only works with cut 3 sensors"

    fw_patch_rev = sensor.Read16(VD65G4_REG_STATUS_FWPATCH_REVISION)
    mipi_data_rate = sensor.Read32(VD65G4_REG_SENSOR_SETTINGS_MIPI_DATA_RATE)
    ext_clock = sensor.Read32(VD65G4_REG_SENSOR_SETTINGS_EXT_CLOCK)

    print(f"[INFO] Firmware patch revision: {fw_patch_rev}")
    print(f"[INFO] MIPI data rate: {mipi_data_rate}")
    print(f"[INFO] External clock: {ext_clock}")

    return is_cut_3


def get_stats(sensor: SensorDll, is_cut_3: bool = True) -> Dict[str, float]:
    accumulators = np.zeros((3, 16), dtype=np.uint16)
    status_register_address = 0xA90 if is_cut_3 else 0xA2C

    for acc_id in range(3):
        for i in range(16):
            accumulators[acc_id, i] = sensor.Read16(status_register_address + i * 2 + acc_id * 0x20)

    return {
        "green": float(np.average(accumulators[0])) / 100.0,
        "blue": float(np.average(accumulators[1])) / 100.0,
        "red": float(np.average(accumulators[2])) / 100.0,
    }


def update_white_balance(state: WhiteBalanceState, stats: Dict[str, float]) -> Tuple[float, float, float]:
    blue_boost = 1.0
    red_boost = 1.0
    green_boost = 1.0

    if stats["red"] > 1.0 and stats["green"] > 1.0 and stats["blue"] > 1.0:
        max_channel = max(stats["blue"], stats["red"], stats["green"])

        blue_boost = max_channel / stats["blue"]
        red_boost = max_channel / stats["red"]
        green_boost = max_channel / stats["green"]

        state.blue_gain *= blue_boost
        state.red_gain *= red_boost
        state.green_gain *= green_boost

        min_gain = min(state.blue_gain, state.red_gain, state.green_gain)
        state.blue_gain /= min_gain
        state.red_gain /= min_gain
        state.green_gain /= min_gain

        state.blue_gain = clamp(state.blue_gain, MIN_DIGITAL_GAIN, MAX_DIGITAL_GAIN)
        state.red_gain = clamp(state.red_gain, MIN_DIGITAL_GAIN, MAX_DIGITAL_GAIN)
        state.green_gain = clamp(state.green_gain, MIN_DIGITAL_GAIN, MAX_DIGITAL_GAIN)

    return blue_boost, red_boost, green_boost


def process_frame(image_bayer: np.ndarray, orientation: int, saturation: float) -> np.ndarray:
    conversion_code = get_bayer_conversion_code(orientation)
    demosaiced_img = cv2.cvtColor(image_bayer, conversion_code)
    return apply_color_matrix(demosaiced_img, saturation)


def overlay_info_pretty(
    image: np.ndarray,
    current_context: int,
    contexts: Tuple[ContextConfig, ...],
    wb_state: WhiteBalanceState,
    stats: Dict[str, float],
    analog_gain_float: float,
    exposure_ms: float,
    temperature: float,
) -> np.ndarray:
    h, w = image.shape[:2]
    canvas = np.zeros((h + HEADER_HEIGHT + FOOTER_HEIGHT, w, 3), dtype=np.uint8)

    # Background panels
    canvas[:HEADER_HEIGHT, :] = (35, 35, 35)
    canvas[HEADER_HEIGHT:HEADER_HEIGHT + h, :] = image
    canvas[HEADER_HEIGHT + h:, :] = (25, 25, 25)

    # Decorative separators
    cv2.line(canvas, (0, HEADER_HEIGHT - 2), (w, HEADER_HEIGHT - 2), (0, 180, 255), 2)
    cv2.line(canvas, (0, HEADER_HEIGHT + h), (w, HEADER_HEIGHT + h), (0, 180, 255), 2)

    context_name = get_context_name(current_context, contexts)

    # Header
    draw_label(
        canvas,
        f"VD65G4 - {context_name}",
        (20, 42),
        color=(255, 255, 255),
        scale=0.65,
        thickness=2,
        bg_color=(60, 60, 60),
    )

    draw_label(
        canvas,
        f"CTX {current_context}",
        (w - 130, 42),
        color=(0, 255, 255),
        scale=0.65,
        thickness=2,
        bg_color=(50, 50, 50),
    )

    # Footer rows
    y0 = HEADER_HEIGHT + h + 34
    dy = 32

    draw_label(
        canvas,
        f"Digital Gain   B={wb_state.blue_gain:.2f}   R={wb_state.red_gain:.2f}   G={wb_state.green_gain:.2f}",
        (20, y0),
        color=(255, 255, 255),
        scale=0.40,
        thickness=1,
        bg_color=(40, 40, 40),
    )

    draw_label(
        canvas,
        f"Sensor Stats   B={stats['blue']:.2f}   R={stats['red']:.2f}   G={stats['green']:.2f}",
        (20, y0 + dy),
        color=(200, 255, 200),
        scale=0.40,
        thickness=1,
        bg_color=(40, 40, 40),
    )

    draw_label(
        canvas,
        f"Analog Gain={analog_gain_float:.2f}x   Exposure={exposure_ms:.2f} ms   Temperature={temperature:.2f} C",
        (20, y0 + 2 * dy),
        color=(255, 220, 180),
        scale=0.40,
        thickness=1,
        bg_color=(40, 40, 40),
    )
    return canvas


def create_windows(contexts: Tuple[ContextConfig, ...]) -> Dict[int, SmartImshow]:
    return {
        idx: SmartImshow(ctx.name)
        for idx, ctx in enumerate(contexts)
    }


def configure_sensor(sensor: SensorDll) -> Tuple[ContextConfig, ...]:
    read_sensor_info(sensor)
    configure_global_settings(sensor, BITS_PER_PIXEL, ORIENTATION)
    contexts = configure_all_contexts(sensor, EXPOSURE_MODE)
    configure_analog_gain(sensor, ANALOG_GAIN)
    configure_exposure(sensor, EXPOSURE_MODE, EXPOSURE_LINES_A)
    return contexts


def run_stream_loop(sensor: SensorDll) -> None:
    contexts = configure_sensor(sensor)
    windows = create_windows(contexts)
    wb_state = WhiteBalanceState()

    frame_counter = 0
    is_cut_3 = True

    sensor.start_stream()
    print("[INFO] Streaming started")

    try:
        while True:
            k = -1

            stats = get_stats(sensor, is_cut_3=is_cut_3)
            metadata, image_bayer = sensor.get_image()

            current_context = metadata["current_context"]
            raw_analog_gain = metadata["analog_gain"]
            coarse_exp_lines_a = metadata["coarse_exp_lines_a"]
            temperature = metadata.get("temperature", 0.0)

            analog_gain_float = metadata_analog_gain_to_float(raw_analog_gain)

            if frame_counter < 2:
                frame_counter += 1
                blue_boost = red_boost = green_boost = 1.0
            else:
                frame_counter = 0
                blue_boost, red_boost, green_boost = update_white_balance(wb_state, stats)
                #apply_digital_gains(
                #    sensor,
                #    current_context * CTX_SIZE,
                #    wb_state.blue_gain,
                #    wb_state.red_gain,
                #    wb_state.green_gain,
                #)

            if EXPOSURE_MODE == VD65G4_REG_LUT_AUTOMATIC_MODE:
                exposure_ms = exposure_lines_to_ms(coarse_exp_lines_a, LINE_TIME_US)
            else:
                exposure_ms = exposure_lines_to_ms(EXPOSURE_LINES_A, LINE_TIME_US)

            image_rgb = process_frame(image_bayer, ORIENTATION, SATURATION)
            image_rgb = resize_for_display(image_rgb, DISPLAY_MAX_WIDTH, DISPLAY_MAX_HEIGHT)

            image_to_show = overlay_info_pretty(
                image=image_rgb,
                current_context=current_context,
                contexts=contexts,
                wb_state=wb_state,
                stats=stats,
                analog_gain_float=analog_gain_float,
                exposure_ms=exposure_ms,
                temperature=temperature,
            )

            if current_context in windows:
                k = windows[current_context].set_image(image_to_show, BITS_PER_PIXEL)

            #print(
            #    f"[INFO] ctx={current_context} temp={temperature:.2f} "
            #    f"boost(B,R,G)=({blue_boost:.3f},{red_boost:.3f},{green_boost:.3f}) "
            #    f"gain(B,R,G)=({wb_state.blue_gain:.3f},{wb_state.red_gain:.3f},{wb_state.green_gain:.3f}) "
            #    f"stats(B,R,G)=({stats['blue']:.3f},{stats['red']:.3f},{stats['green']:.3f}) "
            #    f"analog={analog_gain_float:.3f} exp_ms={exposure_ms:.3f}"
            #)

            if k == 27:
                print("[INFO] ESC pressed, exiting")
                break

    finally:
        print("[INFO] Stopping stream")
        sensor.stop_stream()
        sensor.deinit_board()
        print("[INFO] Sensor deinitialized")


def main() -> None:
    sensor = SensorDll(LIB_NAME, decode_frame)
    sensor.init_board()
    run_stream_loop(sensor)


if __name__ == "__main__":
    main()