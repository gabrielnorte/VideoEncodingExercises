import ffmpeg
import scipy
import pywt
import matplotlib.pyplot as plt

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
    def __init__(self, block8x8):
        self.block = block8x8
        self.state = 0 #Not encoded

    def encode(self):
        if self.state == 1:
            return
        self.block = scipy.fftpack.dct((self.block))
        self.zigzag(self.block)
        self.state = 1 #encoded

    def decode(self):
        if self.state == 0:
            return
        self.block = self.inverse_zigzag(self.block)
        self.block = scipy.fftpack.idct((self.block))
        self.state = 0

    def zigzag(self):

        # Assuming the image is an 8x8 matrix
        dct_matrix = scipy.fft.dct(self.block)

        values = []
        i = 0
        j = 0
        #Flags for proper traversal
        # Track direction of the diagonal movement (to know when to apply bounds)
        up = True
        while len(values) < 64:
            values.append(dct_matrix[i][j])
            
            if up:
                if j == len(dct_matrix[0])-1: #If at a bound, move down instead of diagonally
                    i += 1
                    up = False
                elif i == 0:
                    j += 1
                    up = False
                else:
                    i -= 1
                    j += 1

            else:
                if i == len(dct_matrix)-1: #If at the bottom of the matrix, set up to True and go up
                    j += 1
                    up = True
                elif j == 0:
                    i += 1
                    up = True
                else: #Move diagonally down (up == False)
                    i += 1
                    j -= 1

            if i >= len(dct_matrix) or j >= len(dct_matrix[0]):
                break

        return values

    def inverse_zigzag(list_):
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
            read_matrix[i][j] = list_[set_values]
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
        output = [] #The size will be the amount of unique elements * 2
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