# Third-party software

ShapeSnip's own code is under the MIT license (see LICENSE). It builds on these projects, which keep their own licenses.

| Project | Used for | License |
| --- | --- | --- |
| [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/) | Windows, drawing, screen capture | LGPL-3.0 |
| [OpenCV](https://opencv.org) | Object outlines, shadows | Apache-2.0 |
| [NumPy](https://numpy.org) | Pixel arrays | BSD-3-Clause |
| [ONNX Runtime](https://onnxruntime.ai) | Running the AI model | MIT |
| [certifi](https://github.com/certifi/python-certifi) | Secure model download | MPL-2.0 |
| [PyWinRT](https://github.com/pywinrt/pywinrt) | Windows text recognition | MIT |
| [PyObjC](https://github.com/ronaldoussoren/pyobjc) | macOS text recognition | MIT |
| [quickmachotkey](https://github.com/glyph/QuickMacHotKey) | macOS shortcut | MIT |
| [python-xlib](https://github.com/python-xlib/python-xlib) | Linux shortcut | LGPL-2.1-or-later |
| [Jeepney](https://gitlab.com/takluyver/jeepney) | Capture on Wayland | MIT |

Downloaded or installed separately, never bundled:

| Project | Used for | License |
| --- | --- | --- |
| [MobileSAM](https://github.com/ChaoningZhang/MobileSAM) encoder and [Segment Anything](https://github.com/facebookresearch/segment-anything) decoder | One-click smart select | Apache-2.0 |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) | Text recognition | Apache-2.0 |
