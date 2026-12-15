import cv2
import numpy as np

from vd65g4_constants import *
from vd65g4_frame_decoding import decode_frame
from image_sensor_python_sdk import *
from smart_imshow import SmartImshow


bits_per_pixel = BITS_10
oversampling = 4
edge_percentile = 97

frame_width = 800
frame_height = 700
orientation = VD65G4_REG_LUT_Y_FLIP

WINDOW_NAME = "VD65G4 MTF"
PLOT_WINDOW_NAME = "MTF Curve"
preview_scale = 1.8


def to_uint8(raw_image: np.ndarray, bpp: int) -> np.ndarray:
    max_val = (1 << int(bpp)) - 1
    img = np.clip(raw_image, 0, max_val).astype(np.float32)
    img = (img * (255.0 / max_val)).astype(np.uint8)
    return img


def get_roi_from_rect(image_gray: np.ndarray, roi_rect):
    h, w = image_gray.shape[:2]

    if roi_rect is None:
        return None, None

    x, y, rw, rh = roi_rect
    x = int(max(0, min(x, w - 1)))
    y = int(max(0, min(y, h - 1)))
    rw = int(max(1, min(rw, w - x)))
    rh = int(max(1, min(rh, h - y)))

    if rw < 32 or rh < 32:
        return None, None

    return image_gray[y:y + rh, x:x + rw], (x, y, rw, rh)


