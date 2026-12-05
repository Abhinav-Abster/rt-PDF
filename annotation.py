"""
annotation.py - Core Annotation Engine & Clean Toolbar
"""
from enum import Enum
from dataclasses import dataclass, field
from typing import List, Dict, Optional

from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QToolButton,
    QButtonGroup, QFrame, QColorDialog, QSlider, QLabel,
    QGraphicsDropShadowEffect
)


# -------------------------------------------------------------
# 1. Tools & Data Structures
# -------------------------------------------------------------
class ToolType(Enum):
    HAND = "hand"
    PEN = "pen"
    HIGHLIGHTER = "highlighter"
    ERASER = "eraser"
    RECTANGLE = "rectangle"


@dataclass
class AnnotationStroke:
    tool: ToolType
    page_index: int
    points: List[QPointF] = field(default_factory=list)
    color: QColor = field(default_factory=lambda: QColor("#ef4444"))
    width: float = 2.0
    opacity: float = 1.0
    text: str = ""
    font_size: float = 14.0
    rect: Optional[QRectF] = None

    def render(self, painter: QPainter, page_rect: QRectF, page_point_size):
        if page_point_size.width() <= 0 or page_point_size.height() <= 0:
            return
        painter.save()
        scale_x = page_rect.width() / page_point_size.width()
        scale_y = page_rect.height() / page_point_size.height()

        if self.tool in (ToolType.PEN, ToolType.HIGHLIGHTER) and len(self.points) > 1:
            pen_color = QColor(self.color)
            if self.tool == ToolType.HIGHLIGHTER:
                pen_color.setAlpha(int(min(self.opacity, 1.0) * 128))
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
            else:
                pen_color.setAlpha(int(min(self.opacity, 1.0) * 255))
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            pen = QPen(pen_color)
            pen.setWidthF(max(1.0, self.width * scale_x))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            start = self.points[0]
            path.moveTo(page_rect.x() + start.x() * scale_x,
                        page_rect.y() + start.y() * scale_y)
            for pt in self.points[1:]:
                path.lineTo(page_rect.x() + pt.x() * scale_x,
                            page_rect.y() + pt.y() * scale_y)
            painter.drawPath(path)

        elif self.tool == ToolType.RECTANGLE and self.rect:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            screen_r = QRectF(
                page_rect.x() + self.rect.x() * scale_x,
                page_rect.y() + self.rect.y() * scale_y,
                self.rect.width() * scale_x,
                self.rect.height() * scale_y
            )
            rect_color = QColor(self.color)
            rect_color.setAlpha(int(min(self.opacity, 1.0) * 255))
            pen = QPen(rect_color, max(1.0, self.width * scale_x))
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(screen_r)

        painter.restore()


