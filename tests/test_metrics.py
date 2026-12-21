import math

import numpy as np

from services.metrics import mse, psnr


def test_identical_images_have_infinite_psnr():
    a = np.arange(16).reshape(4, 4)
    assert mse(a, a) == 0
    assert math.isinf(psnr(a, a))


def test_psnr_known_value():
    a = np.zeros((4, 4))
    b = np.ones((4, 4))  # MSE = 1  ->  10*log10(255^2) = 48.13 dB
    assert round(psnr(a, b), 2) == 48.13
