# Code metrics

Comparison of `main` with the DCT refactor:

| Metric | `main` | Updated |
| --- | ---: | ---: |
| Python code lines (`cloc`) | 3,478 | 3,425 |
| DCT average cyclomatic complexity (`radon cc`) | 4.00 | 2.82 |
| DCT maximum cyclomatic complexity (`radon cc`) | 9 | 5 |
| DCT test coverage | 98% (7 tests) | 96% (11 tests) |

Coverage is for `services/dct.py` when running `tests/test_dct.py`. The added malformed-input checks increase the measured statement count, so overall coverage is lower despite four additional tests.

The full test suite reported 105 passed and 2 failed: the FFmpeg service returned HTTP 400 where a test expected 422, and optional `libvmaf` support was unavailable.

Implementation diff stat (excluding this report):

```text
 services/dct.py   | 136 ++++++++++++------------------------------------------
 tests/test_dct.py |   9 ++++
 2 files changed, 39 insertions(+), 106 deletions(-)
```
