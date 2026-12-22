import numpy as np
import pytest

from services import DCTTranslator


def test_rle_roundtrip_from_seminar_example():
    data = [3, 3, 3, 2, 2, 2, 2, 1, 1]
    encoded = DCTTranslator.runlengthencoder(data)  # callable on the class
    assert encoded == [3, 3, 2, 4, 1, 2]
    assert DCTTranslator.runlengthdecoder(encoded) == data


def test_rle_single_value_and_empty():
    assert DCTTranslator.runlengthencoder([7]) == [7, 1]
    assert DCTTranslator.runlengthencoder([]) == []


@pytest.mark.parametrize("data", [[1], [1, 0], [1, -1], [1, 1.5]])
def test_rle_decoder_rejects_malformed_pairs(data):
    with pytest.raises(ValueError):
        DCTTranslator.runlengthdecoder(data)


def test_zigzag_order_and_inverse(block):
    t = DCTTranslator(np.arange(64).reshape(8, 8), quality=50)
    flat = t.zigzag()
    assert flat[:6] == [0, 1, 8, 16, 9, 2]  # classic JPEG zig-zag start
    assert len(flat) == 64 and sorted(flat) == list(range(64))

    t.block = flat
    assert np.array_equal(np.asarray(t.inverse_zigzag()), np.arange(64).reshape(8, 8))
    t.block = flat[:-1]
    with pytest.raises(ValueError):
        t.inverse_zigzag()


def test_invalid_block_shape_raises():
    with pytest.raises(ValueError):
        DCTTranslator(np.zeros((4, 4)), quality=50)


def test_quantization_matrix_depends_on_quality():
    low = DCTTranslator(np.zeros((8, 8)), quality=10).Q
    high = DCTTranslator(np.zeros((8, 8)), quality=90).Q
    assert (low >= high).all() and low.sum() > high.sum()
    assert high.min() >= 1 and low.max() <= 255


def test_encode_decode_roundtrip_high_quality(block):
    t = DCTTranslator(block, quality=100)
    encoded = t.encode()
    assert t.state == 1 and len(encoded) % 2 == 0
    decoded = t.decode()
    assert t.state == 0
    assert np.abs(decoded - block).max() <= 4


def test_lower_quality_means_fewer_runs_and_more_error(block):
    def run(q):
        t = DCTTranslator(block, quality=q)
        enc = list(t.encode())
        return len(enc), np.abs(t.decode() - block).max()

    runs_hi, err_hi = run(95)
    runs_lo, err_lo = run(10)
    assert runs_lo <= runs_hi
    assert err_lo >= err_hi
