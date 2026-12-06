"""Discrete wavelet transform (2D) and sub-band plotting."""
import matplotlib
matplotlib.use("Agg")  # headless: no display needed (Docker)
import matplotlib.pyplot as plt
import pywt


class DiscreteWaveletTransform:
    def __init__(self, block8x8):
        self.block = block8x8
        self.state = 0 #Not encoded

    @staticmethod
    def waveletencoder(input_image, wavelet="db2", save_path="wavelet_subbands.png"):
        """Single-level 2D DWT. Saves the 4 sub-bands as a figure (if save_path)
        and returns the coefficients (LL, (LH, HL, HH))."""
        coeffs2 = pywt.dwt2(input_image, wavelet)
        LL, (LH, HL, HH) = coeffs2

        if save_path:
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
            fig.savefig(save_path, dpi=300, bbox_inches="tight")
            plt.close(fig)

        return coeffs2

    @staticmethod
    def waveletdecoder(cA_, cD_, wavelet="db2"):
        # Must use the same wavelet as the encoder (original used db1 here)
        return pywt.idwt2((cA_, cD_), wavelet)
