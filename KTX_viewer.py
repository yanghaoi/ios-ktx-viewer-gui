#! python3.8
# -*- coding: utf-8 -*-

# 第一行 shebang 会让 py.exe 优先选 3.8

import io
import os
import struct
import tkinter as tk
from tkinter import filedialog, messagebox

import sys
import os
from tkinter import messagebox

if sys.version_info >= (3, 11):
    messagebox.showwarning(
        "版本提示",
        "当前工具依赖 astc_decomp，Python 3.11 下该扩展可能无法安装，建议使用 Python 3.8。"
    )

print("sys.executable =", sys.executable)
print("sys.version =", sys.version)
print("cwd =", os.getcwd())

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except Exception:
    HAS_DND = False

import astc_decomp  # noqa: F401
import liblzfse
from PIL import Image, ImageTk, UnidentifiedImageError

APP_TITLE = "KTX / Image Viewer"
VERSION = "1.1"

# Pillow 新旧版本兼容
try:
    RESAMPLE_LANCZOS = Image.Resampling.LANCZOS
except AttributeError:
    RESAMPLE_LANCZOS = Image.LANCZOS


class KTXReader:
    def __init__(self):
        self.identifier = b""
        self.endianness = b""
        self.glType = 0
        self.glTypeSize = 0
        self.glFormat = 0
        self.glInternalFormat = 0
        self.glBaseInternalFormat = 0
        self.pixelWidth = 0
        self.pixelHeight = 0
        self.pixelDepth = 0
        self.numberOfArrayElements = 0
        self.numberOfFaces = 0
        self.numberOfMipmapLevels = 0
        self.bytesOfKeyValueData = 0

        self.error_message = ""
        self.is_aapl_file = False
        self.aapl_data_pos = 0
        self.aapl_data_size = 0
        self.aapl_is_compressed = False

    def validate_header(self, f):
        self.error_message = ""
        self.is_aapl_file = False
        self.aapl_data_pos = 0
        self.aapl_data_size = 0
        self.aapl_is_compressed = False

        f.seek(0)
        header = f.read(0x40)
        if len(header) < 0x40:
            self.error_message = "文件太小，无法读取完整头部"
            return False

        self.identifier = header[0:12]
        self.endianness = header[12:16]

        if self.endianness == bytes.fromhex("01020304"):
            endianness = "<"
        else:
            endianness = ">"

        # 标准 KTX 1.1
        if self.identifier[0:7] == b"\xabKTX 11":
            (
                self.glType,
                self.glTypeSize,
                self.glFormat,
                self.glInternalFormat,
                self.glBaseInternalFormat,
                self.pixelWidth,
                self.pixelHeight,
                self.pixelDepth,
                self.numberOfArrayElements,
                self.numberOfFaces,
                self.numberOfMipmapLevels,
                self.bytesOfKeyValueData,
            ) = struct.unpack(endianness + "12I", header[16:64])
            return True

        # 其他 KTX 版本
        elif self.identifier[0:4] == b"\xabKTX":
            self.error_message = "未知 KTX 版本"
            return False

        # iOS AAPL 容器
        elif self.identifier[0:8] == b"AAPL\x0D\x0A\x1A\x0A":
            self.is_aapl_file = True
            return self.parse_aapl_file(f)

        else:
            self.error_message = "不是 KTX / AAPL 文件"
            return False

    def parse_aapl_file(self, f):
        ret = False
        next_header_pos = 8
        f.seek(next_header_pos)
        data = f.read(8)

        while data and len(data) == 8:
            item_size = struct.unpack("<I", data[0:4])[0]
            item_identifier = data[4:8]

            if item_identifier == b"HEAD":
                item_data = f.read(item_size)
                if len(item_data) < 44:
                    self.error_message = "AAPL HEAD 数据不完整"
                    return False

                (
                    _,
                    _,
                    _,
                    _,
                    self.glInternalFormat,
                    self.glBaseInternalFormat,
                    self.pixelWidth,
                    self.pixelHeight,
                    self.pixelDepth,
                    self.numberOfArrayElements,
                    self.numberOfFaces,
                ) = struct.unpack("<11I", item_data[0:44])
                ret = True

            elif item_identifier == b"LZFS":
                self.aapl_data_pos = f.tell() + 4
                self.aapl_data_size = item_size - 4
                self.aapl_is_compressed = True

            elif item_identifier == b"astc":
                self.aapl_data_pos = f.tell() + 4
                self.aapl_data_size = item_size - 4

            next_header_pos += 8 + item_size
            f.seek(next_header_pos)
            data = f.read(8)

        if not ret:
            self.error_message = "AAPL 文件中未找到 HEAD 头"
        return ret

    def get_uncompressed_texture_data(self, f):
        # 仅支持 ASTC 4x4
        if self.glInternalFormat != 0x93B0:
            raise ValueError(
                f"不支持的纹理格式 glInternalFormat=0x{self.glInternalFormat:X}，当前仅支持 ASTC 4x4 (0x93B0)"
            )

        if self.is_aapl_file:
            f.seek(self.aapl_data_pos)
            data = f.read(self.aapl_data_size)
            if self.aapl_is_compressed:
                return liblzfse.decompress(data)
            return data

        f.seek(0x40)
        k_v_data = f.read(self.bytesOfKeyValueData)
        compressed = b"Compression_APPLE" in k_v_data

        f.seek(0x40 + self.bytesOfKeyValueData)
        data = f.read()

        if compressed:
            if data[12:15] == b"bvx":
                return liblzfse.decompress(data[12:])
            else:
                raise ValueError("检测到压缩数据，但不是支持的 lzfse 格式")
        else:
            if len(data) < 4:
                raise ValueError("纹理数据不完整")
            return data[4:]  # 去掉 imageSize

    def convert_to_pil_image(self, f):
        if not self.validate_header(f):
            raise ValueError(self.error_message or "KTX 校验失败")

        data = self.get_uncompressed_texture_data(f)

        img = Image.frombytes(
            "RGBA",
            (self.pixelWidth, self.pixelHeight),
            data,
            "astc",
            (4, 4, False),
        )
        return img


