This project is about MPEG-4. We are taking mp4 apart, and doing several exercises are different building blocks of mp4 compression. 
The blocks include:
1. Resolution changing
2. chroma subsampling
3. Extracting relevant information of the video (eg. codec, profile/level, bitrate, fps, pix_fmt and duration)
4. BBB container
5. track counter (with type and codec)
6. Macroblocks and motion vectors
7. YUV histograms
8. GOP explorer

To do all of this we have the following resources at our disposal:
The FFMPEG command line tool, that use ibavcodec, libavformat, libavfilter, libswscale...
What is already done in the repository, which is a homemade jpeg, with the following code:

import ffmpeg
import scipy
import pywt
import matplotlib.pyplot as plt
import  numpy as np
from PIL import Image

class ColorTranslator:
    def __init__(self, img_path, width, height, format="rawvideo", img_color="rgb24"):
        self.img_path = str(img_path)
        self.img_color = img_color
        self.format = format
        self.width = width
        self.height = height

    def rgb_to_yuv(self, output_path):
        output_path = str(output_path)
        (
            ffmpeg
            .input(self.img_path)
            .output(output_path, pix_fmt="yuv444p", frames=1, f=self.format)
            .overwrite_output()
            .run()
        )
        self.img_path = output_path
        self.img_color = "yuv444p"

    def yuv_to_rgb(self, output_path):
        output_path = str(output_path)
        size = f"{self.width}x{self.height}"
        (
            ffmpeg
            .input(self.img_path, pix_fmt="yuv444p", s=size, format=self.format)
            .output(output_path, pix_fmt="rgb24", frames=1, f=self.format)
            .overwrite_output()
            .run()
        )

        self.img_path = output_path
        self.img_color = "rgb24"

    def resize(self, output_path, new_width, new_height):
        output_path = str(output_path)
        size = f"{new_width}x{new_height}"
        (
            ffmpeg
            .input(self.img_path, pix_fmt=self.img_color, s=size, format=self.format)
            .filter("scale", new_width, new_height)
            .output(output_path, pix_fmt=self.img_color, frames=1, f=self.format)
            .overwrite_output()
            .run()
        )
        self.img_path = output_path
        self.width = new_width
        self.height = new_height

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

        values = []
        i = 0
        j = 0
        #Flags for proper traversal
        # Track direction of the diagonal movement (to know when to apply bounds)
        up = True
        while len(values) < 64:
            values.append(self.block[i][j])
            
            if up:
                if j == len(self.block[0])-1: #If at a bound, move down instead of diagonally
                    i += 1
                    up = False
                elif i == 0:
                    j += 1
                    up = False
                else:
                    i -= 1
                    j += 1

            else:
                if i == len(self.block)-1: #If at the bottom of the matrix, set up to True and go up
                    j += 1
                    up = True
                elif j == 0:
                    i += 1
                    up = True
                else: #Move diagonally down (up == False)
                    i += 1
                    j -= 1

            if i >= len(self.block) or j >= len(self.block[0]):
                break

        return values

    def inverse_zigzag(self):
        # Traverse in zig zag and put them linearly
        read_matrix =  [[0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0],
                        [0, 0, 0, 0, 0, 0, 0, 0]]
        
        # Linear indices for traversal 
        i = 0
        j = 0
        #Flags for proper traversal
        # Track direction of the diagonal movement (to know when to apply bounds)

        set_values = 0 #Counts how many matrix values have already been set

        up = True
        while set_values < 64:
            read_matrix[i][j] = self.block[set_values]
            if up:
                if j == len(read_matrix[0])-1: #If at a bound, move down instead of diagonally
                    i += 1
                    up = False
                elif i == 0:
                    j += 1
                    up = False
                else:
                    i -= 1
                    j += 1

            else:
                if i == len(read_matrix)-1: #If at the bottom of the matrix, set up to True and go up
                    j += 1
                    up = True
                elif j == 0:
                    i += 1
                    up = True
                else: #Move diagonally down (up == False)
                    i += 1
                    j -= 1

            set_values+=1

            if i >= len(read_matrix) or j >= len(read_matrix[0]):
                break

        return read_matrix #Contains the ordered list of the dct coefficients

    def runlengthencoder(self, val_list):
        output = [] #The size will input be the amount of unique elements * 2
        i = 0
        while (i in range(len(val_list))):
            j = i
            counter = 0
            #print("i", i)
            while (j in range(len(val_list)) and val_list[i] == val_list[j]): #Second loop to check if next values are the same as the reference value val[i]
                j+=1
                counter+=1
            output.append(val_list[i]) #First store value
            output.append(counter) # Then store repetitions
            i = j
        return output

    def runlengthdecoder(self, val_list):
        output = []
        i = 0
        while i in range(len(val_list)):
            #First get amount
            amount = val_list[i+1]
            #Value to repeat
            num = val_list[i]
            for j in range(amount):
                output.append(num) #Appends num amount times
            i += 2
        return output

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


