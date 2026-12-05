import sys
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QPalette, QColor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QFileDialog, QMessageBox,
    QStackedWidget, QSplitter, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QSpinBox
)

from homepage import HomePage
from smooth_pdf import SmoothPdfViewer
from annotation import ToolType
from sidebar import ThumbnailSidebar
from drawboard_ui import DrawboardToolRail, ToolPopover


BG = "#0f0f12"
SURFACE = "#16161a"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
TEXT_PRIMARY = "#e5e5ea"
TEXT_SECONDARY = "#94a3b8"
BORDER = "#2a2a30"


class PDFReader(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("rt-PDF")
        self.resize(1200, 780)
        self.setAcceptDrops(True)
        self.current_pdf_path = None
        self._dirty = False

        self.setStyleSheet(f"""
            QMainWindow, QStackedWidget {{
                background-color: {BG};
                color: {TEXT_PRIMARY};
            }}
            QMessageBox {{
                background-color: {SURFACE};
            }}
            QMessageBox QLabel {{
                color: {TEXT_PRIMARY};
                font-size: 13px;
            }}
            QMessageBox QPushButton {{
                background-color: {ACCENT};
                color: #ffffff;
                font-size: 12px;
                font-weight: 600;
                padding: 6px 18px;
                border-radius: 6px;
                border: none;
            }}
            QMessageBox QPushButton:hover {{
                background-color: {ACCENT_HOVER};
            }}
            QDialog {{
                background-color: {SURFACE};
                color: {TEXT_PRIMARY};
            }}
        """)

        self.home = HomePage(self)
        self.viewer = SmoothPdfViewer(self)
        self.sidebar = ThumbnailSidebar(self)

        self.viewer_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.viewer_splitter.addWidget(self.sidebar)
        self.viewer_splitter.addWidget(self.viewer)
        self.viewer_splitter.setCollapsible(0, True)
        self.viewer_splitter.setCollapsible(1, False)
        self.viewer_splitter.setSizes([165, 980])
        self.viewer_splitter.setStyleSheet(f"""
            QSplitter::handle {{ background-color: {BORDER}; width: 1px; }}
            QSplitter::handle:hover {{ background-color: {ACCENT}; }}
        """)

        # ---------- Top App Bar ----------
        self.header = QWidget()
        self.header.setObjectName("Header")
        self.header.setFixedHeight(48)
        self.header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.header.setStyleSheet(f"""
            QWidget#Header {{
                background-color: {SURFACE};
                border-bottom: 1px solid {BORDER};
            }}
            QLabel#HeaderTitle {{
                color: {TEXT_PRIMARY};
                font-size: 14px;
                font-weight: 700;
                background: transparent;
            }}
            QPushButton#HeaderBtn {{
                background-color: transparent;
                color: {TEXT_SECONDARY};
                font-size: 12.5px;
                font-weight: 600;
                padding: 5px 12px;
                border-radius: 8px;
                border: 1px solid transparent;
            }}
            QPushButton#HeaderBtn:hover {{
                background-color: #23232a;
                color: {TEXT_PRIMARY};
                border: 1px solid {BORDER};
            }}
            QPushButton#HeaderBtn:checked {{
                background-color: #23232a;
                color: #ffffff;
                border: 1px solid #3f3f46;
            }}
            QPushButton#SaveBtn {{
                background-color: {ACCENT};
                color: #ffffff;
                font-size: 12.5px;
                font-weight: 700;
                padding: 5px 14px;
                border-radius: 8px;
                border: none;
            }}
            QPushButton#SaveBtn:hover {{
                background-color: {ACCENT_HOVER};
            }}
        """)

        h_layout = QHBoxLayout(self.header)
        h_layout.setContentsMargins(12, 0, 14, 0)
        h_layout.setSpacing(6)

        self.btn_back_home = QPushButton("← Home", self)
        self.btn_back_home.setObjectName("HeaderBtn")
        self.btn_back_home.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back_home.clicked.connect(self.show_home)
        h_layout.addWidget(self.btn_back_home)

        self.btn_sidebar = QPushButton("Pages", self)
        self.btn_sidebar.setObjectName("HeaderBtn")
        self.btn_sidebar.setCheckable(True)
        self.btn_sidebar.setChecked(True)
        self.btn_sidebar.setToolTip("Toggle Pages Sidebar (F4)")
        self.btn_sidebar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_sidebar.toggled.connect(self.toggle_sidebar)
        h_layout.addWidget(self.btn_sidebar)

        self.doc_title = QLabel("Untitled", self)
        self.doc_title.setObjectName("HeaderTitle")
        h_layout.addSpacing(8)
        h_layout.addWidget(self.doc_title)

        h_layout.addStretch()

        self.btn_open = QPushButton("Open", self)
        self.btn_open.setObjectName("HeaderBtn")
        self.btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open.clicked.connect(self.open_pdf)
        h_layout.addWidget(self.btn_open)

        self.btn_smooth = QPushButton("Smooth", self)
        self.btn_smooth.setObjectName("HeaderBtn")
        self.btn_smooth.setCheckable(True)
        self.btn_smooth.setChecked(True)
        self.btn_smooth.setToolTip("Toggle Smooth Scrolling")
        self.btn_smooth.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_smooth.toggled.connect(lambda c: setattr(self.viewer, "smooth_scroll", c))
        h_layout.addWidget(self.btn_smooth)

        self.btn_save_as = QPushButton("Save As", self)
        self.btn_save_as.setObjectName("HeaderBtn")
        self.btn_save_as.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_as.clicked.connect(self.save_as_pdf)
        h_layout.addWidget(self.btn_save_as)

        self.btn_header_save = QPushButton("Save", self)
        self.btn_header_save.setObjectName("SaveBtn")
        self.btn_header_save.setToolTip("Save PDF text edits & annotations (Ctrl+S)")
        self.btn_header_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_header_save.clicked.connect(self.save_pdf)
        h_layout.addWidget(self.btn_header_save)

        # ---------- Viewer Workspace: Splitter + Right Annotation Tool Rail ----------
        self.viewer_page = QWidget()
        viewer_layout = QVBoxLayout(self.viewer_page)
        viewer_layout.setContentsMargins(0, 0, 0, 0)
        viewer_layout.setSpacing(0)
        viewer_layout.addWidget(self.header, 0)

        workspace = QWidget(self.viewer_page)
        ws_layout = QHBoxLayout(workspace)
        ws_layout.setContentsMargins(0, 0, 0, 0)
        ws_layout.setSpacing(0)

        self.tool_rail = DrawboardToolRail(workspace)
        ws_layout.addWidget(self.viewer_splitter, 1)
        ws_layout.addWidget(self.tool_rail, 0)
        viewer_layout.addWidget(workspace, 1)

        # Floating Tool Properties Popover (opens inward to the left of the right rail)
        self.tool_popover = ToolPopover(self.viewer_page)
        self.tool_popover.colorChanged.connect(self.viewer.set_color)
        self.tool_popover.widthChanged.connect(self.viewer.set_stroke_width)
        self.tool_popover.opacityChanged.connect(self.viewer.set_opacity)

        self.tool_rail.toolSelected.connect(self._on_tool_selected)
        self.tool_rail.popoverRequested.connect(self._toggle_popover)
        self.tool_rail.presetSelected.connect(self._on_preset_selected)
        self.tool_rail.undoRequested.connect(self.viewer.undo)
        self.tool_rail.redoRequested.connect(self.viewer.redo)

        self.pages = QStackedWidget()
        self.pages.addWidget(self.home)
        self.pages.addWidget(self.viewer_page)
        self.setCentralWidget(self.pages)
        self.pages.setCurrentWidget(self.home)

        self.sidebar.pageSelected.connect(self.viewer.scroll_to_page)
        self.sidebar.visibilityToggled.connect(self.btn_sidebar.setChecked)
        self.viewer.pageChanged.connect(self.sidebar.set_current_page)
        self.viewer.dirtyChanged.connect(self._on_dirty_changed)
        self.home.openRequested.connect(self.open_pdf)
        self.home.pdfSelected.connect(self.open_recent_pdf)

        self._bind_action("Save", QKeySequence.StandardKey.Save, self.save_pdf)
        self._bind_action("Save As", QKeySequence.StandardKey.SaveAs, self.save_as_pdf)
        self._bind_action("Sidebar", QKeySequence("F4"), lambda: self.btn_sidebar.toggle())
        self._bind_action("Zoom In", QKeySequence.StandardKey.ZoomIn, self.zoomin)
        self._bind_action("Zoom Out", QKeySequence.StandardKey.ZoomOut, self.zoomout)
        self._bind_action("Fit Width", QKeySequence("Ctrl+0"), self.fit_to_width)
        self._bind_action("Undo", QKeySequence.StandardKey.Undo, self.viewer.undo)
        self._bind_action("Redo", QKeySequence.StandardKey.Redo, self.viewer.redo)

    def _bind_action(self, name: str, seq, slot):
        act = QAction(name, self)
        act.setShortcut(seq)
        act.triggered.connect(slot)
        self.addAction(act)
        return act

    def _on_tool_selected(self, tool: ToolType):
        self.viewer.set_tool(tool)
        if tool not in (ToolType.PEN, ToolType.HIGHLIGHTER, ToolType.RECTANGLE):
            self.tool_popover.hide()

    def _on_preset_selected(self, tool: ToolType, color: QColor, width: float, opacity: float):
        self.viewer.apply_preset(tool, color, width, opacity)
        self.tool_popover.sync_values(color, width, opacity)

    def _position_popover(self):
        x = max(
            12,
            self.viewer_page.width() - self.tool_rail.width() - self.tool_popover.width() - 10,
        )
        y = self.header.height() + 72
        self.tool_popover.move(x, y)

    def _toggle_popover(self):
        if self.tool_popover.isVisible():
            self.tool_popover.hide()
        else:
            self._position_popover()
            self.tool_popover.show()
            self.tool_popover.raise_()

    def _on_dirty_changed(self, dirty: bool):
        self._dirty = dirty
        self._refresh_title()

    def _refresh_title(self):
        if not self.current_pdf_path:
            self.doc_title.setText("Untitled")
            self.setWindowTitle("rt-PDF")
            return
        name = os.path.basename(self.current_pdf_path)
        dot = " •" if self._dirty else ""
        self.doc_title.setText(f"{name}{dot}")
        self.setWindowTitle(f"rt-PDF - {name}{dot}")

    def toggle_sidebar(self, checked: bool):
        self.sidebar.setVisible(checked)

    def zoomin(self):
        if self.pages.currentWidget() != self.home:
            self.viewer.zoomin(1.1)

    def zoomout(self):
        if self.pages.currentWidget() != self.home:
            self.viewer.zoomout(1.1)

    def fit_to_width(self):
        if self.pages.currentWidget() != self.home:
            self.viewer.fit_width()

    def show_home(self):
        self.viewer.inline_editor.commit()
        self.tool_popover.hide()
        self.current_pdf_path = None
        self._dirty = False
        self.home.refresh_recent_files()
        self.pages.setCurrentWidget(self.home)
        self._refresh_title()

    def open_pdf(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open PDF", "", "PDF Files (*.pdf)"
        )
        if path:
            self.open_recent_pdf(path)

    def open_recent_pdf(self, path: str):
        if not os.path.isfile(path):
            QMessageBox.warning(self, "File Not Found", "This PDF no longer exists.")
            self.home.refresh_recent_files()
            return
        if not self.viewer.load(path):
            QMessageBox.warning(self, "Error", "Can't open PDF.")
            return
        self.home.add_recent_file(path)
        self.current_pdf_path = path
        self._dirty = False
        self.sidebar.load_document(self.viewer.doc)
        self._refresh_title()
        self.pages.setCurrentWidget(self.viewer_page)

    def save_pdf(self):
        if not self.current_pdf_path:
            return
        if self.viewer.save_document(self.current_pdf_path):
            self.sidebar.load_document(self.viewer.doc)
            self._dirty = False
            self._refresh_title()
            QMessageBox.information(self, "Saved", "PDF text edits and annotations saved!")
        else:
            QMessageBox.warning(self, "Error", "Failed to save PDF.")

    def save_as_pdf(self):
        if not self.current_pdf_path:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save PDF As", self.current_pdf_path, "PDF Files (*.pdf)"
        )
        if path:
            if not path.lower().endswith(".pdf"):
                path += ".pdf"
            if self.viewer.save_document(path):
                self.current_pdf_path = path
                self.home.add_recent_file(path)
                self.sidebar.load_document(self.viewer.doc)
                self._dirty = False
                self._refresh_title()
                QMessageBox.information(
                    self, "Saved",
                    f"Saved successfully to:\n{os.path.basename(path)}",
                )
            else:
                QMessageBox.warning(self, "Error", "Failed to save PDF.")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "tool_popover") and self.tool_popover.isVisible():
            self._position_popover()

    def keyPressEvent(self, event):
        if (
            self.pages.currentWidget() == self.viewer_page
            and not isinstance(QApplication.focusWidget(), (QLineEdit, QSpinBox))
            and not self.viewer.inline_editor.isVisible()
        ):
            k = event.key()
            mapping = {
                Qt.Key.Key_Escape: ToolType.HAND,
                Qt.Key.Key_T: ToolType.TEXT_EDIT,
                Qt.Key.Key_P: ToolType.PEN,
                Qt.Key.Key_H: ToolType.HIGHLIGHTER,
                Qt.Key.Key_E: ToolType.ERASER,
                Qt.Key.Key_R: ToolType.RECTANGLE,
            }
            if k in mapping:
                t = mapping[k]
                self.tool_rail.set_tool_checked(t)
                self._on_tool_selected(t)
                event.accept()
                return
            if k == Qt.Key.Key_A:
                self._toggle_popover()
                event.accept()
                return
        super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith(".pdf"):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".pdf") and os.path.isfile(path):
                self.open_recent_pdf(path)
                event.acceptProposedAction()
                return


def main():
    app = QApplication(sys.argv)
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(TEXT_PRIMARY))
    palette.setColor(QPalette.ColorRole.Base, QColor(SURFACE))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#1e1e22"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#27272a"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Text, QColor(TEXT_PRIMARY))
    palette.setColor(QPalette.ColorRole.Button, QColor("#222226"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT_PRIMARY))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    app.setPalette(palette)

    window = PDFReader()
    window.show()

    if len(sys.argv) > 1:
        cli_path = sys.argv[1]
        if os.path.isfile(cli_path):
            window.open_recent_pdf(os.path.abspath(cli_path))

    sys.exit(app.exec())


if __name__ == "__main__":
    main()