class SmartImageLoader:
    MAGIC_PNG = b"\x89PNG\r\n\x1a\n"
    MAGIC_JPG = b"\xff\xd8\xff"
    MAGIC_GIF87 = b"GIF87a"
    MAGIC_GIF89 = b"GIF89a"
    MAGIC_BMP = b"BM"
    MAGIC_WEBP_RIFF = b"RIFF"
    MAGIC_WEBP_WEBP = b"WEBP"
    MAGIC_TIFF_1 = b"II*\x00"
    MAGIC_TIFF_2 = b"MM\x00*"
    MAGIC_ICO = b"\x00\x00\x01\x00"

    MAGIC_KTX = b"\xabKTX 11\xbb\r\n\x1a\n"
    MAGIC_AAPL = b"AAPL\x0D\x0A\x1A\x0A"

    @staticmethod
    def detect_file_type(path):
        with open(path, "rb") as f:
            header = f.read(32)

        if header.startswith(SmartImageLoader.MAGIC_PNG):
            return "png"
        if header.startswith(SmartImageLoader.MAGIC_JPG):
            return "jpeg"
        if header.startswith(SmartImageLoader.MAGIC_GIF87) or header.startswith(SmartImageLoader.MAGIC_GIF89):
            return "gif"
        if header.startswith(SmartImageLoader.MAGIC_BMP):
            return "bmp"
        if header.startswith(SmartImageLoader.MAGIC_TIFF_1) or header.startswith(SmartImageLoader.MAGIC_TIFF_2):
            return "tiff"
        if header.startswith(SmartImageLoader.MAGIC_ICO):
            return "ico"
        if header.startswith(SmartImageLoader.MAGIC_WEBP_RIFF) and header[8:12] == SmartImageLoader.MAGIC_WEBP_WEBP:
            return "webp"
        if header.startswith(SmartImageLoader.MAGIC_KTX):
            return "ktx"
        if header.startswith(SmartImageLoader.MAGIC_AAPL):
            return "aapl"

        return "unknown"

    @staticmethod
    def load_image(path):
        file_type = SmartImageLoader.detect_file_type(path)

        if file_type in ("png", "jpeg", "gif", "bmp", "webp", "tiff", "ico"):
            with Image.open(path) as img:
                return img.copy(), file_type, False

        elif file_type in ("ktx", "aapl"):
            with open(path, "rb") as f:
                reader = KTXReader()
                img = reader.convert_to_pil_image(f)
                return img, file_type, True

        else:
            # 再尝试让 Pillow 自己识别一次，防止有些图片格式没列到 magic
            try:
                with Image.open(path) as img:
                    return img.copy(), "generic_image", False
            except UnidentifiedImageError:
                raise ValueError("无法识别文件头，不是支持的图片或 KTX 文件")


