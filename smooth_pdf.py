import math

from PySide6.QtCore import (
    Qt, QEvent, QTimer, QSize, QRect, QRectF, QPointF, QElapsedTimer, Signal
)
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import QAbstractScrollArea
from PySide6.QtPdf import QPdfDocument

from annotation import ToolType, AnnotationStroke, AnnotationManager
from text_editor import (
    TextEditManager, TextEditOp, InlineTextEditor,
    sample_background_color, build_qt_font
)
from drawboard_ui import FloatingBottomHud


class SmoothPdfViewer(QAbstractScrollArea):
    pageChanged = Signal(int)
    zoomChanged = Signal(float)
    dirtyChanged = Signal(bool)

    MIN_ZOOM = 0.25
    MAX_ZOOM = 5.0
    GAP = 14

    def __init__(self, parent=None):
        super().__init__(parent)
        self.doc = QPdfDocument(self)
        self.verticalScrollBar().setSingleStep(40)
        self.viewport().setMouseTracking(True)
        self.zoom = 1.0
        self.fit_mode = True

        self._cache = {}
        self._tops = []
        self._total_h = 0
        self._total_w = 0
        self._visible = set()

        self.ann_manager = AnnotationManager()
        self.text_manager = TextEditManager()
        self._undo_sources = []
        self._redo_sources = []

        self.current_tool = ToolType.HAND
        self.current_color = QColor("#ef4444")
        self.current_width = 3.0
        self.current_opacity = 1.0
        self._current_stroke = None
        self._drawing_page = None
        self._start_pt = None
        self._hover_span = None
        self.current_pdf_path = None
        self._current_page_idx = -1

        self.inline_editor = InlineTextEditor(self.viewport())
        self.inline_editor.committed.connect(self._on_text_committed)
        self.inline_editor.cancelled.connect(self.viewport().update)

        self.hud = FloatingBottomHud(self)
        self.hud.prevPageRequested.connect(self.prev_page)
        self.hud.nextPageRequested.connect(self.next_page)
        self.hud.jumpPageRequested.connect(lambda p: self.scroll_to_page(p - 1))
        self.hud.zoomInRequested.connect(lambda: self.zoomin(1.1))
        self.hud.zoomOutRequested.connect(lambda: self.zoomout(1.1))
        self.hud.fitWidthRequested.connect(self.fit_width)

        self.smooth_scroll = True
        self.mouse_speed = 10.0
        self.touch_speed = 10.0
        self.smooth_time = 120
        self._pos = 0.0
        self.target_scroll = 0.0
        self._clock = QElapsedTimer()
        self.scroll_timer = QTimer(self)
        self.scroll_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.scroll_timer.setInterval(16)
        self.scroll_timer.timeout.connect(self.animate_scroll)

        self._sharp = QTimer(self)
        self._sharp.setSingleShot(True)
        self._sharp.setInterval(120)
        self._sharp.timeout.connect(self.viewport().update)

        self.verticalScrollBar().sliderPressed.connect(self.scroll_timer.stop)
        self.verticalScrollBar().valueChanged.connect(self._on_scrolled)
        self.horizontalScrollBar().valueChanged.connect(self._on_scrolled)

    def load(self, path: str) -> bool:
        self.inline_editor.cancel()
        err = self.doc.load(path)
        if err != QPdfDocument.Error.None_:
            return False
        self.current_pdf_path = path
        self._cache.clear()
        self._undo_sources.clear()
        self._redo_sources.clear()
        self._hover_span = None

        self.fit_width()
        self.verticalScrollBar().setValue(0)
        self.ann_manager.load_from_pdf(path)
        self.text_manager.load_from_pdf(path)

        self.hud.set_document(self.doc.pageCount())
        self._current_page_idx = 0
        self.pageChanged.emit(0)
        self.dirtyChanged.emit(False)
        self._position_hud()
        return True

    def reload_preserving_view(self, path: str) -> bool:
        old_zoom = self.zoom
        old_fit = self.fit_mode
        old_v = self.verticalScrollBar().value()
        old_h = self.horizontalScrollBar().value()
        if not self.load(path):
            return False
        if old_fit:
            self.fit_width()
        else:
            self.set_zoom(old_zoom)
        self.verticalScrollBar().setValue(old_v)
        self.horizontalScrollBar().setValue(old_h)
        return True

    def save_document(self, output_path: str) -> bool:
        self.inline_editor.commit()
        if not self.current_pdf_path:
            return False
        ok = self.ann_manager.save_to_pdf(
            self.current_pdf_path,
            output_path,
            text_manager=self.text_manager,
        )
        if ok:
            self.reload_preserving_view(output_path)
        return ok

    def next_page(self):
        if self._current_page_idx + 1 < self.doc.pageCount():
            self.scroll_to_page(self._current_page_idx + 1)

    def prev_page(self):
        if self._current_page_idx - 1 >= 0:
            self.scroll_to_page(self._current_page_idx - 1)

    def zoomin(self, value=1.1, anchor=None):
        self.set_zoom(self.zoom * value, anchor)

    def zoomout(self, value=1.1, anchor=None):
        self.set_zoom(self.zoom / value, anchor)

    def set_zoom(self, z, anchor=None):
        self.inline_editor.commit()
        self.scroll_timer.stop()
        z = max(self.MIN_ZOOM, min(z, self.MAX_ZOOM))
        vb, hb = self.verticalScrollBar(), self.horizontalScrollBar()
        vp = self.viewport()
        ax = anchor.x() if anchor is not None else vp.width() / 2
        ay = anchor.y() if anchor is not None else vp.height() / 2

        ry = (vb.value() + ay) / max(self._total_h, 1)
        rx = (hb.value() + ax) / max(self._total_w, 1)

        self.fit_mode = False
        self.zoom = z
        self._relayout()
        self.zoomChanged.emit(self.zoom)
        self.hud.set_zoom(self.zoom)

        vb.setValue(round(ry * self._total_h - ay))
        hb.setValue(round(rx * self._total_w - ax))
        self._sharp.start()
        vp.update()

    def fit_width(self):
        self.inline_editor.commit()
        self.fit_mode = True
        self._apply_fit()
        self._sharp.start()
        self.viewport().update()

    def scroll_to_page(self, page_index: int):
        if 0 <= page_index < len(self._tops):
            self.inline_editor.commit()
            top_y, _, _ = self._tops[page_index]
            target = max(0.0, float(top_y - self.GAP))
            bar = self.verticalScrollBar()
            target = max(float(bar.minimum()), min(target, float(bar.maximum())))
            if self.smooth_scroll:
                self.scroll_timer.stop()
                self._pos = float(bar.value())
                self.target_scroll = target
                self._clock.start()
                self.scroll_timer.start()
            else:
                bar.setValue(round(target))
            self.viewport().update()

    def set_tool(self, tool: ToolType):
        if self.inline_editor.isVisible():
            self.inline_editor.commit()
        self.current_tool = tool
        self._hover_span = None
        if tool == ToolType.HAND:
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        elif tool == ToolType.TEXT_ADD:
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
        elif tool == ToolType.TEXT_EDIT:
            self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        elif tool == ToolType.ERASER:
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.viewport().update()

    def set_color(self, color: QColor):
        self.current_color = color

    def set_stroke_width(self, width: float):
        self.current_width = width

    def set_opacity(self, opacity: float):
        self.current_opacity = opacity

    def apply_preset(self, tool: ToolType, color: QColor, width: float, opacity: float):
        self.set_tool(tool)
        self.set_color(color)
        self.set_stroke_width(width)
        self.set_opacity(opacity)

    def undo(self):
        if self.inline_editor.isVisible():
            self.inline_editor.cancel()
            return
        if not self._undo_sources:
            return
        src = self._undo_sources.pop()
        if src == "ann":
            self.ann_manager.undo()
        else:
            self.text_manager.undo()
        self._redo_sources.append(src)
        self.dirtyChanged.emit(bool(self._undo_sources))
        self.viewport().update()

    def redo(self):
        if not self._redo_sources:
            return
        src = self._redo_sources.pop()
        if src == "ann":
            self.ann_manager.redo()
        else:
            self.text_manager.redo()
        self._undo_sources.append(src)
        self.dirtyChanged.emit(True)
        self.viewport().update()

    def _on_scrolled(self):
        if self.inline_editor.isVisible():
            self.inline_editor.commit()
        self.viewport().update()

    def _on_text_committed(self, op: TextEditOp):
        if self.text_manager.commit_edit(op):
            self._undo_sources.append("text")
            self._redo_sources.clear()
            self.dirtyChanged.emit(True)
        self.viewport().update()

    def _dpi_scale(self):
        return self.logicalDpiX() / 72.0

    def _screen_to_page(self, pos):
        vy = self.verticalScrollBar().value()
        vw = self.viewport().width()
        xoff = max((vw - self._total_w) / 2, 0) - self.horizontalScrollBar().value()

        for i, (top, w, h) in enumerate(self._tops):
            page_x = round(xoff + (self._total_w - w) / 2)
            page_y = round(top - vy)
            rect = QRect(page_x, page_y, round(w), round(h))
            if rect.contains(pos):
                pts = self.doc.pagePointSize(i)
                if pts.width() > 0 and pts.height() > 0:
                    pt_x = (pos.x() - rect.x()) / rect.width() * pts.width()
                    pt_y = (pos.y() - rect.y()) / rect.height() * pts.height()
                    return i, QPointF(pt_x, pt_y), rect
        return None, None, None

    def _page_to_screen_rect(self, page_idx: int, pdf_rect: QRectF) -> QRectF:
        top, w, h = self._tops[page_idx]
        vy = self.verticalScrollBar().value()
        vw = self.viewport().width()
        xoff = max((vw - self._total_w) / 2, 0) - self.horizontalScrollBar().value()
        px = xoff + (self._total_w - w) / 2
        py = top - vy
        pts = self.doc.pagePointSize(page_idx)
        sx = w / max(pts.width(), 1.0)
        sy = h / max(pts.height(), 1.0)
        return QRectF(
            px + pdf_rect.x() * sx,
            py + pdf_rect.y() * sy,
            pdf_rect.width() * sx,
            pdf_rect.height() * sy,
        )

    def _apply_fit(self):
        n = self.doc.pageCount()
        if n == 0:
            return
        maxw = max(self.doc.pagePointSize(i).width() for i in range(n))
        avail = self.viewport().width() - 2 * self.GAP
        if maxw > 0 and avail > 0:
            self.zoom = max(self.MIN_ZOOM, min(avail / (maxw * self._dpi_scale()), self.MAX_ZOOM))
        else:
            self.zoom = max(self.MIN_ZOOM, min(self.zoom, self.MAX_ZOOM))
        self._relayout()
        self.zoomChanged.emit(self.zoom)
        self.hud.set_zoom(self.zoom)

    def _relayout(self):
        s = self.zoom * self._dpi_scale()
        self._tops = []
        y = self.GAP
        maxw = 0
        for i in range(self.doc.pageCount()):
            sz = self.doc.pagePointSize(i)
            w, h = sz.width() * s, sz.height() * s
            self._tops.append((y, w, h))
            y += h + self.GAP
            maxw = max(maxw, w)
        self._total_h = y + 64
        self._total_w = maxw + 2 * self.GAP

        vp = self.viewport()
        vb, hb = self.verticalScrollBar(), self.horizontalScrollBar()
        vb.setRange(0, max(0, int(self._total_h - vp.height())))
        vb.setPageStep(vp.height())
        hb.setRange(0, max(0, int(self._total_w - vp.width())))
        hb.setPageStep(vp.width())

    def _render(self, i, w, h):
        dpr = self.devicePixelRatioF()
        img = self.doc.render(i, QSize(max(1, round(w * dpr)), max(1, round(h * dpr))))
        img.setDevicePixelRatio(dpr)
        self._cache[i] = (self.zoom, img)
        return img

    def _get_image(self, i, w, h):
        entry = self._cache.get(i)
        if entry and entry[0] == self.zoom:
            return entry[1]
        if entry and self._sharp.isActive():
            return entry[1]
        return self._render(i, w, h)

    def _prefetch(self):
        if not self._visible or self._sharp.isActive() or not self._tops:
            return
        lo = max(min(self._visible) - 2, 0)
        hi = min(max(self._visible) + 2, len(self._tops) - 1)
        for i in range(lo, hi + 1):
            e = self._cache.get(i)
            if e is None or e[0] != self.zoom:
                _, w, h = self._tops[i]
                self._render(i, round(w), round(h))
                QTimer.singleShot(0, self._prefetch)
                return

    def _position_hud(self):
        self.hud.adjustSize()
        vp = self.viewport()
        x = max(8, (vp.width() - self.hud.width()) // 2)
        y = max(8, vp.height() - self.hud.height() - 16)
        self.hud.move(x, y)
        self.hud.raise_()

    def paintEvent(self, event):
        p = QPainter(self.viewport())
        p.fillRect(self.viewport().rect(), QColor("#0f0f12"))

        vy = self.verticalScrollBar().value()
        vh, vw = self.viewport().height(), self.viewport().width()
        xoff = max((vw - self._total_w) / 2, 0) - self.horizontalScrollBar().value()

        active_op = self.inline_editor.op if self.inline_editor.isVisible() else None

        visible = set()
        for i, (top, w, h) in enumerate(self._tops):
            if top + h < vy or top > vy + vh:
                continue
            visible.add(i)
            rect = QRect(
                round(xoff + (self._total_w - w) / 2),
                round(top - vy), round(w), round(h),
            )
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            p.fillRect(rect, QColor("white"))
            img = self._get_image(i, rect.width(), rect.height())
            if img is not None:
                stale = abs(img.width() / img.devicePixelRatio() - rect.width()) > 1
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, stale)
                p.drawImage(rect, img)

            pts = self.doc.pagePointSize(i)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            # Mask original glyphs currently open in InlineTextEditor so they don't ghost
            if active_op is not None and active_op.page_index == i and not active_op.is_new:
                cover = self._page_to_screen_rect(i, active_op.orig_bbox).adjusted(-2, -1, 2, 1)
                p.fillRect(cover, active_op.bg_color or QColor("white"))

            # Live preview of committed Sejda-style text edits & additions
            for op in self.text_manager.edits.get(i, {}).values():
                if active_op is not None and active_op.span_id == op.span_id:
                    continue
                if not op.is_new:
                    cover = self._page_to_screen_rect(i, op.orig_bbox).adjusted(-1, -1, 1, 1)
                    p.fillRect(cover, op.bg_color or QColor("white"))
                if op.new_text:
                    px_sz = round(op.font_size * self.zoom * self._dpi_scale())
                    p.setFont(build_qt_font(op.font_name, op.flags, px_sz))
                    p.setPen(op.color)
                    org = self._page_to_screen_rect(i, QRectF(op.origin.x(), op.origin.y(), 0, 0))
                    p.drawText(org.topLeft(), op.new_text)

            if (
                self.current_tool == ToolType.TEXT_EDIT
                and self._hover_span is not None
                and self._hover_span.page_index == i
            ):
                hr = self._page_to_screen_rect(i, self._hover_span.bbox).adjusted(-2, -1, 2, 1)
                p.setPen(QPen(QColor("#3b82f6"), 1.2, Qt.PenStyle.DashLine))
                p.setBrush(QColor(59, 130, 246, 28))
                p.drawRoundedRect(hr, 3, 3)

            for stroke in self.ann_manager.pages_annotations.get(i, []):
                stroke.render(p, QRectF(rect), pts)
            if self._current_stroke is not None and self._drawing_page == i:
                self._current_stroke.render(p, QRectF(rect), pts)
        p.end()

        mid_y = vy + vh // 3
        active_page = None
        for i, (top, w, h) in enumerate(self._tops):
            if top <= mid_y <= top + h:
                active_page = i
                break
        if active_page is None and visible:
            active_page = min(visible)
        if active_page is not None and active_page != self._current_page_idx:
            self._current_page_idx = active_page
            self.hud.set_page(active_page)
            self.pageChanged.emit(active_page)

        self._visible = visible
        if len(self._cache) > 30:
            for k in [k for k in self._cache if k not in visible]:
                del self._cache[k]
        QTimer.singleShot(0, self._prefetch)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit_mode:
            self._apply_fit()
        else:
            self._relayout()
        self._position_hud()

    def mousePressEvent(self, event):
        if self.inline_editor.isVisible():
            self.inline_editor.commit()

        if self.current_tool == ToolType.HAND:
            super().mousePressEvent(event)
            return

        if event.button() == Qt.MouseButton.LeftButton:
            page, pt, rect = self._screen_to_page(event.pos())
            if page is not None and pt is not None:
                if self.current_tool == ToolType.TEXT_EDIT:
                    found = self.text_manager.find_span_at(page, pt)
                    if found:
                        sp, existing_op = found
                        if existing_op:
                            op = TextEditOp(
                                span_id=existing_op.span_id,
                                page_index=page,
                                orig_bbox=existing_op.orig_bbox,
                                hit_bbox=existing_op.hit_bbox,
                                origin=existing_op.origin,
                                orig_text=existing_op.orig_text,
                                new_text=existing_op.new_text,
                                font_name=existing_op.font_name,
                                font_size=existing_op.font_size,
                                flags=existing_op.flags,
                                color=QColor(existing_op.color),
                                bg_color=existing_op.bg_color,
                                is_new=existing_op.is_new,
                            )
                        else:
                            img = self._cache.get(page, (None, None))[1]
                            bg = sample_background_color(img, self.doc.pagePointSize(page), sp.bbox)
                            op = TextEditOp(
                                span_id=sp.span_id,
                                page_index=page,
                                orig_bbox=sp.bbox,
                                hit_bbox=sp.bbox,
                                origin=sp.origin,
                                orig_text=sp.text,
                                new_text=sp.text,
                                font_name=sp.font_name,
                                font_size=sp.font_size,
                                flags=sp.flags,
                                color=QColor(sp.color),
                                bg_color=bg,
                                is_new=False,
                            )
                        sr = self._page_to_screen_rect(page, sp.bbox)
                        self.inline_editor.start_edit(op, sr, self.zoom * self._dpi_scale())
                        self.viewport().update()
                elif self.current_tool == ToolType.TEXT_ADD:
                    fsize = 13.0
                    bbox = QRectF(pt.x(), pt.y() - fsize, 110.0, fsize * 1.3)
                    img = self._cache.get(page, (None, None))[1]
                    bg = sample_background_color(img, self.doc.pagePointSize(page), bbox)
                    op = TextEditOp(
                        span_id=self.text_manager.next_new_id(page),
                        page_index=page,
                        orig_bbox=bbox,
                        hit_bbox=bbox,
                        origin=pt,
                        orig_text="",
                        new_text="New text",
                        font_name="Helvetica",
                        font_size=fsize,
                        flags=0,
                        color=QColor(self.current_color),
                        bg_color=bg,
                        is_new=True,
                    )
                    sr = self._page_to_screen_rect(page, bbox)
                    self.inline_editor.start_edit(op, sr, self.zoom * self._dpi_scale())
                elif self.current_tool == ToolType.ERASER:
                    if self.ann_manager.erase_at(page, pt):
                        self._undo_sources.append("ann")
                        self._redo_sources.clear()
                        self.dirtyChanged.emit(True)
                        self.viewport().update()
                elif self.current_tool in (ToolType.PEN, ToolType.HIGHLIGHTER):
                    self._drawing_page = page
                    self._current_stroke = AnnotationStroke(
                        tool=self.current_tool,
                        page_index=page,
                        points=[pt],
                        color=self.current_color,
                        width=self.current_width,
                        opacity=self.current_opacity,
                    )
                    self.viewport().update()
                elif self.current_tool == ToolType.RECTANGLE:
                    self._drawing_page = page
                    self._start_pt = pt
                    self._current_stroke = AnnotationStroke(
                        tool=self.current_tool,
                        page_index=page,
                        color=self.current_color,
                        width=self.current_width,
                        opacity=self.current_opacity,
                        rect=QRectF(pt, pt),
                    )
                    self.viewport().update()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.current_tool == ToolType.TEXT_EDIT and not self.inline_editor.isVisible():
            page, pt, _ = self._screen_to_page(event.pos())
            new_hover = None
            if page is not None and pt is not None:
                found = self.text_manager.find_span_at(page, pt)
                if found:
                    new_hover = found[0]
            if new_hover != self._hover_span:
                self._hover_span = new_hover
                self.viewport().setCursor(
                    Qt.CursorShape.IBeamCursor if new_hover else Qt.CursorShape.ArrowCursor
                )
                self.viewport().update()
            event.accept()
            return

        if self.current_tool == ToolType.HAND:
            super().mouseMoveEvent(event)
            return

        if self._current_stroke is not None and self._drawing_page is not None:
            page_i = self._drawing_page
            if 0 <= page_i < len(self._tops):
                top, w, h = self._tops[page_i]
                vy = self.verticalScrollBar().value()
                vw = self.viewport().width()
                xoff = max((vw - self._total_w) / 2, 0) - self.horizontalScrollBar().value()
                rect = QRect(round(xoff + (self._total_w - w) / 2), round(top - vy), round(w), round(h))
                pts = self.doc.pagePointSize(page_i)
                if pts.width() > 0 and pts.height() > 0:
                    pt_x = (event.pos().x() - rect.x()) / max(rect.width(), 1) * pts.width()
                    pt_y = (event.pos().y() - rect.y()) / max(rect.height(), 1) * pts.height()
                    curr_pt = QPointF(pt_x, pt_y)
                    if self.current_tool == ToolType.RECTANGLE and self._start_pt:
                        x = min(self._start_pt.x(), curr_pt.x())
                        y = min(self._start_pt.y(), curr_pt.y())
                        rw = abs(curr_pt.x() - self._start_pt.x())
                        rh = abs(curr_pt.y() - self._start_pt.y())
                        self._current_stroke.rect = QRectF(x, y, rw, rh)
                    else:
                        self._current_stroke.points.append(curr_pt)
                    self.viewport().update()
            event.accept()
        elif self.current_tool == ToolType.ERASER and (event.buttons() & Qt.MouseButton.LeftButton):
            page, pt, _ = self._screen_to_page(event.pos())
            if page is not None and pt is not None:
                if self.ann_manager.erase_at(page, pt):
                    self._undo_sources.append("ann")
                    self._redo_sources.clear()
                    self.dirtyChanged.emit(True)
                    self.viewport().update()
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.current_tool == ToolType.HAND:
            super().mouseReleaseEvent(event)
            return

        if event.button() == Qt.MouseButton.LeftButton and self._current_stroke is not None:
            added = False
            if self.current_tool == ToolType.RECTANGLE and self._current_stroke.rect:
                if self._current_stroke.rect.width() > 2 or self._current_stroke.rect.height() > 2:
                    self.ann_manager.add_stroke(self._current_stroke)
                    added = True
            elif len(self._current_stroke.points) > 1:
                self.ann_manager.add_stroke(self._current_stroke)
                added = True

            if added:
                self._undo_sources.append("ann")
                self._redo_sources.clear()
                self.dirtyChanged.emit(True)

            self._current_stroke = None
            self._drawing_page = None
            self._start_pt = None
            self.viewport().update()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoomin(
                1.1 if event.angleDelta().y() > 0 else 1 / 1.1,
                anchor=event.position(),
            )
            event.accept()
            return

        bar = self.verticalScrollBar()
        pd = event.pixelDelta().y()
        if pd != 0:
            delta = pd * self.touch_speed
        else:
            delta = event.angleDelta().y() / 120 * 100 * self.mouse_speed

        if not self.smooth_scroll:
            self.scroll_timer.stop()
            bar.setValue(bar.value() - round(delta))
            event.accept()
            return

        if not self.scroll_timer.isActive():
            self._pos = float(bar.value())
            self.target_scroll = self._pos
            self._clock.start()
        self.target_scroll = max(
            bar.minimum(),
            min(self.target_scroll - delta, bar.maximum()),
        )
        self.scroll_timer.start()
        event.accept()

    def animate_scroll(self):
        bar = self.verticalScrollBar()
        dt = min(self._clock.restart(), 50)
        diff = self.target_scroll - self._pos
        if abs(diff) < 0.5:
            bar.setValue(round(self.target_scroll))
            self.scroll_timer.stop()
            return
        self._pos += diff * (1 - math.exp(-dt / self.smooth_time))
        self._pos = max(float(bar.minimum()), min(self._pos, float(bar.maximum())))
        bar.setValue(round(self._pos))

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.NativeGesture:
            if event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture:
                factor = 1.0 + event.value()
                if factor > 0:
                    self.zoomin(factor, anchor=event.position())
                event.accept()
                return True
        return super().viewportEvent(event)