def estimate_edge_normal_and_center(roi_u8: np.ndarray):
    roi_f = roi_u8.astype(np.float32)
    gx = cv2.Sobel(roi_f, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(roi_f, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.magnitude(gx, gy)

    thr = np.percentile(mag, edge_percentile)
    ys, xs = np.where(mag >= thr)
    if xs.size < 100:
        return None, None

    pts = np.stack([xs.astype(np.float32), ys.astype(np.float32)], axis=1)
    center = pts.mean(axis=0)

    pts_centered = pts - center
    cov = np.cov(pts_centered.T)
    evals, evecs = np.linalg.eigh(cov)

    tangent = evecs[:, np.argmax(evals)]
    normal = np.array([-tangent[1], tangent[0]], dtype=np.float32)
    n_norm = np.linalg.norm(normal)
    if n_norm < 1e-8:
        return None, None
    normal /= n_norm

    return normal, center


def compute_esf(roi_u8: np.ndarray, normal: np.ndarray, center: np.ndarray, os_factor: int):
    h, w = roi_u8.shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)

    dx = xs - center[0]
    dy = ys - center[1]
    d = dx * normal[0] + dy * normal[1]

    d_flat = d.ravel()
    i_flat = roi_u8.astype(np.float32).ravel()

    d_min = d_flat.min()
    d_max = d_flat.max()
    if d_max <= d_min:
        return None, None

    bin_idx = np.floor((d_flat - d_min) * os_factor).astype(np.int32)
    n_bins = int((d_max - d_min) * os_factor) + 1
    if n_bins < 32:
        return None, None

    sums = np.bincount(bin_idx, weights=i_flat, minlength=n_bins).astype(np.float64)
    cnts = np.bincount(bin_idx, minlength=n_bins).astype(np.float64)
    valid = cnts > 0
    if valid.sum() < 32:
        return None, None

    esf = np.zeros_like(sums, dtype=np.float64)
    esf[valid] = sums[valid] / cnts[valid]

    x = np.arange(n_bins)
    esf = np.interp(x, x[valid], esf[valid])

    esf = cv2.GaussianBlur(esf.reshape(-1, 1), (1, 9), 0).ravel()

    pos_px = (x / float(os_factor)) + d_min
    return pos_px, esf


def compute_mtf_from_esf(esf: np.ndarray, os_factor: int):
    if esf.size < 64:
        return None, None

    lsf = np.diff(esf)
    if lsf.size < 32:
        return None, None

    lsf = lsf - np.mean(lsf)
    window = np.hamming(lsf.size)
    lsf_win = lsf * window

    n_fft = 1
    while n_fft < max(512, lsf_win.size * 4):
        n_fft <<= 1

    mtf = np.abs(np.fft.rfft(lsf_win, n=n_fft))
    if mtf[0] == 0:
        return None, None
    mtf /= mtf[0]

    freq = np.fft.rfftfreq(n_fft, d=1.0 / os_factor)
    mask = freq <= 0.5
    return freq[mask], mtf[mask]


def find_mtf50(freq: np.ndarray, mtf: np.ndarray):
    if freq is None or mtf is None or freq.size < 2:
        return None

    above = mtf >= 0.5
    if np.all(above):
        return None

    idx = np.argmax(~above)
    if idx == 0:
        return float(freq[0])

    x0, x1 = freq[idx - 1], freq[idx]
    y0, y1 = mtf[idx - 1], mtf[idx]
    if y1 == y0:
        return float(x1)

    return float(x0 + (0.5 - y0) * (x1 - x0) / (y1 - y0))


def draw_mtf_plot(freq: np.ndarray, mtf: np.ndarray, mtf50: float):
    h, w = 260, 420
    plot = np.full((h, w, 3), 255, dtype=np.uint8)

    cv2.rectangle(plot, (40, 20), (390, 220), (0, 0, 0), 1)
    cv2.putText(plot, "0.0", (32, 238), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)
    cv2.putText(plot, "0.5 cyc/px", (320, 238), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)
    cv2.putText(plot, "1.0", (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)
    cv2.putText(plot, "0.0", (10, 222), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)

    if freq is not None and mtf is not None and freq.size > 1:
        x = 40 + (freq / 0.5) * 350.0
        y = 220 - (np.clip(mtf, 0, 1) * 200.0)
        pts = np.stack([x, y], axis=1).astype(np.int32)
        cv2.polylines(plot, [pts], False, (255, 0, 0), 2)

        y50 = int(220 - 0.5 * 200)
        cv2.line(plot, (40, y50), (390, y50), (180, 180, 180), 1)

        if mtf50 is not None:
            x50 = int(40 + (mtf50 / 0.5) * 350.0)
            cv2.line(plot, (x50, 20), (x50, 220), (0, 0, 255), 1)
            cv2.putText(plot, f"MTF50: {mtf50:.3f} cyc/px", (45, 16),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)

    return plot


def bayer_to_rgb(image_u8: np.ndarray, orientation_value: int) -> np.ndarray:
    if orientation_value == VD65G4_REG_LUT_NO_FLIP:
        return cv2.cvtColor(image_u8, cv2.COLOR_BAYER_RG2RGB)
    if orientation_value == VD65G4_REG_LUT_X_FLIP:
        return cv2.cvtColor(image_u8, cv2.COLOR_BAYER_GR2RGB)
    if orientation_value == VD65G4_REG_LUT_Y_FLIP:
        return cv2.cvtColor(image_u8, cv2.COLOR_BAYER_GB2RGB)
    if orientation_value == VD65G4_REG_LUT_XY_FLIP:
        return cv2.cvtColor(image_u8, cv2.COLOR_BAYER_BG2RGB)
    raise ValueError(f"Unsupported orientation: {orientation_value}")


# AWB (digital gain on sensor)
awb_enabled = True
awb_update_interval = 5     # frames
awb_alpha = 0.25            # smoothing (0~1)
awb_gain_min = 0.5
awb_gain_max = 4.0

digital_gain_r = 1.0
digital_gain_g = 1.0
digital_gain_b = 1.0

sensor_dll = SensorDll(LIB_NAME, decode_frame)
sensor_dll.init_board()

try:
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_START, 2)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_START, 2)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_X_WIDTH, frame_width)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_Y_HEIGHT, frame_height)
    sensor_dll.Write16(VD65G4_REG_STATICS_FORMAT_CTRL, bits_per_pixel)
    sensor_dll.Write16(VD65G4_REG_STATICS_ORIENTATION, orientation)
    sensor_dll.Write8(VD65G4_REG_CONTEXTS_READOUT_CTRL, VD65G4_REG_LUT_NORMAL_STREAMING)

    sensor_dll.start_stream()

    smart_imshow = SmartImshow(WINDOW_NAME)
    cv2.namedWindow(PLOT_WINDOW_NAME, cv2.WINDOW_NORMAL)

    cv2.resizeWindow(WINDOW_NAME, int(frame_width * preview_scale), int(frame_height * preview_scale))
    cv2.resizeWindow(PLOT_WINDOW_NAME, 840, 520)

    frame_idx = 0

    while 1:
        metadata, raw_image = sensor_dll.get_image()
        image_u8 = to_uint8(raw_image, bits_per_pixel)

        if image_u8.shape[1] != frame_width or image_u8.shape[0] != frame_height:
            image_u8 = cv2.resize(image_u8, (frame_width, frame_height), interpolation=cv2.INTER_NEAREST)

        preview_rgb = bayer_to_rgb(image_u8, orientation)
        mtf_gray = cv2.cvtColor(preview_rgb, cv2.COLOR_RGB2GRAY)
        image_to_show = cv2.cvtColor(preview_rgb, cv2.COLOR_RGB2BGR)

        k = smart_imshow.set_image(image_to_show, 8)

        roi_rect = None
        if smart_imshow._selection_state == SmartImshow.SELECTION_IS_VALID:
            x0, y0 = smart_imshow._top_left_corner
            x1, y1 = smart_imshow._bottom_right_corner
            roi_rect = (x0, y0, max(1, x1 - x0), max(1, y1 - y0))

        roi, valid_rect = get_roi_from_rect(mtf_gray, roi_rect)

        mtf50 = None
        freq = None
        mtf = None

        if valid_rect is not None:
            normal, center = estimate_edge_normal_and_center(roi)
            if normal is not None:
                _, esf = compute_esf(roi, normal, center, oversampling)
                if esf is not None:
                    freq, mtf = compute_mtf_from_esf(esf, oversampling)
                    mtf50 = find_mtf50(freq, mtf)

        plot = draw_mtf_plot(freq, mtf, mtf50)
        cv2.imshow(PLOT_WINDOW_NAME, plot)
        cv2.waitKey(1)

        if k == SmartImshow.ESCAPE_KEY:
            break

