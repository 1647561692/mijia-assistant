"""在未打包成 .app 的源码运行方式下设置 macOS Dock 图标。"""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QPixmap


def set_macos_dock_icon(pixmap: QPixmap) -> bool:
    """通过 AppKit 设置当前进程 Dock 图标；失败时静默回退到窗口图标。"""

    if sys.platform != "darwin" or pixmap.isNull():
        return False

    try:
        objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        app_kit = ctypes.CDLL(
            "/System/Library/Frameworks/AppKit.framework/AppKit"
        )

        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]

        def class_(name: bytes) -> int:
            return int(objc.objc_getClass(name) or 0)

        def selector(name: bytes) -> int:
            return int(objc.sel_registerName(name) or 0)

        def send0(target: int, sel_name: bytes) -> int:
            function = objc.objc_msgSend
            function.restype = ctypes.c_void_p
            function.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            return int(function(target, selector(sel_name)) or 0)

        def send_data(target: int, sel_name: bytes, data_pointer, length: int) -> int:
            function = objc.objc_msgSend
            function.restype = ctypes.c_void_p
            function.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_size_t,
            ]
            return int(
                function(
                    target,
                    selector(sel_name),
                    data_pointer,
                    ctypes.c_size_t(length),
                )
                or 0
            )

        def send_object(target: int, sel_name: bytes, value: int) -> int:
            function = objc.objc_msgSend
            function.restype = ctypes.c_void_p
            function.argtypes = [
                ctypes.c_void_p,
                ctypes.c_void_p,
                ctypes.c_void_p,
            ]
            return int(function(target, selector(sel_name), value) or 0)

        byte_array = QByteArray()
        buffer = QBuffer(byte_array)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        pixmap.save(buffer, "PNG")
        buffer.close()
        if byte_array.isEmpty():
            return False

        raw = bytes(byte_array)
        data_buffer = ctypes.create_string_buffer(raw, len(raw))

        ns_app = send0(class_(b"NSApplication"), b"sharedApplication")
        ns_data = send_data(
            class_(b"NSData"),
            b"dataWithBytes:length:",
            data_buffer,
            len(raw),
        )
        image = send0(class_(b"NSImage"), b"alloc")
        image = send_object(image, b"initWithData:", ns_data)
        if not ns_app or not image:
            return False

        send_object(ns_app, b"setApplicationIconImage:", image)
        # 让 AppKit 持有图标后释放 alloc 产生的引用。
        send0(image, b"autorelease")
        return True
    except Exception:
        return False
