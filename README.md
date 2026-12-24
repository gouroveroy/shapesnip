# ShapeSnip

Take a screenshot of any shape: a circle, a star, a freehand outline, or a single object on the screen. The area around the shape stays transparent.

![ShapeSnip selecting a balloon and the sun from a picture with two clicks](docs/screenshot.png)

- **Any shape.** Rectangle, ellipse, polygon, freehand, and ten ready-made shapes such as a heart or a speech bubble.
- **Several at once.** Add shapes together, or cut one out of another.
- **Smart select.** Drag a box around an object and ShapeSnip finds its edge. With the optional AI model, one click is enough.
- **Copy text.** Read the text inside the shape and copy it.
- **Pin.** Keep a snip floating above your other windows.
- **History.** Find old snips by the text in them.

Everything runs on your computer. ShapeSnip goes online only if you choose to download the AI model.

## Download

Get the file for your system from the [latest release](../../releases/latest).

**Windows 10 or 11:** unzip `ShapeSnip-Windows.zip` and run `ShapeSnip.exe`. The app is not signed, so Windows may show a blue warning. Choose **More info**, then **Run anyway**.

**macOS 14 or later, Apple silicon:** unzip `ShapeSnip-macOS-AppleSilicon.zip` and move ShapeSnip to Applications. The app is not signed, so the first start is blocked. Open **System Settings → Privacy & Security** and choose **Open Anyway**. Then allow ShapeSnip under **Screen & System Audio Recording** and start it again. You may have to repeat this after an update.

**Linux:** unpack `ShapeSnip-Linux.tar.gz` and run `ShapeSnip/ShapeSnip`. It is built on Ubuntu 24.04, so older systems should [run it from source](#run-from-source).

## Use

Press **Ctrl+Alt+S** (**⌘⌥S** on a Mac), or click the ShapeSnip icon in the tray or menu bar. The screen freezes. Draw a shape, then choose what to do with it.

| Key | What it does |
| --- | --- |
| `1` to `6` | Rectangle, ellipse, polygon, freehand, shapes, smart select |
| `Shift` + draw | Add another shape |
| `Ctrl` + draw (`Option` on a Mac) | Cut a shape out |
| `Shift` while dragging | Equal width and height |
| Arrow keys | Move the selection, faster with `Shift` |
| `Backspace` | Undo the last shape or corner |
| `Enter` or double-click | Copy the image |
| `Ctrl+S`, `Ctrl+Shift+S` | Save, or choose where to save |
| `T` | Copy the text |
| `P` | Pin to the screen |
| `Esc` or right-click | Go back, then cancel |

On a Mac, use `⌘` where the table says `Ctrl+`.

Drag a pinned snip to move it, scroll to zoom, and double-click to close it. The shortcut, save folder, outline and history options are in **Settings**.

Some apps, Paint among them, do not support transparency and fill the area around the shape with a solid colour.

### Reading text

Windows and macOS use the text recognition built into the system. For a language your system cannot read, and always on Linux, install [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) with the languages you need. On Ubuntu, that is `sudo apt install tesseract-ocr`. Then enter the language codes in Settings, for example `eng+fra` for English and French.

### Smart select

Without the AI model, drag a box around an object. For one-click selection, open **Settings → Smart select** and download the model (37 MB). The first click on a new screenshot takes a second or two, and later clicks are quick.

### Linux on Wayland

Wayland does not let apps set their own shortcuts. In your desktop's keyboard settings, add a custom shortcut that runs `ShapeSnip --capture` with the full path to the program.

## Run from source

You need Python 3.11 or later.

```bash
git clone <this repository's address>
cd shapesnip
python -m venv .venv
source .venv/bin/activate      # on Windows: .venv\Scripts\activate
pip install .
shapesnip
```

On Ubuntu and Debian, first run `sudo apt install libxcb-cursor0`.

## Publish a release

GitHub builds the apps, so you do not need a Mac, a Windows PC and a Linux machine.

1. Change `__version__` in `shapesnip/__init__.py` and add a matching section to `CHANGELOG.md`.
2. Open **Actions → Release → Run workflow**.
3. When it finishes, the files are on the Releases page.

Each app is started and checked before it is published. If one system fails, the others are still released.

## Develop

```bash
pip install -e ".[dev]"
pytest
ruff check . && ruff format .
```

| Path | Contents |
| --- | --- |
| `shapesnip/app.py` | Tray icon, start-up, and what happens to a finished selection |
| `shapesnip/capture.py` | Taking the picture of each monitor |
| `shapesnip/ui/overlay.py` | The full-screen window you draw on |
| `shapesnip/tools/` | One file per drawing tool |
| `shapesnip/stencils.py` | The ready-made shapes. Add your own here |
| `shapesnip/selection.py`, `mask.py` | Combining shapes and cutting out the image |
| `shapesnip/smart/` | Smart select, with OpenCV or the AI model |
| `shapesnip/ocr/` | Text recognition for each system |
| `packaging/` | The PyInstaller recipe |

## Your data

Snips in history, their text and the settings stay in your user folder. You can turn history off or delete snips at any time. To keep everything in one folder of your choice, set the environment variable `SHAPESNIP_HOME`.

## License

[MIT](LICENSE). The libraries it uses are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
