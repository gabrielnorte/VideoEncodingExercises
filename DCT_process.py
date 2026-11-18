class DCT_process:

    def zigzag(self, image):

        # Assuming the image is an 8x8 matrix
        dct_matrix = image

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

    def in

def main():

    test = DCT_process()

    test_matrix = [
        [1, 2, 3, 4, 5, 6, 7, 8],
        [9, 10, 11, 12, 13, 14, 15, 16],
        [17, 18, 19, 20, 21, 22, 23, 24],
        [25, 26, 27, 28, 29, 30, 31, 32],
        [33, 34, 35, 36, 37, 38, 39, 40],
        [41, 42, 43, 44, 45, 46, 47, 48],
        [49, 50, 51, 52, 53, 54, 55, 56],
        [57, 58, 59, 60, 61, 62, 63, 64]
    ]

    print(test.zigzag(test_matrix))


main()