# -------------------------------------------------------------
# 2. Annotation Manager
# -------------------------------------------------------------
class AnnotationManager:
    def __init__(self):
        self.pages_annotations: Dict[int, List[AnnotationStroke]] = {}
        self.undo_stack = []
        self.redo_stack = []

    def add_stroke(self, stroke: AnnotationStroke):
        page = stroke.page_index
        if page not in self.pages_annotations:
            self.pages_annotations[page] = []
        self.pages_annotations[page].append(stroke)
        self.undo_stack.append(('add', stroke))
        self.redo_stack.clear()

    def remove_stroke(self, stroke: AnnotationStroke):
        page = stroke.page_index
        if page in self.pages_annotations and stroke in self.pages_annotations[page]:
            self.pages_annotations[page].remove(stroke)
            self.undo_stack.append(('remove', stroke))
            self.redo_stack.clear()

    def undo(self):
        if not self.undo_stack:
            return
        action, stroke = self.undo_stack.pop()
        page = stroke.page_index
        if action == 'add':
            self.pages_annotations[page].remove(stroke)
            self.redo_stack.append(('add', stroke))
        elif action == 'remove':
            self.pages_annotations[page].append(stroke)
            self.redo_stack.append(('remove', stroke))

    def redo(self):
        if not self.redo_stack:
            return
        action, stroke = self.redo_stack.pop()
        page = stroke.page_index
        if action == 'add':
            self.pages_annotations[page].append(stroke)
            self.undo_stack.append(('add', stroke))
        elif action == 'remove':
            self.pages_annotations[page].remove(stroke)
            self.undo_stack.append(('remove', stroke))

    def erase_at(self, page_index: int, pt: QPointF, radius: float = 10.0) -> bool:
        strokes = self.pages_annotations.get(page_index, [])
        for stroke in reversed(strokes):
            for sp in stroke.points:
                dist_sq = (sp.x() - pt.x()) ** 2 + (sp.y() - pt.y()) ** 2
                if dist_sq <= radius ** 2:
                    self.remove_stroke(stroke)
                    return True
            if stroke.rect and stroke.rect.adjusted(-radius, -radius, radius, radius).contains(pt):
                self.remove_stroke(stroke)
                return True
        return False

    def load_from_pdf(self, input_path: str):
        self.pages_annotations.clear()
        self.undo_stack.clear()
        self.redo_stack.clear()
        try:
            import pymupdf
            doc = pymupdf.open(input_path)
            for page_idx in range(len(doc)):
                page = doc[page_idx]
                for a in page.annots():
                    atype = a.type[0]
                    if atype == pymupdf.PDF_ANNOT_INK:
                        colors = a.colors.get('stroke') or [1.0, 0.0, 0.0]
                        c = QColor.fromRgbF(colors[0], colors[1], colors[2])
                        b = a.border
                        w = b.get('width', 2.0) if isinstance(b, dict) else 2.0
                        opacity = getattr(a, 'opacity', 1.0) or 1.0
                        tool = ToolType.HIGHLIGHTER if opacity < 0.7 else ToolType.PEN
                        for stroke_pts in a.vertices:
                            qpts = [QPointF(x, y) for x, y in stroke_pts]
                            if len(qpts) > 1:
                                s = AnnotationStroke(
                                    tool=tool, page_index=page_idx, points=qpts,
                                    color=c, width=float(w), opacity=float(opacity),
                                )
                                if page_idx not in self.pages_annotations:
                                    self.pages_annotations[page_idx] = []
                                self.pages_annotations[page_idx].append(s)
                    elif atype == pymupdf.PDF_ANNOT_SQUARE:
                        colors = a.colors.get('stroke') or [1.0, 0.0, 0.0]
                        c = QColor.fromRgbF(colors[0], colors[1], colors[2])
                        b = a.border
                        w = b.get('width', 2.0) if isinstance(b, dict) else 2.0
                        opacity = getattr(a, 'opacity', 1.0) or 1.0
                        r = a.rect
                        qr = QRectF(r.x0, r.y0, r.width, r.height)
                        s = AnnotationStroke(
                            tool=ToolType.RECTANGLE, page_index=page_idx, rect=qr,
                            color=c, width=float(w), opacity=float(opacity),
                        )
                        if page_idx not in self.pages_annotations:
                            self.pages_annotations[page_idx] = []
                        self.pages_annotations[page_idx].append(s)
            doc.close()
        except Exception as e:
            print(f"Error loading PDF annotations: {e}")

    def save_to_pdf(self, input_path: str, output_path: str) -> bool:
        try:
            import pymupdf
            import tempfile, os, shutil
            doc = pymupdf.open(input_path)
            for page in doc:
                for annot in list(page.annots()):
                    if annot.type[0] in (pymupdf.PDF_ANNOT_INK, pymupdf.PDF_ANNOT_SQUARE, pymupdf.PDF_ANNOT_FREE_TEXT):
                        page.delete_annot(annot)
            for page_idx, strokes in self.pages_annotations.items():
                if page_idx >= len(doc):
                    continue
                page = doc[page_idx]
                for s in strokes:
                    r, g, b = s.color.redF(), s.color.greenF(), s.color.blueF()
                    if s.tool in (ToolType.PEN, ToolType.HIGHLIGHTER) and len(s.points) > 1:
                        pts = [(p.x(), p.y()) for p in s.points]
                        annot = page.add_ink_annot([pts])
                        annot.set_colors(stroke=(r, g, b))
                        annot.set_border(width=s.width)
                        annot.set_opacity(min(s.opacity, 0.5) if s.tool == ToolType.HIGHLIGHTER else s.opacity)
                        annot.update()
                    elif s.tool == ToolType.RECTANGLE and s.rect:
                        rect = pymupdf.Rect(
                            s.rect.x(), s.rect.y(),
                            s.rect.x() + s.rect.width(), s.rect.y() + s.rect.height()
                        )
                        annot = page.add_rect_annot(rect)
                        annot.set_colors(stroke=(r, g, b))
                        annot.set_border(width=s.width)
                        annot.set_opacity(s.opacity)
                        annot.update()
            temp_fd, temp_path = tempfile.mkstemp(suffix=".pdf")
            os.close(temp_fd)
            doc.save(temp_path, incremental=False, encryption=pymupdf.PDF_ENCRYPT_KEEP)
            doc.close()
            shutil.move(temp_path, output_path)
            return True
        except Exception as e:
            print(f"Error saving PDF annotations: {e}")
            return False


# -------------------------------------------------------------
# 3. Clean Annotation Toolbar (Vertical Panel)
# -------------------------------------------------------------


