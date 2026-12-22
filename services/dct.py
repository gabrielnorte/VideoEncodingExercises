"""8x8 block DCT, quantisation, zig-zag scan and run-length coding (JPEG building blocks)."""
from itertools import groupby

import numpy as np
import scipy.fftpack


def _zigzag_indices():
    for diagonal in range(15):
        first_row = max(0, diagonal - 7)
        last_row = min(diagonal, 7)
        rows = range(last_row, first_row - 1, -1) if diagonal % 2 == 0 else range(first_row, last_row + 1)
        for row in rows:
            yield row, diagonal - row


class DCTTranslator:
    def __init__(self, block8x8, quality):
        self.original = np.asarray(block8x8, dtype=float)
        if self.original.shape != (8, 8):
            raise ValueError("block8x8 must be an 8x8 array")

        self.block = self.original.copy()
        self.state = 0
        quality = max(1, min(int(quality), 100))
        scale = 5000 / quality if quality < 50 else 200 - 2 * quality

        self.Q_base = np.array([
            [16, 11, 10, 16, 24, 40, 51, 61],
            [12, 12, 14, 19, 26, 58, 60, 55],
            [14, 13, 16, 24, 40, 57, 69, 56],
            [14, 17, 22, 29, 51, 87, 80, 62],
            [18, 22, 37, 56, 68, 109, 103, 77],
            [24, 35, 55, 64, 81, 104, 113, 92],
            [49, 64, 78, 87, 103, 121, 120, 101],
            [72, 92, 95, 98, 112, 100, 103, 99],
        ])
        Q = np.floor((self.Q_base * scale + 50) / 100)
        self.Q = np.clip(Q, 1, 255).astype(int)

    def quantize(self):
        self.block = np.round(self.block / self.Q).astype(int)
        return self.block

    def dequantize(self):
        self.block = self.block * self.Q
        return self.block

    def encode(self):
        if self.state == 1:
            return self.block

        dct_block = scipy.fftpack.dct(
            scipy.fftpack.dct(self.block.T-128, norm="ortho").T,
            norm="ortho",
        )
        self.block = dct_block
        self.quantize()

        flat_coefficients = self.zigzag()
        self.block = self.runlengthencoder(flat_coefficients)
        self.state = 1
        return self.block

    def decode(self):
        if self.state == 0:
            return self.block

        flat_coefficients = self.runlengthdecoder(self.block)
        if len(flat_coefficients) != 64:
            raise ValueError("Encoded block must contain 64 coefficients")

        self.block = flat_coefficients
        self.block = np.asarray(self.inverse_zigzag(), dtype=float)
        self.dequantize()
        self.block = scipy.fftpack.idct(
            scipy.fftpack.idct(self.block.T, norm="ortho").T,
            norm="ortho",
        ) + 128
        self.state = 0
        return self.block

    def zigzag(self):
        return [self.block[row, column] for row, column in _zigzag_indices()]

    def inverse_zigzag(self):
        values = list(self.block)
        if len(values) != 64:
            raise ValueError("Zigzag data must contain 64 coefficients")

        matrix = [[0] * 8 for _ in range(8)]
        for value, (row, column) in zip(values, _zigzag_indices()):
            matrix[row][column] = value
        return matrix

    @staticmethod
    def runlengthencoder(val_list):
        output = []
        for value, group in groupby(val_list):
            output.extend((value, sum(1 for _ in group)))
        return output

    @staticmethod
    def runlengthdecoder(val_list):
        output = []
        if len(val_list) % 2:
            raise ValueError("RLE data must contain value/count pairs")

        for value, count in zip(val_list[::2], val_list[1::2]):
            if not isinstance(count, (int, np.integer)) or count < 1:
                raise ValueError("RLE counts must be positive integers")
            output.extend([value] * count)
        return output
