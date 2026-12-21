"""代码绘制的应用与插件图标，避免依赖外部二进制资源。"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def _rounded_background(
    painter: QPainter,
    rect: QRectF,
    start: str,
    end: str,
    radius_ratio: float = 0.24,
) -> None:
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0, QColor(start))
    gradient.setColorAt(1, QColor(end))
    path = QPainterPath()
    path.addRoundedRect(rect, rect.width() * radius_ratio, rect.height() * radius_ratio)
    painter.fillPath(path, QBrush(gradient))


def _speaker_glyph(painter: QPainter, rect: QRectF, color: str = "#FFFFFF") -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setWidthF(rect.width() * 0.055)
    painter.setPen(pen)
    painter.setBrush(QColor(color))

    body = QPainterPath()
    left = rect.left() + rect.width() * 0.20
    top = rect.top() + rect.height() * 0.36
    width = rect.width() * 0.20
    height = rect.height() * 0.28
    body.addRoundedRect(QRectF(left, top, width, height), width * 0.18, height * 0.18)
    painter.drawPath(body)

    cone = QPainterPath()
    x0 = left + width * 0.72
    y0 = top + height * 0.18
    cone.moveTo(x0, y0)
    cone.lineTo(left + width * 1.34, top - height * 0.10)
    cone.lineTo(left + width * 1.34, top + height * 1.10)
    cone.lineTo(x0, top + height * 0.82)
    cone.closeSubpath()
    painter.drawPath(cone)

    painter.setBrush(Qt.BrushStyle.NoBrush)
    center_y = rect.center().y()
    for index, scale in enumerate((0.20, 0.31)):
        arc_rect = QRectF(
            rect.center().x() + rect.width() * (0.10 + index * 0.03),
            center_y - rect.height() * scale,
            rect.width() * scale * 1.25,
            rect.height() * scale * 2,
        )
        painter.drawArc(arc_rect, -38 * 16, 76 * 16)
    painter.restore()


def _history_glyph(painter: QPainter, rect: QRectF, color: str = "#FFFFFF") -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setWidthF(rect.width() * 0.06)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    clock_rect = QRectF(
        rect.left() + rect.width() * 0.22,
        rect.top() + rect.height() * 0.20,
        rect.width() * 0.56,
        rect.height() * 0.56,
    )
    painter.drawEllipse(clock_rect)
    center = clock_rect.center()
    painter.drawLine(
        center,
        QPointF(center.x(), center.y() - clock_rect.height() * 0.24),
    )
    painter.drawLine(
        center,
        QPointF(center.x() + clock_rect.width() * 0.18, center.y() + clock_rect.height() * 0.08),
    )

    arrow = QPainterPath()
    arrow.moveTo(rect.left() + rect.width() * 0.20, rect.top() + rect.height() * 0.24)
    arrow.lineTo(rect.left() + rect.width() * 0.20, rect.top() + rect.height() * 0.40)
    arrow.lineTo(rect.left() + rect.width() * 0.36, rect.top() + rect.height() * 0.40)
    painter.drawPath(arrow)
    painter.restore()


def render_plugin_pixmap(kind: str, size: int = 96) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(0, 0, size, size)

    if kind in {"history", "operation_history", "record"}:
        _rounded_background(painter, rect, "#4F8A6B", "#2F6B53")
        _history_glyph(painter, rect)
    else:
        _rounded_background(painter, rect, "#5B8CFF", "#315EDE")
        _speaker_glyph(painter, rect)

    painter.end()
    return pixmap


def render_app_pixmap(size: int = 256) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(0, 0, size, size)
    _rounded_background(painter, rect, "#6AA6FF", "#315EDE", 0.22)
    _speaker_glyph(
        painter,
        QRectF(size * 0.16, size * 0.16, size * 0.68, size * 0.68),
        "#FFFFFF",
    )
    painter.end()
    return pixmap


def plugin_icon(icon: str, plugin_id: str = "", size: int = 96) -> QIcon:
    kind = plugin_id or icon
    return QIcon(render_plugin_pixmap(kind, size))


def app_icon() -> QIcon:
    return QIcon(render_app_pixmap(256))


def render_avatar_pixmap(
    size: int = 128,
    image_path: str = "",
    fallback_text: str = "米",
) -> QPixmap:
    """生成圆形头像；有本地图片时居中裁剪，否则绘制文字头像。"""

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(0, 0, size, size)
    clip = QPainterPath()
    clip.addEllipse(rect)
    painter.setClipPath(clip)

    source = QPixmap(image_path) if image_path else QPixmap()
    if not source.isNull():
        scaled = source.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = (scaled.width() - size) / 2
        y = (scaled.height() - size) / 2
        painter.drawPixmap(int(-x), int(-y), scaled)
    else:
        _rounded_background(painter, rect, "#7AA2FF", "#4568DC", 0.5)
        painter.setPen(QColor("#FFFFFF"))
        font = QFont()
        font.setPixelSize(int(size * 0.42))
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, fallback_text[:1])

    painter.end()
    return pixmap
