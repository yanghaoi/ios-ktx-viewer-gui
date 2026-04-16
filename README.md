# iOS KTX Viewer GUI

A lightweight Windows GUI tool for previewing iOS-created KTX/AAPL texture files and converting them to PNG in memory.

---

## ✨ Features

* 🖱 Drag and drop file support
* 🖼 Auto-detect normal image files (PNG/JPG/GIF/BMP/WebP/TIFF/ICO) and display directly
* 📦 Support iOS KTX / AAPL texture format
* 🔄 Convert ASTC (4x4) texture → PNG in memory
* 👀 Instant preview inside GUI
* 💾 Save preview as PNG
* 🎯 Centered image display

---

## 🖥 Screenshot

![screenshot](assets/screenshot.png)

---

## 🚀 Usage

### Run with Python (recommended)

```bash
py -3.8 gui.py
```

> ⚠️ Recommended Python version: **3.8**
>
> Due to compatibility issues with `astc_decomp`, Python 3.11 may not work properly.

---

### Build EXE

```bash
py -3.8 -m PyInstaller -F -w gui.py --additional-hooks-dir=.
```

Output:

```text
dist/gui.exe
```

---

## 📦 Dependencies

```text
pillow
pyliblzfse
astc_decomp
tkinterdnd2
```

Install:

```bash
py -3.8 -m pip install -r requirements.txt
```

---

## ⚠️ Notes

* Only supports **ASTC 4x4 KTX (iOS default)**
* Other KTX formats may not work
* ASTC decoding depends on `astc_decomp`
* Python 3.11 may fail to install `astc_decomp`

---

## 🙏 Credits

This project is based on and inspired by:

* **Yogesh Khatri**
* Repository: https://github.com/ydkhatri/MacForensics
* Original script: `IOS_KTX_TO_PNG/ios_ktx2png.py`

The original script is licensed under the **MIT License**.

---

## 🔧 Modifications

Compared to the original script:

* Added full Tkinter GUI
* Added drag-and-drop support
* Added real-time image preview
* Added normal image file detection (by file header)
* Added in-memory conversion (no temp file needed)
* Added centered image rendering
* Added PNG export functionality
* Improved usability for Windows users

---

## 📜 License

This project is licensed under the MIT License.

Original copyright:

Copyright (c) Yogesh Khatri 2020

See LICENSE for details.
