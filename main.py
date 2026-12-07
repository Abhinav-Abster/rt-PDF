import sys
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeySequence, QPalette, QColor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QFileDialog, QMessageBox,
    QStackedWidget, QSplitter, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QLineEdit, QSpinBox, QFrame, QSizePolicy
)

from homepage import HomePage
from smooth_pdf import SmoothPdfViewer
from annotation import ToolType
from sidebar import ThumbnailSidebar
from newui import DrawboardToolRail, ToolPopover


BG = "#0f0f12"
SURFACE = "#16161a"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
TEXT_PRIMARY = "#e5e5ea"
TEXT_SECONDARY = "#94a3b8"
BORDER = "#2a2a30"


class TabButton(QPushButton):
    closed = Signal(int)    # tab index
    MAX_WIDTH = 220

    def __init__(self, title, idx, parent=None):
        super().__init__(title, parent)
        self.idx = idx
        self.setCheckable(True)
        self.setFixedHeight(32)
        self.setMinimumWidth(80)
        self.setMaximumWidth(self.MAX_WIDTH)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        # Close (×) button inside the tab
        self.btn_close = QPushButton("×", self)
        self.btn_close.setFixedSize(20, 20)
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.setStyleSheet("""
            QPushButton {
                background: transparent; color: #a1a1aa; border: none;
                border-radius: 4px; font-size: 14px; font-weight: 700;
            }
            QPushButton:hover {
                background-color: #32323b; color: #f87171;
            }
        """)
        self.btn_close.clicked.connect(lambda: self.closed.emit(self.idx))

        # Lay out: title text on left, close × on right (no stretch)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 6, 0)
        lay.setSpacing(4)
        self.setText("")
        self._title_label = QLabel(self)
        self._title_label.setStyleSheet("color: #f3f4f6; font-size: 12.5px; font-weight: 600; background: transparent;")
        self._title_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        lay.addWidget(self._title_label, 0)
        lay.addWidget(self.btn_close, 0)

        self._set_elided_title(title)

    def _set_elided_title(self, title: str):
        fm = self.fontMetrics()
        available = self.MAX_WIDTH - 8 - 6 - 4 - 20 - 8  # margins + spacing + close btn + padding
        elided = fm.elidedText(title, Qt.TextElideMode.ElideRight, max(available, 40))
        self._title_label.setText(elided)
        self._title_label.setToolTip(title if elided != title else "")

    def setText(self, title):
        # Keep button text empty; update the title label instead
        if hasattr(self, '_title_label'):
            self._set_elided_title(title)
        else:
            super().setText(title)


class Tabbar(QFrame):
    tabSelected = Signal(int)
    tabCloseRequested = Signal(int)
    newTabRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.btn_new = QPushButton(" + ", self)
        self.tab_buttons = []

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(2)
        lay.addWidget(self.btn_new)
        lay.addStretch()

        self.btn_new.clicked.connect(self.newTabRequested.emit)
        self.btn_new.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new.setFixedSize(32, 32)
        self.btn_new.setStyleSheet("""
            QPushButton {
                background-color: #23232a; color: #f3f4f6;
                border: 1px solid #3f3f46; border-radius: 8px;
                font-size: 16px; font-weight: 700;
            }
            QPushButton:hover {
                background-color: #3b82f6; color: #ffffff;
            }
        """)