class AnnotationToolbar(QFrame):
    """
    Clean vertical annotation panel docked on the right edge of the viewer.
    Tools | Thickness | Opacity | Colors | Undo / Redo
    """
    toolChanged = Signal(object)
    colorChanged = Signal(QColor)
    widthChanged = Signal(float)
    opacityChanged = Signal(float)
    undoRequested = Signal()
    redoRequested = Signal()

    BG = "#16161a"
    SURFACE = "#1e1e23"
    BORDER = "#2a2a30"
    ACCENT = "#3b82f6"
    TEXT_PRIMARY = "#e5e5ea"
    TEXT_SECONDARY = "#94a3b8"
    TEXT_MUTED = "#64748b"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_color = QColor("#ef4444")
        self.current_width = 3.0
        self.current_opacity = 1.0

        self.setFixedWidth(200)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        c = QColor("#000000")
        c.setAlpha(100)
        shadow.setColor(c)
        shadow.setOffset(0, 6)
        self.setGraphicsEffect(shadow)

        self.setStyleSheet(f"""
            QFrame {{
                background-color: {self.BG};
                border-left: 1px solid {self.BORDER};
            }}
            QLabel {{
                color: {self.TEXT_SECONDARY};
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.5px;
                padding-left: 14px;
                background: transparent;
            }}
            QPushButton {{
                background-color: transparent;
                color: {self.TEXT_PRIMARY};
                font-size: 13px;
                font-weight: 600;
                padding: 10px 14px;
                border: none;
                border-radius: 10px;
                text-align: left;
            }}
            QPushButton:hover {{
                background-color: {self.SURFACE};
                color: #ffffff;
            }}
            QPushButton:checked {{
                background-color: {self.ACCENT};
                color: #ffffff;
            }}
            QSlider::groove:horizontal {{
                background: {self.BORDER};
                height: 4px;
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                background: #ffffff;
                width: 14px;
                height: 14px;
                margin: -5px 0;
                border-radius: 7px;
            }}
            QSlider::handle:horizontal:hover {{ background: {self.ACCENT}; }}
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 16, 0, 16)
        layout.setSpacing(0)

        # Header
        header = QFrame()
        header.setFixedHeight(48)
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        header.setStyleSheet("QFrame { background-color: transparent; }")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(16, 0, 16, 0)
        h_layout.setSpacing(0)

        title = QLabel("Annotate", self)
        title.setStyleSheet(f"color: {self.TEXT_PRIMARY}; font-size: 14px; font-weight: 800; background: transparent;")
        h_layout.addWidget(title)
        h_layout.addStretch()

        btn_close = QPushButton("×", self)
        btn_close.setFixedSize(28, 28)
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.setStyleSheet(f"""
            QPushButton {{
                color: {self.TEXT_SECONDARY};
                font-size: 16px;
                font-weight: 400;
                border-radius: 7px;
                background: transparent;
            }}
            QPushButton:hover {{ color: #ffffff; background-color: {self.SURFACE}; }}
        """)
        btn_close.clicked.connect(self.hide)
        h_layout.addWidget(btn_close)
        layout.addWidget(header)

        # Tools
        layout.addWidget(self._section("Tools"))

        tools = [
            ("Pan", ToolType.HAND, True),
            ("Pen", ToolType.PEN, False),
            ("Highlighter", ToolType.HIGHLIGHTER, False),
            ("Eraser", ToolType.ERASER, False),
            ("Rectangle", ToolType.RECTANGLE, False),
        ]
        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)
        self.tool_btns = []
        for text, tool, checked in tools:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setChecked(checked)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(36)
            btn.clicked.connect(lambda _, t=tool: self._tool_selected(t))
            self.btn_group.addButton(btn)
            self.tool_btns.append(btn)
            layout.addWidget(btn)

        layout.addSpacing(8)

        # Thickness
        layout.addWidget(self._section("Thickness"))
        th_row = QHBoxLayout()
        th_row.setContentsMargins(16, 0, 16, 0)
        th_row.setSpacing(8)
        self.slider_thickness = QSlider(Qt.Orientation.Horizontal)
        self.slider_thickness.setRange(1, 20)
        self.slider_thickness.setValue(3)
        self.slider_thickness.setFixedWidth(120)
        self.slider_thickness.valueChanged.connect(self._on_width_changed)
        th_row.addWidget(self.slider_thickness)
        self.lbl_thickness = QLabel("3 pt", self)
        self.lbl_thickness.setFixedWidth(30)
        self.lbl_thickness.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_thickness.setStyleSheet(f"color: {self.TEXT_PRIMARY}; font-size: 12px; font-weight: 700; background: transparent;")
        th_row.addWidget(self.lbl_thickness)
        layout.addLayout(th_row)
        layout.addSpacing(8)

        # Opacity
        layout.addWidget(self._section("Opacity"))
        op_row = QHBoxLayout()
        op_row.setContentsMargins(16, 0, 16, 0)
        op_row.setSpacing(8)
        self.slider_opacity = QSlider(Qt.Orientation.Horizontal)
        self.slider_opacity.setRange(0, 100)
        self.slider_opacity.setValue(100)
        self.slider_opacity.setFixedWidth(120)
        self.slider_opacity.valueChanged.connect(self._on_opacity_changed)
        op_row.addWidget(self.slider_opacity)
        self.lbl_opacity = QLabel("100%", self)
        self.lbl_opacity.setFixedWidth(36)
        self.lbl_opacity.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_opacity.setStyleSheet(f"color: {self.TEXT_PRIMARY}; font-size: 12px; font-weight: 700; background: transparent;")
        op_row.addWidget(self.lbl_opacity)
        layout.addLayout(op_row)
        layout.addSpacing(12)

        # Color
        layout.addWidget(self._section("Color"))
        color_row = QHBoxLayout()
        color_row.setContentsMargins(16, 0, 16, 8)
        color_row.setSpacing(6)
        self.color_btns = []
        color_hexes = ["#ef4444", "#f97316", "#eab308", "#22c55e", "#06b6d4", "#3b82f6", "#a855f7", "#111827"]
        for name in color_hexes:
            btn = QPushButton()
            btn.setFixedSize(24, 24)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            active = name == self.current_color.name()
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {name};
                    border: 2px solid {"#ffffff" if active else "#2d2d34"};
                    border-radius: 12px;
                }}
                QPushButton:hover {{ border: 2px solid {self.ACCENT}; }}
            """)
            btn.clicked.connect(lambda _, c=name: self.set_active_color(QColor(c)))
            color_row.addWidget(btn)
            self.color_btns.append(btn)
        self.btn_custom_color = QPushButton("Custom", self)
        self.btn_custom_color.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_custom_color.setFixedHeight(24)
        self.btn_custom_color.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.SURFACE};
                color: {self.TEXT_SECONDARY};
                border: 1px solid {self.BORDER};
                border-radius: 6px;
                font-size: 11px;
                font-weight: 600;
                padding: 0 8px;
            }}
            QPushButton:hover {{ background-color: #2d2d34; color: #ffffff; border: 1px solid {self.ACCENT}; }}
        """)
        self.btn_custom_color.clicked.connect(self.choose_custom_color)
        color_row.addWidget(self.btn_custom_color)
        color_row.addStretch()
        layout.addLayout(color_row)
        layout.addSpacing(16)

        # Actions
        actions = QHBoxLayout()
        actions.setContentsMargins(16, 0, 16, 16)
        actions.setSpacing(8)
        btn_undo = QPushButton("Undo", self)
        btn_undo.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_undo.setFixedHeight(32)
        btn_undo.clicked.connect(self.undoRequested.emit)
        actions.addWidget(btn_undo)
        btn_redo = QPushButton("Redo", self)
        btn_redo.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_redo.setFixedHeight(32)
        btn_redo.clicked.connect(self.redoRequested.emit)
        actions.addWidget(btn_redo)
        actions.addStretch()
        layout.addLayout(actions)
        layout.addStretch()

    def _section(self, text):
        lbl = QLabel(text, self)
        lbl.setStyleSheet(f"color: {self.TEXT_MUTED}; font-size: 10px; font-weight: 800; letter-spacing: 0.6px; padding-left: 14px; background: transparent;")
        return lbl

    def _tool_selected(self, tool):
        sender_btn = self.sender()
        for btn in self.tool_btns:
            btn.setChecked(btn is sender_btn)
        self.toolChanged.emit(tool)

    def set_active_color(self, color: QColor):
        if not color.isValid():
            return
        self.current_color = color
        color_hexes = ["#ef4444", "#f97316", "#eab308", "#22c55e", "#06b6d4", "#3b82f6", "#a855f7", "#111827"]
        for btn, c in zip(self.color_btns, color_hexes):
            active = c == color.name()
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {c};
                    border: 2px solid {"#ffffff" if active else "#2d2d34"};
                    border-radius: 12px;
                }}
                QPushButton:hover {{ border: 2px solid {self.ACCENT}; }}
            """)
        self.colorChanged.emit(color)

    def choose_custom_color(self):
        color = QColorDialog.getColor(self.current_color, self, "Select Color")
        if color.isValid():
            self.set_active_color(color)

    def _on_width_changed(self, val):
        self.current_width = float(val)
        self.lbl_thickness.setText(f"{val} pt")
        self.widthChanged.emit(self.current_width)

    def _on_opacity_changed(self, val):
        self.current_opacity = val / 100.0
        self.lbl_opacity.setText(f"{val}%")
        self.opacityChanged.emit(self.current_opacity)

    def currentWidth(self):
        return self.current_width

    def currentOpacity(self):
        return self.current_opacity

    def currentColor(self):
        return self.current_color
