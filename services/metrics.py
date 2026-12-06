"""Image quality metrics."""
import numpy as np


def mse(original, reconstructed):
    a = np.asarray(original, dtype=float)
    b = np.asarray(reconstructed, dtype=float)
    if a.shape != b.shape:
        raise ValueError("images must have the same shape")
    return float(np.mean((a - b) ** 2))


def psnr(original, reconstructed, max_value=255.0):
    """Peak signal-to-noise ratio in dB. Returns inf for identical images."""
    error = mse(original, reconstructed)
    if error == 0:
        return float("inf")
    return float(10 * np.log10(max_value ** 2 / error))
