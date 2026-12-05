import os

from PySide6.QtCore import Qt, QSettings, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QStackedWidget, QFileDialog,
    QMessageBox, QFrame, QButtonGroup, QDialog, QGraphicsDropShadowEffect
)
from pypdf import PdfReader

from pdf_ops import (
    merge_pdf, split_pdf, split_pdf_at_page,
    split_pdf_by_cut_points, split_pdf_by_ranges, convert_imagestopdf,
)
from split_dialog import SplitDialog


# -------------------------------------------------------------
# Design tokens
# -------------------------------------------------------------
BG = "#0f0f12"
SURFACE = "#18181b"
CARD = "#1f1f23"
BORDER = "#2a2a2f"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
TEXT_PRIMARY = "#f3f4f6"
TEXT_SECONDARY = "#a1a1aa"
TEXT_MUTED = "#71717a"


def shadow(blur=20, offset_y=6, color="#000000", alpha=60):
    s = QGraphicsDropShadowEffect()
    s.setBlurRadius(blur)
    c = QColor(color)
    c.setAlpha(alpha)
    s.setColor(c)
    s.setOffset(0, offset_y)
    return s


class ToolCard(QFrame):
    """Modern tool card with subtle hover lift and accent border on active."""
    clicked = Signal()

    def __init__(self, title_text, desc_text, action_text="Go", parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(110)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.setStyleSheet(f"""
            ToolCard {{
                background-color: {CARD};
                border: 1px solid {BORDER};
                border-radius: 14px;
            }}
            ToolCard:hover {{
                background-color: #26262b;
                border: 1px solid {ACCENT};
            }}
            QLabel#Title {{
                color: {TEXT_PRIMARY};
                font-size: 15px;
                font-weight: 700;
                background: transparent;
            }}
            QLabel#Desc {{
                color: {TEXT_SECONDARY};
                font-size: 12.5px;
                line-height: 1.4;
                background: transparent;
            }}
            QPushButton#ActionBtn {{
                background-color: {ACCENT};
                color: #ffffff;
                font-size: 12px;
                font-weight: 700;
                padding: 7px 16px;
                border-radius: 8px;
                border: none;
            }}
            QPushButton#ActionBtn:hover {{
                background-color: {ACCENT_HOVER};
            }}
        """)

        self.setGraphicsEffect(shadow(blur=14, offset_y=4))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 14, 16, 14)
        layout.setSpacing(14)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(4)

        title_lbl = QLabel(title_text, self)
        title_lbl.setObjectName("Title")
        desc_lbl = QLabel(desc_text, self)
        desc_lbl.setObjectName("Desc")
        desc_lbl.setWordWrap(True)

        text_layout.addWidget(title_lbl)
        text_layout.addWidget(desc_lbl)
        layout.addLayout(text_layout, 1)

        btn = QPushButton(action_text, self)
        btn.setObjectName("ActionBtn")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.clicked.emit)
        layout.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
        else:
            super().mousePressEvent(event)


