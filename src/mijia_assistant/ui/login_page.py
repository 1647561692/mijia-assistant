"""米家扫码登录页。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from ..core.themes import status_color


class LoginPage(QWidget):
    retry_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(16)

        title = QLabel("登录米家账号")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 24px; font-weight: 600;")

        hint = QLabel("使用手机米家 App 扫描下方二维码。登录令牌仅保存在本机数据目录。")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setObjectName("MutedLabel")

        self.qr_label = QLabel("正在准备二维码…")
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setFixedSize(280, 280)
        self.qr_label.setStyleSheet(
            "border: 1px solid #d0d7de; border-radius: 12px; background: #ffffff;"
        )

        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #57606a;")

        self.retry_button = QPushButton("刷新二维码")
        self.retry_button.clicked.connect(self.retry_requested.emit)
        self.retry_button.hide()

        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self.qr_label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status_label)
        layout.addWidget(self.retry_button, alignment=Qt.AlignmentFlag.AlignCenter)

    def show_loading(self, text: str = "正在准备登录…") -> None:
        self.qr_label.clear()
        self.qr_label.setText(text)
        self.status_label.setText("")
        self.status_label.setStyleSheet(f"color: {status_color('info')};")
        self.retry_button.hide()

    def show_qr(self, png_data: bytes) -> None:
        pixmap = QPixmap()
        if not pixmap.loadFromData(png_data, "PNG"):
            self.show_error("二维码图片生成失败。")
            return
        scaled = pixmap.scaled(
            248,
            248,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.qr_label.setPixmap(scaled)
        self.status_label.setText("等待手机扫码确认…")
        self.status_label.setStyleSheet(f"color: {status_color('info')};")
        self.retry_button.hide()

    def show_error(self, message: str) -> None:
        self.qr_label.clear()
        self.qr_label.setText("二维码不可用")
        self.status_label.setText(message)
        self.status_label.setStyleSheet(f"color: {status_color('danger')};")
        self.retry_button.show()
