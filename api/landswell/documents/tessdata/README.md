# What Tesseract knows about four languages

With these files [Tesseract](https://github.com/tesseract-ocr/tesseract) reads scans and photos of
certificates on our own server (`landswell/documents/ocr.py`). They're the small and fast models of
[tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast), version 4.1.0, unchanged and under the
[Apache licence 2.0](LICENSE).

| File | Language | SHA-256 |
| --- | --- | --- |
| `deu.traineddata` | German | `19d219bbb6672c869d20a9636c6816a81eb9a71796cb93ebe0cb1530e2cdb22d` |
| `eng.traineddata` | English | `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2` |
| `fin.traineddata` | Finnish | `61a04cd62b507c3d9ae0e1cda399e6715ebf49dea9df47897c8acdcd3bd3e13c` |
| `swe.traineddata` | Swedish | `f7304988d41f833efebcc2d529df54b1903ecebbc3da1faabd19a0fddd4fe586` |

To take in a newer version, put the files here and run `tests/test_ocr.py`, which reads made-up
certificates in all four languages.