class EmptyState(QFrame):
    def __init__(self, title, subtitle, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            QFrame {{ background-color: transparent; }}
            QLabel {{ color: {TEXT_SECONDARY}; background: transparent; }}
        """)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(8)

        t = QLabel(title, self)
        t.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {TEXT_PRIMARY};")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)

        s = QLabel(subtitle, self)
        s.setStyleSheet(f"font-size: 12px; color: {TEXT_MUTED};")
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s.setWordWrap(True)

        layout.addWidget(t)
        layout.addWidget(s)


class HomePage(QWidget):
    openRequested = Signal()
    pdfSelected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.setStyleSheet(f"HomePage {{ background-color: {BG}; }}")

        self.settings = QSettings("rt-PDF", "rt-PDF")
        self.recent_files = self.settings.value("recentFiles", [], type=list)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(32, 28, 32, 28)
        main_layout.setSpacing(24)

        # ---------- Header ----------
        header = QFrame()
        header.setFixedHeight(72)
        header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        header.setStyleSheet(f"QFrame {{ background-color: transparent; }}")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(16)

        title = QLabel("rt-PDF", self)
        title.setStyleSheet(f"font-size: 26px; font-weight: 800; color: {TEXT_PRIMARY}; background: transparent;")
        header_layout.addWidget(title)

        subtitle = QLabel("Lightweight PDF reader, editor & toolkit for Linux", self)
        subtitle.setStyleSheet(f"font-size: 12.5px; color: {TEXT_MUTED}; background: transparent;")
        header_layout.addWidget(subtitle)

        header_layout.addStretch()

        open_btn = QPushButton("Open PDF", self)
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.setFixedHeight(38)
        open_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {ACCENT};
                color: #ffffff;
                font-size: 13px;
                font-weight: 700;
                padding: 0 20px;
                border-radius: 10px;
                border: none;
            }}
            QPushButton:hover {{ background-color: {ACCENT_HOVER}; }}
        """)
        open_btn.clicked.connect(self.openRequested.emit)
        header_layout.addWidget(open_btn)

        main_layout.addWidget(header)

        # ---------- Nav tabs ----------
        nav = QFrame()
        nav.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        nav.setStyleSheet(f"QFrame {{ background-color: transparent; }}")
        nav_layout = QHBoxLayout(nav)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(8)

        tab_style = f"""
            QPushButton {{
                background-color: {SURFACE};
                color: {TEXT_SECONDARY};
                font-size: 12.5px;
                font-weight: 600;
                padding: 7px 18px;
                border: 1px solid {BORDER};
                border-radius: 10px;
            }}
            QPushButton:hover {{
                background-color: #242429;
                color: {TEXT_PRIMARY};
                border: 1px solid #3d3d44;
            }}
            QPushButton:checked {{
                background-color: {ACCENT};
                color: #ffffff;
                border: 1px solid {ACCENT};
            }}
        """

        self.btn_recent_tab = QPushButton("Recent", self)
        self.btn_recent_tab.setCheckable(True)
        self.btn_recent_tab.setChecked(True)
        self.btn_recent_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_recent_tab.setStyleSheet(tab_style)

        self.btn_tools_tab = QPushButton("Tools", self)
        self.btn_tools_tab.setCheckable(True)
        self.btn_tools_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tools_tab.setStyleSheet(tab_style)

        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)
        self.tab_group.addButton(self.btn_recent_tab)
        self.tab_group.addButton(self.btn_tools_tab)

        self.btn_recent_tab.clicked.connect(lambda: self.sections.setCurrentIndex(0))
        self.btn_tools_tab.clicked.connect(lambda: self.sections.setCurrentIndex(1))

        nav_layout.addWidget(self.btn_recent_tab)
        nav_layout.addWidget(self.btn_tools_tab)
        nav_layout.addStretch()
        main_layout.addWidget(nav)

        # ---------- Stacked content ----------
        self.sections = QStackedWidget(self)

        # ---- Section 0: Recent Files ----
        recent_page = QWidget()
        recent_page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        recent_page.setStyleSheet(f"QWidget {{ background-color: transparent; }}")
        recent_layout = QVBoxLayout(recent_page)
        recent_layout.setContentsMargins(0, 6, 0, 0)
        recent_layout.setSpacing(12)

        recent_header = QHBoxLayout()
        recent_header.setContentsMargins(0, 0, 0, 4)
        recent_lbl = QLabel("Recent PDFs", self)
        recent_lbl.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 14px; font-weight: 800; background: transparent;")
        recent_header.addWidget(recent_lbl)
        recent_header.addStretch()
        recent_layout.addLayout(recent_header)

        self.file_list = QListWidget(recent_page)
        self.file_list.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.file_list.setStyleSheet(f"""
            QListWidget {{
                background-color: {SURFACE};
                border: 1px solid {BORDER};
                border-radius: 12px;
                outline: none;
                padding: 6px;
            }}
            QListWidget::item {{
                background-color: {CARD};
                color: {TEXT_PRIMARY};
                font-size: 13px;
                font-weight: 500;
                padding: 11px 16px;
                border-radius: 10px;
                margin-bottom: 7px;
                border: 1px solid transparent;
            }}
            QListWidget::item:hover {{
                background-color: #26262b;
                border: 1px solid #3d3d44;
                color: {TEXT_PRIMARY};
            }}
            QListWidget::item:selected {{
                background-color: {ACCENT};
                color: #ffffff;
                border: 1px solid {ACCENT};
            }}
        """)
        self.file_list.itemDoubleClicked.connect(self.open_selected_pdf)
        recent_layout.addWidget(self.file_list)
        self.sections.addWidget(recent_page)

        # ---- Section 1: PDF Tools ----
        tools_page = QWidget()
        tools_page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        tools_page.setStyleSheet(f"QWidget {{ background-color: transparent; }}")
        tools_layout = QVBoxLayout(tools_page)
        tools_layout.setContentsMargins(0, 6, 0, 0)
        tools_layout.setSpacing(12)

        tools_header = QHBoxLayout()
        tools_header.setContentsMargins(0, 0, 0, 4)
        tools_lbl = QLabel("PDF Tools", self)
        tools_lbl.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 14px; font-weight: 800; background: transparent;")
        tools_header.addWidget(tools_lbl)
        tools_header.addStretch()
        tools_layout.addLayout(tools_header)

        cards = [
            ("Merge PDFs", "Combine multiple PDFs into a single file.", "Merge Files", self.on_merge_clicked),
            ("Split PDF", "Split by page, ranges, or extract individual pages.", "Split File", self.on_split_clicked),
            ("Images to PDF", "Convert PNG, JPG, WebP images into a PDF.", "Convert Images", self.on_images_to_pdf_clicked),
        ]

        for title_text, desc_text, action_text, handler in cards:
            card = ToolCard(title_text, desc_text, action_text, tools_page)
            card.clicked.connect(handler)
            tools_layout.addWidget(card)

        tools_layout.addStretch()
        self.sections.addWidget(tools_page)

        main_layout.addWidget(self.sections, 1)

        self.refresh_recent_files()

    def refresh_recent_files(self):
        self.file_list.clear()
        self.recent_files = [p for p in self.recent_files if os.path.isfile(p)]
        self.settings.setValue("recentFiles", self.recent_files)

        if not self.recent_files:
            empty = EmptyState(
                "No recent PDFs",
                "Open a PDF to get started. Your recent files will appear here.",
                self,
            )
            self.file_list.addItem(QListWidgetItem())
            self.file_list.setItemWidget(self.file_list.item(0), empty)
            return

        for path in self.recent_files:
            item = QListWidgetItem(os.path.basename(path))
            item.setToolTip(path)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setSizeHint(item.sizeHint())
            self.file_list.addItem(item)

    def add_recent_file(self, path):
        if not path:
            return
        path = os.path.abspath(path)
        self.recent_files = [p for p in self.recent_files if p != path]
        self.recent_files.insert(0, path)
        self.recent_files = self.recent_files[:10]
        self.settings.setValue("recentFiles", self.recent_files)
        self.refresh_recent_files()

    def open_selected_pdf(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.pdfSelected.emit(path)

    def on_merge_clicked(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select PDF Files to Merge", "", "PDF Files (*.pdf)"
        )
        if not files or len(files) < 2:
            if files:
                QMessageBox.warning(self, "Merge PDFs", "Please select at least 2 PDF files.")
            return
        output_path, _ = QFileDialog.getSaveFileName(
            self, "Save Merged PDF As", "merged.pdf", "PDF Files (*.pdf)"
        )
        if not output_path:
            return
        if not output_path.lower().endswith(".pdf"):
            output_path += ".pdf"
        try:
            merge_pdf(files, output_path)
            self.add_recent_file(output_path)
            reply = QMessageBox.question(
                self, "Merge Successful",
                f"Successfully merged {len(files)} PDFs!\n\nOpen the merged PDF now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.pdfSelected.emit(output_path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to merge PDFs:\n{e}")

    def on_split_clicked(self):
        file, _ = QFileDialog.getOpenFileName(
            self, "Select PDF to Split", "", "PDF Files (*.pdf)"
        )
        if not file:
            return
        try:
            reader = PdfReader(file)
            total_pages = len(reader.pages)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not open PDF file:\n{e}")
            return
        if total_pages <= 1:
            QMessageBox.information(self, "Split PDF", "This PDF only has 1 page.")
            return
        dialog = SplitDialog(file, total_pages, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            mode, param, output_dir = dialog.get_split_parameters()
            try:
                if mode == "at_page":
                    generated = split_pdf_at_page(file, split_page=param, output_dir=output_dir)
                elif mode == "cut_points":
                    generated = split_pdf_by_cut_points(file, cut_points=param, output_dir=output_dir)
                elif mode == "ranges":
                    generated = split_pdf_by_ranges(file, page_ranges=param, output_dir=output_dir)
                else:
                    generated = split_pdf(file, output_dir=output_dir)
                if generated:
                    for g in generated:
                        self.add_recent_file(g)
                    reply = QMessageBox.question(
                        self, "Split Complete",
                        f"Successfully created {len(generated)} files in:\n{output_dir}\n\nOpen Part 1 now?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes,
                    )
                    if reply == QMessageBox.StandardButton.Yes:
                        self.pdfSelected.emit(generated[0])
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to split PDF:\n{e}")

    def on_images_to_pdf_clicked(self):
        images, _ = QFileDialog.getOpenFileNames(
            self, "Select Images to Convert", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp);;All Files (*)"
        )
        if not images:
            return
        output_path, _ = QFileDialog.getSaveFileName(
            self, "Save Converted PDF As", "converted_images.pdf", "PDF Files (*.pdf)"
        )
        if not output_path:
            return
        if not output_path.lower().endswith(".pdf"):
            output_path += ".pdf"
        try:
            convert_imagestopdf(images, output_path)
            self.add_recent_file(output_path)
            reply = QMessageBox.question(
                self, "Conversion Successful",
                f"Successfully converted {len(images)} images to PDF!\n\nOpen the new PDF now?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.pdfSelected.emit(output_path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to convert images:\n{e}")
