import scipy

def zigzag(image):
    # CONVERT TO DCT
    dct_matrix = scipy.fftpack.dct(image)

    #Iterate over the matrix values in zig zag

    list
    return list

def inverse_zigzag(list):
    # Group them in zig zag, then apply idct
    
    inverse_dct = scipy.fftpack.idct()