"""Reusable 2-D DWT codec with visualizable LL/LH/HL/HH subbands."""
from dataclasses import dataclass
import numpy as np
from .wavelet import DiscreteWaveletTransform

@dataclass
class DWTResult:
    approximation: np.ndarray
    details: tuple
    reconstructed: np.ndarray

class DWTCodec:
    def __init__(self, wavelet: str = "db2"):
        self.wavelet = wavelet

    def encode(self, image: np.ndarray):
        arr = np.asarray(image, dtype=np.float32)
        if arr.ndim != 2:
            raise ValueError("DWTCodec expects a 2-D grayscale image")
        return DiscreteWaveletTransform.waveletencoder(arr, wavelet=self.wavelet, save_path=None)

    def decode(self, coefficients):
        return DiscreteWaveletTransform.waveletdecoder(coefficients[0], coefficients[1], wavelet=self.wavelet)

    def round_trip(self, image: np.ndarray) -> DWTResult:
        ll, (lh, hl, hh) = self.encode(image)
        reconstructed = self.decode((ll, (lh, hl, hh)))
        h, w = np.asarray(image).shape
        return DWTResult(ll, (lh, hl, hh), np.clip(reconstructed[:h, :w], 0, 255))
