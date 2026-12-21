"""8x8 block DCT, quantisation, zig-zag scan and run-length coding (JPEG building blocks)."""
import numpy as np
import scipy.fftpack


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

    @staticmethod
    def runlengthencoder(val_list):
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

    @staticmethod
    def runlengthdecoder(val_list):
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