class ViewerPage(QWidget):
    openRequested = Signal()
    saveRequested = Signal()
    saveAsRequested = Signal()
    homeRequested = Signal()
    dirtyChanged = Signal(bool)
    titleChanged = Signal()
    def __init__(self, parent=None):
        super().__init__(parent)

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
        self.btn_back_home.clicked.connect(self.homeRequested.emit)
        h_layout.addWidget(self.btn_back_home)

        self.btn_sidebar = QPushButton("Pages", self)
        self.btn_sidebar.setObjectName("HeaderBtn")
        self.btn_sidebar.setCheckable(True)
        self.btn_sidebar.setChecked(True)
        self.btn_sidebar.setToolTip("Toggle Pages Sidebar (F4)")
        self.btn_sidebar.setCursor(Qt.CursorShape.PointingHandCursor)
        h_layout.addWidget(self.btn_sidebar)

        self.doc_title = QLabel("Untitled", self)
        self.doc_title.setObjectName("HeaderTitle")
        h_layout.addSpacing(8)
        h_layout.addWidget(self.doc_title)

        h_layout.addStretch()

        self.btn_open = QPushButton("Open", self)
        self.btn_open.setObjectName("HeaderBtn")
        self.btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open.clicked.connect(self.openRequested.emit)
        h_layout.addWidget(self.btn_open)

        self.btn_smooth = QPushButton("Smooth", self)
        self.btn_smooth.setObjectName("HeaderBtn")
        self.btn_smooth.setCheckable(True)
        self.btn_smooth.setChecked(True)
        self.btn_smooth.setToolTip("Toggle Smooth Scrolling")
        self.btn_smooth.setCursor(Qt.CursorShape.PointingHandCursor)
        h_layout.addWidget(self.btn_smooth)

        self.btn_save_as = QPushButton("Save As", self)
        self.btn_save_as.setObjectName("HeaderBtn")
        self.btn_save_as.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_as.clicked.connect(self.saveAsRequested.emit)
        h_layout.addWidget(self.btn_save_as)

        self.btn_header_save = QPushButton("Save", self)
        self.btn_header_save.setObjectName("SaveBtn")
        self.btn_header_save.setToolTip("Save PDF text edits & annotations (Ctrl+S)")
        self.btn_header_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_header_save.clicked.connect(self.saveRequested.emit)
        h_layout.addWidget(self.btn_header_save)

        # ---------- Viewer Workspace ----------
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

        # Floating Tool Properties Popover
        self.tool_popover = ToolPopover(self.viewer_page)
        self.tool_popover.colorChanged.connect(self.viewer.set_color)
        self.tool_popover.widthChanged.connect(self.viewer.set_stroke_width)
        self.tool_popover.opacityChanged.connect(self.viewer.set_opacity)

        self.tool_rail.toolSelected.connect(self._on_tool_selected)
        self.tool_rail.popoverRequested.connect(self._toggle_popover)
        self.tool_rail.presetSelected.connect(self._on_preset_selected)
        self.tool_rail.undoRequested.connect(self.viewer.undo)
        self.tool_rail.redoRequested.connect(self.viewer.redo)

        # Internal wiring
        self.sidebar.pageSelected.connect(self.viewer.scroll_to_page)
        self.sidebar.visibilityToggled.connect(self.btn_sidebar.setChecked)
        self.viewer.pageChanged.connect(self.sidebar.set_current_page)
        self.viewer.dirtyChanged.connect(self.dirtyChanged.emit)
        self.viewer.pageChanged.connect(lambda _: self.titleChanged.emit())

        # Page layout
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.viewer_page)

    def _on_tool_selected(self, tool):
        self.viewer.set_tool(tool)

    def _toggle_popover(self):
        if self.tool_popover.isVisible():
            self.tool_popover.hide()
        else:
            self.tool_popover.show()
            self.tool_popover.raise_()

    def _on_preset_selected(self, tool, color, width, opacity):
        self.viewer.apply_preset(tool, color, width, opacity)
        self.tool_popover.sync_values(color, width, opacity)