class DiscreteWaveletTransform:
    def __init__(self, wavelet="db2"):
        self.wavelet = wavelet

    def encode(self, image):
        return pywt.dwt2(image, self.wavelet)        # (LL, (LH, HL, HH))

    def decode(self, coeffs):
        return pywt.idwt2(coeffs, self.wavelet)

    def plot(self, coeffs, path="wavelet_subbands.png"):
        LL, (LH, HL, HH) = coeffs
        titles = ["LL (Aproximació)", "LH (Detall horitzontal)",
                  "HL (Detall vertical)", "HH (Detall diagonal)"]
        fig, axes = plt.subplots(1, 4, figsize=(12, 3))
        for ax, sb, t in zip(axes, [LL, LH, HL, HH], titles):
            ax.imshow(sb, interpolation="nearest", cmap=plt.cm.gray)
            ax.set_title(t, fontsize=10)
            ax.set_xticks([]); ax.set_yticks([])
        fig.tight_layout()
        fig.savefig(path, dpi=300, bbox_inches="tight")
        plt.close(fig)

This code is from first_seminar.py

The following libraries are already part of the library:
    contourpy==1.4.0
    cycler==0.12.1
    ffmpeg-python==0.2.0
    fonttools==4.69.0
    future==1.0.0
    ImageIO==2.38.2
    kiwisolver==1.5.1
    lazy-loader==0.6
    matplotlib==3.11.2
    networkx==3.7
    numpy==2.5.5
    packaging==26.4
    pillow==13.0.0
    pyparsing==3.3.3
    python-dateutil==4.0.0
    PyWavelets==1.10.0
    scikit-image==0.26.0
    scipy==1.18.1
    tifffile==2026.11.26
    tzdata==2026.6

The repo is organized in this way:
.
./.DS_Store
./AI_CONTEXT.md
./second_seminar.py
./__pycache__
./__pycache__/first_seminar.cpython-312.pyc
./__pycache__/main.cpython-313.pyc
./__pycache__/first_seminar.cpython-313.pyc
./__pycache__/DCT_process.cpython-313.pyc
./__pycache__/Exercise5Functions.cpython-313.pyc
./.gitignore
./first_seminar.py
./.venv
./.venv/bin
./.venv/include
./.venv/pyvenv.cfg
./.venv/.gitignore
./.venv/lib
./.venv/share
./.git
./.git/ORIG_HEAD
./.git/config
./.git/objects
./.git/HEAD
./.git/info
./.git/logs
./.git/description
./.git/hooks
./.git/refs
./.git/index
./.git/packed-refs
./.git/COMMIT_EDITMSG
./.git/FETCH_HEAD
./main.py
./outputs
./outputs/sem1
./outputs/sem2
./.idea
./.idea/copilotDiffState.xml
./.idea/inspectionProfiles
./.idea/VideoEncodingExercises.iml
./.idea/vcs.xml
./.idea/.gitignore
./.idea/workspace.xml
./.idea/modules.xml
./.idea/misc.xml
./media
./media/square.png

Where the most important folders are the media folders, as the media inputs are supplied there, the /output/sem2 folder, where the outputs should go to.
All code will be done in second_seminar.py
Most of the compression will be done with the BigBuckBunny_1080p_stereo.avi
The compression of our system is to be tested with BigBuckBunny_320x180.mp4, since it is more compressed

It is important to keep in mind that all the classes or functions created will be used together. 