class ImageViewerApp:
    def __init__(self, root):
        self.root = root
        self.root.title(f"{APP_TITLE} v{VERSION}")
        self.root.geometry("1080x780")
        self.root.minsize(900, 650)

        self.current_image = None
        self.current_preview = None
        self.current_tk_image = None
        self.current_file_path = None
        self.current_file_type = None
        self.current_converted = False

        self.build_ui()

    def build_ui(self):
        top = tk.Frame(self.root)
        top.pack(fill="x", padx=10, pady=10)

        tk.Button(top, text="选择文件", width=16, command=self.open_file).pack(side="left")
        tk.Button(top, text="保存为 PNG", width=16, command=self.save_as_png).pack(side="left", padx=8)
        tk.Button(top, text="清空", width=12, command=self.clear_view).pack(side="left")

        self.info_label = tk.Label(
            self.root,
            text="拖入文件，或点击“选择文件”。支持普通图片与 iOS KTX/AAPL 文件。",
            anchor="w",
            justify="left",
            fg="#333333",
        )
        self.info_label.pack(fill="x", padx=10, pady=(0, 8))

        self.drop_area = tk.Label(
            self.root,
            text="把文件拖到这里",
            relief="groove",
            bd=2,
            height=5,
            font=("Arial", 13),
        )
        self.drop_area.pack(fill="x", padx=10, pady=(0, 10))

        if HAS_DND:
            self.drop_area.drop_target_register(DND_FILES)
            self.drop_area.dnd_bind("<<Drop>>", self.on_drop)
            self.drop_area.configure(text="把文件拖到这里（已启用拖拽）")
        else:
            self.drop_area.configure(text="未启用拖拽，请安装 tkinterdnd2；也可以直接点“选择文件”")

        container = tk.Frame(self.root, relief="sunken", bd=1)
        container.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.canvas = tk.Canvas(container, bg="#f3f3f3")
        self.v_scroll = tk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.h_scroll = tk.Scrollbar(container, orient="horizontal", command=self.canvas.xview)

        self.canvas.configure(
            yscrollcommand=self.v_scroll.set,
            xscrollcommand=self.h_scroll.set
        )

        self.v_scroll.pack(side="right", fill="y")
        self.h_scroll.pack(side="bottom", fill="x")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.canvas.bind("<Configure>", self.on_canvas_resize)

        self.status_var = tk.StringVar(value="就绪")
        status_bar = tk.Label(self.root, textvariable=self.status_var, anchor="w", relief="sunken", bd=1)
        status_bar.pack(fill="x", side="bottom")

    def set_status(self, text):
        self.status_var.set(text)

    def clear_view(self):
        self.canvas.delete("all")
        self.current_image = None
        self.current_preview = None
        self.current_tk_image = None
        self.current_file_path = None
        self.current_file_type = None
        self.current_converted = False
        self.info_label.config(text="拖入文件，或点击“选择文件”。支持普通图片与 iOS KTX/AAPL 文件。")
        self.set_status("已清空")

    def open_file(self):
        path = filedialog.askopenfilename(
            title="选择图片或 KTX 文件",
            filetypes=[("All Supported Files", "*.*"), ("All Files", "*.*")]
        )
        if path:
            self.load_file(path)

    def on_drop(self, event):
        try:
            print("event.data =", repr(event.data))
            files = self.root.tk.splitlist(event.data)
            print("files =", files)

            if not files:
                return

            path = files[0]
            print("path =", path)

            if not os.path.isfile(path):
                messagebox.showerror("拖拽失败", f"不是有效文件：\n{path}")
                return

            self.load_file(path)
        except Exception as e:
            messagebox.showerror("拖拽失败", f"拖拽处理失败：\n{e}")

    def load_file(self, path):
        if not os.path.isfile(path):
            messagebox.showerror("错误", "文件不存在")
            return

        self.set_status("正在读取文件...")
        self.canvas.delete("all")

        try:
            detected_type = SmartImageLoader.detect_file_type(path)
            img, actual_type, converted = SmartImageLoader.load_image(path)

            self.current_image = img
            self.current_file_path = path
            self.current_file_type = actual_type
            self.current_converted = converted

            info = [
                f"文件：{os.path.basename(path)}",
                f"文件头识别：{detected_type}",
                f"实际处理类型：{actual_type}",
                f"尺寸：{img.width} x {img.height}",
                f"模式：{img.mode}",
            ]

            if converted:
                info.append("处理方式：检测为 KTX/AAPL，已在内存中转换后显示")
            else:
                info.append("处理方式：检测为普通图片，直接显示")

            self.info_label.config(text="\n".join(info))
            self.show_image(img)
            self.set_status("显示成功")

        except Exception as e:
            self.current_image = None
            self.current_preview = None
            self.current_tk_image = None
            self.current_file_path = None
            self.current_file_type = None
            self.current_converted = False

            self.info_label.config(text=f"处理失败：{type(e).__name__}: {e}")
            self.set_status("处理失败")
            messagebox.showerror(
                "打开失败",
                f"无法处理该文件：\n{type(e).__name__}: {e}\n\n"
                f"可能原因：\n"
                f"1. 文件头不是常见图片，也不是支持的 KTX/AAPL\n"
                f"2. KTX 不是 ASTC 4x4\n"
                f"3. 依赖未正确安装\n"
            )

    def show_image(self, pil_image):
        self.canvas.delete("all")

        # 当前Canvas大小
        canvas_w = max(self.canvas.winfo_width(), 200)
        canvas_h = max(self.canvas.winfo_height(), 200)

        img_w, img_h = pil_image.size
        preview = pil_image.copy()

        # 等比缩放（保证完整显示）
        scale = min((canvas_w - 20) / img_w, (canvas_h - 20) / img_h, 1.0)
        new_w = max(1, int(img_w * scale))
        new_h = max(1, int(img_h * scale))

        if scale < 1.0:
            preview = preview.resize((new_w, new_h), RESAMPLE_LANCZOS)

        self.current_preview = preview
        self.current_tk_image = ImageTk.PhotoImage(preview)

        # ⭐ 核心：计算中心点
        center_x = canvas_w // 2
        center_y = canvas_h // 2

        # ⭐ 居中绘制
        self.canvas.create_image(
            center_x,
            center_y,
            anchor="center",
            image=self.current_tk_image
        )

        # ⭐ 设置滚动区域（避免裁剪）
        scroll_w = max(canvas_w, new_w + 20)
        scroll_h = max(canvas_h, new_h + 20)

        self.canvas.config(scrollregion=(0, 0, scroll_w, scroll_h))

    def on_canvas_resize(self, event):
        if self.current_image is not None:
            self.show_image(self.current_image)

    def save_as_png(self):
        if self.current_image is None:
            messagebox.showwarning("提示", "当前没有图片可保存")
            return

        default_name = "output.png"
        if self.current_file_path:
            default_name = os.path.basename(self.current_file_path) + ".png"

        save_path = filedialog.asksaveasfilename(
            title="保存为 PNG",
            defaultextension=".png",
            initialfile=default_name,
            filetypes=[("PNG Files", "*.png")]
        )
        if not save_path:
            return

        try:
            self.current_image.save(save_path, "PNG")
            self.set_status(f"已保存：{save_path}")
            messagebox.showinfo("保存成功", f"已保存到：\n{save_path}")
        except Exception as e:
            messagebox.showerror("保存失败", f"保存失败：\n{e}")


def create_root():
    if HAS_DND:
        return TkinterDnD.Tk()
    return tk.Tk()


def main():
    root = create_root()
    app = ImageViewerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()