finally:
    sensor_dll.stop_stream()
    sensor_dll.deinit_board()
    cv2.destroyAllWindows()


def apply_digital_gains_sensor(r_gain: float, g_gain: float, b_gain: float):
    # 5.8 fixed point: 1.0x = 256
    r_reg = int(np.clip(round(r_gain * 256.0), 1, 0xFFFF))
    g_reg = int(np.clip(round(g_gain * 256.0), 1, 0xFFFF))
    b_reg = int(np.clip(round(b_gain * 256.0), 1, 0xFFFF))

    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 1)
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0, g_reg)      # G
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 2, r_reg)  # R
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 4, b_reg)  # B
    sensor_dll.Write16(VD65G4_REG_CONTEXTS_EXPOSURE_MANUAL_DIGITAL_GAIN_CH0 + 6, g_reg)  # G
    sensor_dll.Write8(VD65G4_REG_DYNAMICS_GROUP_PARAM_HOLD, 0)


def update_awb_gains_from_rgb(preview_rgb: np.ndarray, r_gain: float, g_gain: float, b_gain: float):
    rgb = preview_rgb.astype(np.float32)

    r_mean = float(np.mean(rgb[:, :, 0]))
    g_mean = float(np.mean(rgb[:, :, 1]))
    b_mean = float(np.mean(rgb[:, :, 2]))

    eps = 1e-6
    target = (r_mean + g_mean + b_mean) / 3.0

    r_target = target / max(r_mean, eps)
    g_target = target / max(g_mean, eps)
    b_target = target / max(b_mean, eps)

    r_gain_new = (1.0 - awb_alpha) * r_gain + awb_alpha * (r_gain * r_target)
    g_gain_new = (1.0 - awb_alpha) * g_gain + awb_alpha * (g_gain * g_target)
    b_gain_new = (1.0 - awb_alpha) * b_gain + awb_alpha * (b_gain * b_target)

    r_gain_new = float(np.clip(r_gain_new, awb_gain_min, awb_gain_max))
    g_gain_new = float(np.clip(g_gain_new, awb_gain_min, awb_gain_max))
    b_gain_new = float(np.clip(b_gain_new, awb_gain_min, awb_gain_max))

    # normalize to keep one channel at 1x baseline
    min_gain = min(r_gain_new, g_gain_new, b_gain_new)
    r_gain_new /= min_gain
    g_gain_new /= min_gain
    b_gain_new /= min_gain

    return r_gain_new, g_gain_new, b_gain_new