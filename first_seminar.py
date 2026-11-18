import ffmpeg
import scipy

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