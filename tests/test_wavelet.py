import numpy as np

from services import DiscreteWaveletTransform as DWT


def test_encoder_saves_figure_and_returns_subbands(tmp_path):
    img = np.random.default_rng(3).random((32, 32))
    out = tmp_path / "bands.png"
    LL, (LH, HL, HH) = DWT.waveletencoder(img, save_path=str(out))
    assert out.exists() and out.stat().st_size > 0
    assert LL.shape == LH.shape == HL.shape == HH.shape


def test_perfect_reconstruction():
    img = np.random.default_rng(4).random((32, 32))
    cA, details = DWT.waveletencoder(img, save_path=None)
    rec = DWT.waveletdecoder(cA, details)
    assert np.allclose(rec[:32, :32], img)