class PDFReader(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("rt-PDF")
        self.resize(1200, 780)
        self.setAcceptDrops(True)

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

        # Tab state
        self.tabs = []            # list of dicts: {id, title, path, widget, is_home, dirty}
        self._tab_actions = []    # Alt+1..9 QActions

        # Central layout: tabbar on top, stacked content below
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.tabbar = Tabbar(self)
        self.tabbar.setFixedHeight(40)
        self.tabbar.setStyleSheet(f"""
            Tabbar {{
                background-color: {SURFACE};
                border-bottom: 1px solid {BORDER};
            }}
        """)
        root.addWidget(self.tabbar)

        self.pages = QStackedWidget()
        root.addWidget(self.pages, 1)

        # Wire tabbar
        self.tabbar.newTabRequested.connect(self.new_tab)

        # Start with one home tab
        self.add_tab(is_home=True)

        # Legacy key bindings (non-tab)
        self._bind_action("Sidebar", QKeySequence("F4"), lambda: self._toggle_active_sidebar())
        self._bind_action("Zoom In", QKeySequence.StandardKey.ZoomIn, self.zoomin)
        self._bind_action("Zoom Out", QKeySequence.StandardKey.ZoomOut, self.zoomout)
        self._bind_action("Fit Width", QKeySequence("Ctrl+0"), self.fit_to_width)
        self._bind_action("Undo", QKeySequence.StandardKey.Undo, self.undo_active)
        self._bind_action("Redo", QKeySequence.StandardKey.Redo, self.redo_active)
    def _bind_action(self, name: str, seq, slot):
        act = QAction(name, self)
        act.setShortcut(seq)
        act.triggered.connect(slot)
        self.addAction(act)
        return act


    # ---------- Tab Management ----------

    def add_tab(self, is_home=True, path=None):
        idx = len(self.tabs)
        if is_home:
            widget = HomePage(self)
            widget.openRequested.connect(lambda: self.open_pdf_in_current_tab())
            widget.pdfSelected.connect(lambda p: self.open_pdf_in_current_tab(p))
            self.tabs.append({
                "id": idx, "title": "Home", "path": None,
                "widget": widget, "is_home": True, "dirty": False,
            })
        else:
            widget = ViewerPage(self)
            widget.openRequested.connect(lambda: self.open_pdf_in_current_tab())
            widget.saveRequested.connect(lambda: self.save_pdf_current_tab())
            widget.saveAsRequested.connect(lambda: self.save_as_pdf_current_tab())
            widget.homeRequested.connect(lambda: self.show_home_in_current_tab(widget))
            widget.dirtyChanged.connect(lambda dirty: self._on_tab_dirty(widget, dirty))
            widget.titleChanged.connect(lambda: self._refresh_tab_title(widget))

            if path and os.path.isfile(path):
                viewer = widget.viewer
                if not viewer.load(path):
                    QMessageBox.warning(self, "Error", "Can't open PDF.")
                    return
                self.tabs.append({
                    "id": idx, "title": os.path.basename(path), "path": path,
                    "widget": widget, "is_home": False, "dirty": False,
                })
                widget.sidebar.load_document(viewer.doc)
            else:
                widget = HomePage(self)
                widget.openRequested.connect(lambda: self.open_pdf_in_current_tab())
                widget.pdfSelected.connect(lambda p: self.open_pdf_in_current_tab(p))
                self.tabs.append({
                    "id": idx, "title": "Home", "path": None,
                    "widget": widget, "is_home": True, "dirty": False,
                })

        self.pages.addWidget(widget)

        btn = TabButton(self.tabs[-1]["title"], idx, self)
        btn.clicked.connect(lambda _, i=idx: self.switch_tab(i))
        btn.closed.connect(lambda: self.close_tab(idx))
        self.tabbar.tab_buttons.append(btn)
        self.tabbar.layout().insertWidget(self.tabbar.layout().count() - 1, btn)

        self.switch_tab(idx)
        self._rebind_tab_shortcuts()

    def switch_tab(self, idx):
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        self.pages.setCurrentWidget(tab["widget"])

        for i, t in enumerate(self.tabs):
            self.tabbar.tab_buttons[i].setChecked(i == idx)

        self._refresh_tab_title(tab)
        self._rebind_tab_shortcuts()

        if not tab["is_home"]:
            tab["widget"].viewer.viewport().setFocus()

    def close_tab(self, idx):
        if len(self.tabs) <= 1:
            return  # never close the last tab

        tab = self.tabs[idx]
        if tab["dirty"]:
            reply = QMessageBox.question(
                self, "Unsaved Changes",
                "This tab has unsaved changes. Close anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        widget = tab["widget"]
        self.pages.removeWidget(widget)
        widget.deleteLater()

        btn = self.tabbar.tab_buttons[idx]
        self.tabbar.layout().removeWidget(btn)
        btn.deleteLater()
        self.tabbar.tab_buttons.pop(idx)
        self.tabs.pop(idx)

        for i, t in enumerate(self.tabs):
            self.tabbar.tab_buttons[i].idx = i

        new_idx = min(idx, len(self.tabs) - 1)
        self.switch_tab(new_idx)
        self._rebind_tab_shortcuts()

    def new_tab(self):
        self.add_tab(is_home=True)

    def _rebind_tab_shortcuts(self):
        for act in self._tab_actions:
            try:
                act.triggered.disconnect()
            except TypeError:
                pass
            self.removeAction(act)
        self._tab_actions = []

        for i in range(len(self.tabs)):
            act = QAction(f"Tab {i+1}", self)
            act.setShortcut(QKeySequence(f"Alt+{i+1}"))
            act.triggered.connect(lambda _, i=i: self.switch_tab(i))
            self.addAction(act)
            self._tab_actions.append(act)

    def _refresh_tab_title(self, widget):
        for i, tab in enumerate(self.tabs):
            if tab["widget"] is widget:
                title = tab["title"] if tab["title"] else "Home"
                if tab["dirty"]:
                    title += " \u2022"
                self.tabbar.tab_buttons[i].setText(title)
                self.setWindowTitle(f"rt-PDF - {title}")
                break

    def _on_tab_dirty(self, widget, dirty):
        for tab in self.tabs:
            if tab["widget"] is widget:
                tab["dirty"] = dirty
                self._refresh_tab_title(widget)
                break

    def _toggle_active_sidebar(self):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        if not tab["is_home"]:
            btn = tab["widget"].btn_sidebar
            btn.toggle()

    def _convert_home_to_viewer(self, idx, path):
        old_tab = self.tabs[idx]
        old_widget = old_tab["widget"]
        self.pages.removeWidget(old_widget)
        old_widget.deleteLater()

        widget = ViewerPage(self)
        widget.openRequested.connect(lambda: self.open_pdf_in_current_tab())
        widget.saveRequested.connect(lambda: self.save_pdf_current_tab())
        widget.saveAsRequested.connect(lambda: self.save_as_pdf_current_tab())
        widget.homeRequested.connect(lambda: self.show_home_in_current_tab(widget))
        widget.dirtyChanged.connect(lambda dirty: self._on_tab_dirty(widget, dirty))
        widget.titleChanged.connect(lambda: self._refresh_tab_title(widget))

        viewer = widget.viewer
        if not viewer.load(path):
            QMessageBox.warning(self, "Error", "Can't open PDF.")
            self.add_tab(is_home=True)
            self.switch_tab(idx)
            return

        widget.sidebar.load_document(viewer.doc)
        self.tabs[idx] = {
            "id": idx, "title": os.path.basename(path), "path": path,
            "widget": widget, "is_home": False, "dirty": False,
        }
        self.pages.insertWidget(idx, widget)
        self.tabbar.tab_buttons[idx].setText(os.path.basename(path))
        self.switch_tab(idx)

    def _load_pdf_in_tab(self, tab, path):
        viewer = tab["widget"].viewer
        if not viewer.load(path):
            QMessageBox.warning(self, "Error", "Can't open PDF.")
            return
        tab["path"] = path
        tab["title"] = os.path.basename(path)
        tab["dirty"] = False
        tab["widget"].sidebar.load_document(viewer.doc)
        self._refresh_tab_title(tab["widget"])

    # ---------- File Operations (per current tab) ----------

    def open_pdf_in_current_tab(self, path=None):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]

        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Open PDF", "", "PDF Files (*.pdf)"
            )
        if not path:
            return

        if tab["is_home"]:
            self._convert_home_to_viewer(idx, path)
        else:
            self._load_pdf_in_tab(tab, path)

    def save_pdf_current_tab(self):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        if tab["is_home"] or not tab["path"]:
            return
        viewer = tab["widget"].viewer
        viewer.inline_editor.commit()
        if viewer.save_document(tab["path"]):
            tab["dirty"] = False
            self._refresh_tab_title(tab["widget"])
            QMessageBox.information(self, "Saved", "PDF text edits & annotations saved!")
        else:
            QMessageBox.warning(self, "Error", "Failed to save PDF.")

    def save_as_pdf_current_tab(self):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        if tab["is_home"]:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save PDF As", tab["path"] or "", "PDF Files (*.pdf)"
        )
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        viewer = tab["widget"].viewer
        if viewer.save_document(path):
            tab["path"] = path
            tab["title"] = os.path.basename(path)
            tab["dirty"] = False
            self.tabbar.tab_buttons[idx].setText(tab["title"])
            self._refresh_tab_title(tab["widget"])
            QMessageBox.information(
                self, "Saved",
                f"Saved successfully to:\n{os.path.basename(path)}",
            )
        else:
            QMessageBox.warning(self, "Error", "Failed to save PDF.")

    def show_home_in_current_tab(self, widget):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        if not tab["is_home"]:
            old_widget = tab["widget"]
            self.pages.removeWidget(old_widget)
            old_widget.deleteLater()

            home = HomePage(self)
            home.openRequested.connect(lambda: self.open_pdf_in_current_tab())
            home.pdfSelected.connect(lambda p: self.open_pdf_in_current_tab(p))
            self.tabs[idx] = {
                "id": idx, "title": "Home", "path": None,
                "widget": home, "is_home": True, "dirty": False,
            }
            self.pages.insertWidget(idx, home)
            self.tabbar.tab_buttons[idx].setText("Home")
            self.switch_tab(idx)

    def _on_tool_selected(self, tool: ToolType):
        # No-op at window level; ViewerPage handles its own tool rail
        pass

    def _on_preset_selected(self, tool: ToolType, color: QColor, width: float, opacity: float):
        # No-op at window level; ViewerPage handles its own presets
        pass

    def zoomin(self):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        if not tab["is_home"]:
            tab["widget"].viewer.zoomin(1.1)

    def zoomout(self):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        if not tab["is_home"]:
            tab["widget"].viewer.zoomout(1.1)

    def fit_to_width(self):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        if not tab["is_home"]:
            tab["widget"].viewer.fit_width()

    def undo_active(self):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        if not tab["is_home"]:
            tab["widget"].viewer.undo()

    def redo_active(self):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            return
        tab = self.tabs[idx]
        if not tab["is_home"]:
            tab["widget"].viewer.redo()

    def resizeEvent(self, event):
        super().resizeEvent(event)

    def keyPressEvent(self, event):
        idx = self.pages.currentIndex()
        if idx < 0 or idx >= len(self.tabs):
            super().keyPressEvent(event)
            return
        tab = self.tabs[idx]
        if tab["is_home"]:
            super().keyPressEvent(event)
            return
        viewer = tab["widget"].viewer
        if (
            not isinstance(QApplication.focusWidget(), (QLineEdit, QSpinBox))
            and not viewer.inline_editor.isVisible()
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
                tab["widget"].tool_rail.set_tool_checked(t)
                tab["widget"]._on_tool_selected(t)
                event.accept()
                return
            if k == Qt.Key.Key_A:
                tab["widget"]._toggle_popover()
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
                self.open_pdf_in_current_tab(path)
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
            window.open_pdf_in_current_tab(os.path.abspath(cli_path))

    sys.exit(app.exec())


if __name__ == "__main__":
    main()