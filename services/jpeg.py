"""Grayscale JPEG-like codec: image -> 8x8 blocks -> DCTTranslator per block."""
import numpy as np
from PIL import Image

from .dct import DCTTranslator


class JPEG:
    def __init__(self, file_path, quality):
        self.file_path = file_path
        self.quality = quality

        grayscale = Image.open(file_path).convert("L")
        self.image = np.asarray(grayscale, dtype=float)

        height, width = self.image.shape
        padded_height = ((height + 7) // 8) * 8
        padded_width = ((width + 7) // 8) * 8

        self.padded_image = np.zeros((padded_height, padded_width), dtype=float)
        self.padded_image[:height, :width] = self.image

        self.rows = padded_height // 8
        self.cols = padded_width // 8
        self.blocks = np.empty((self.rows, self.cols, 8, 8), dtype=float)
        self.translators = None

    def create_blocks(self):
        self.translators = np.empty((self.rows, self.cols), dtype=object)

        for row in range(self.rows):
            for col in range(self.cols):
                y = row * 8
                x = col * 8
                block = self.padded_image[y:y + 8, x:x + 8].copy()

                self.blocks[row, col] = block
                self.translators[row, col] = DCTTranslator(block, self.quality)

    def encode(self):
        if self.translators is None:
            self.create_blocks()

        self.encoded_blocks = np.empty((self.rows, self.cols), dtype=object)

        for row in range(self.rows):
            for col in range(self.cols):
                encoded = self.translators[row, col].encode()
                self.encoded_blocks[row, col] = encoded

    def decode(self):
        if self.translators is None:
            raise RuntimeError("Call create_blocks() or encode() before decode()")

        reconstructed = np.zeros_like(self.padded_image, dtype=float)

        for row in range(self.rows):
            for col in range(self.cols):
                block = self.translators[row, col].decode()
                y = row * 8
                x = col * 8

                reconstructed[y:y + 8, x:x + 8] = block
                self.blocks[row, col] = block

        height, width = self.image.shape
        return np.clip(reconstructed[:height, :width], 0, 255).astype(np.uint8)

    def encoded_block_bits(self, encoded):
        bits = 0

        for i in range(0, len(encoded), 2):
            value = int(encoded[i])
            count = int(encoded[i + 1])

            value_bits = max(1, abs(value).bit_length())
            count_bits = max(1, count.bit_length())
            bits += value_bits + count_bits

        return bits

    def encoded_image_bits(self):
        total = 0

        for row in range(self.rows):
            for col in range(self.cols):
                encoded = self.encoded_blocks[row, col]
                total += self.encoded_block_bits(encoded)

        return total
