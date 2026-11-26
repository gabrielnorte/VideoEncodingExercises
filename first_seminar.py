import ffmpeg
import scipy
import pywt
import matplotlib.pyplot as plt
import  numpy as np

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
            scipy.fftpack.dct(self.block.T, norm="ortho").T,
            norm="ortho",
        )
        self.block = dct_block
        self.quantize()
        self.block = self.zigzag()
        self.state = 1
        return self.block

    def decode(self):
        if self.state == 0:
            return self.block

        self.block = np.asarray(self.inverse_zigzag(), dtype=float)
        self.dequantize()
        self.block = scipy.fftpack.idct(
            scipy.fftpack.idct(self.block.T, norm="ortho").T,
            norm="ortho",
        )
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

    def runlengthencoder(val_list):
        output = [] #The size willinput be the amount of unique elements * 2
        i = 0
        while (i in range(len(val_list))):
            j = i
            counter = 0
            #print("i", i)
            while (j in range(len(val_list)) and val_list[i] == val_list[j]): #Second loop to check if next values are the same as the reference value val[i]
                j+=1
                counter+=1
                print(j)
                print("count", counter)
            output.append(val_list[i]) #First store value
            output.append(counter) # Then store repetitions
            i = j
        return output

    def runlengthdecoder(val_list):
        output = []
        i = 0
        while i in range(len(val_list)):
            #First get amount
            amount = val_list[i+1]
            print(amount)
            #Value to repeat
            num = val_list[i]
            print(num)
            for j in range(amount):
                output.append(num) #Appends num amount times
            i += 2
        return output



class DiscreteWaveletTransform:
    def __init__(self, block8x8):
        self.block = block8x8
        self.state = 0 #Not encoded

    def waveletencoder(input_image):
        coeffs2 = pywt.dwt2(input_image, "db2")
        LL, (LH, HL, HH) = coeffs2

        # Representar les quatre subbandes
        titles = [
            "LL (Aproximació)",
            "LH (Detall horitzontal)",
            "HL (Detall vertical)",
            "HH (Detall diagonal)",
        ]

        fig, axes = plt.subplots(1, 4, figsize=(12, 3))
        for ax, subband, title in zip(axes, [LL, LH, HL, HH], titles):
            ax.imshow(subband, interpolation="nearest", cmap=plt.cm.gray)
            ax.set_title(title, fontsize=10)
            ax.set_xticks([])
            ax.set_yticks([])

        fig.tight_layout()

        # Desar la figura en un fitxer
        fig.savefig("wavelet_subbands.png", dpi=300, bbox_inches="tight")
        plt.close(fig)

    def waveletdecoder(cA_, cD_):
        return pywt.idwt2(cA_, cD_, "db1")