import os

from PySide6.QtCore import Qt, QSettings, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QStackedWidget, QFileDialog, QMessageBox,
    QFrame, QButtonGroup, QDialog, QGraphicsDropShadowEffect, QLineEdit,
    QComboBox, QRadioButton, QScrollArea
)
from pypdf import PdfReader

from pdf_ops import (
    merge_pdf, split_pdf, split_pdf_at_page,
    split_pdf_by_cut_points, split_pdf_by_ranges, convert_imagestopdf,
    compress_pdf, compress_pdf_to_target, rotate_pdf, extract_or_delete_pages,
    pdf_to_images, protect_pdf, unlock_pdf,
)
from split_dialog import SplitDialog





BG = "#0f0f12"
SURFACE = "#16161b"
CARD = "#1d1d23"
BORDER = "#2a2a32"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
TEXT_PRIMARY = "#f3f4f6"
TEXT_SECONDARY = "#a1a1aa"
TEXT_MUTED = "#71717a"


def shadow(blur=18, offset_y=4, color="#000000", alpha=65):
    s = QGraphicsDropShadowEffect()
    s.setBlurRadius(blur)
    c = QColor(color)
    c.setAlpha(alpha)
    s.setColor(c)
    s.setOffset(0, offset_y)
    return s


def _fmt_size(num_bytes: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num_bytes < 1024.0:
            return f"{num_bytes:.1f} {unit}" if unit != "B" else f"{int(num_bytes)} B"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} TB"


class ToolCard(QFrame):
    """Drawboard-inspired compact tool card with badge, title, description & CTA."""
    clicked = Signal()

    def __init__(self, badge_text, badge_color, title_text, desc_text, action_text="Open", parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(112)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.setStyleSheet(f"""
            ToolCard {{
                background-color: {CARD};
                border: 1px solid {BORDER};
                border-radius: 14px;
            }}
            ToolCard:hover {{
                background-color: #24242c;
                border: 1px solid {ACCENT};
            }}
            QLabel#Badge {{
                background-color: {badge_color};
                color: #ffffff;
                font-size: 11px;
                font-weight: 800;
                border-radius: 8px;
                padding: 4px 8px;
            }}
            QLabel#Title {{
                color: {TEXT_PRIMARY};
                font-size: 14.5px;
                font-weight: 700;
                background: transparent;
            }}
            QLabel#Desc {{
                color: {TEXT_SECONDARY};
                font-size: 12px;
                background: transparent;
            }}
            QPushButton#ActionBtn {{
                background-color: #272730;
                color: {TEXT_PRIMARY};
                font-size: 11.5px;
                font-weight: 700;
                padding: 6px 12px;
                border-radius: 8px;
                border: 1px solid {BORDER};
            }}
            QPushButton#ActionBtn:hover {{
                background-color: {ACCENT};
                border-color: {ACCENT};
                color: #ffffff;
            }}
        """)
        self.setGraphicsEffect(shadow(blur=12, offset_y=3))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        top = QHBoxLayout()
        badge = QLabel(badge_text, self)
        badge.setObjectName("Badge")
        top.addWidget(badge, 0)
        top.addStretch()

        btn = QPushButton(action_text, self)
        btn.setObjectName("ActionBtn")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.clicked.emit)
        top.addWidget(btn, 0)
        layout.addLayout(top)

        title_lbl = QLabel(title_text, self)
        title_lbl.setObjectName("Title")
        desc_lbl = QLabel(desc_text, self)
        desc_lbl.setObjectName("Desc")
        desc_lbl.setWordWrap(True)

        layout.addWidget(title_lbl)
        layout.addWidget(desc_lbl)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
        else:
            super().mousePressEvent(event)


class RecentFileRow(QFrame):
    """Rich card row inside Recent PDFs showing file metadata and quick actions."""
    openClicked = Signal(str)
    removeClicked = Signal(str)

    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        self.path = path
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            RecentFileRow {{
                background-color: {CARD};
                border: 1px solid {BORDER};
                border-radius: 12px;
            }}
            RecentFileRow:hover {{
                background-color: #25252d;
                border: 1px solid #3f3f4a;
            }}
        """)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(12)

        badge = QLabel("PDF", self)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(38, 38)
        badge.setStyleSheet("""
            background-color: rgba(239, 68, 68, 35);
            color: #f87171;
            border: 1px solid rgba(239, 68, 68, 90);
            border-radius: 9px;
            font-size: 11px;
            font-weight: 800;
        """)
        lay.addWidget(badge)

        info_col = QVBoxLayout()
        info_col.setSpacing(8)
        name_lbl = QLabel(os.path.basename(path), self)
        name_lbl.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 13.5px; font-weight: 700; background: transparent;")

        meta_parts = [_fmt_size(os.path.getsize(path))]
        try:
            meta_parts.insert(0, f"{len(PdfReader(path).pages)} pages")
        except Exception:
            pass
        meta_parts.append(os.path.dirname(path))

        meta_lbl = QLabel("  •  ".join(meta_parts), self)
        meta_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11.5px; background: transparent;")
        info_col.addWidget(name_lbl)
        info_col.addWidget(meta_lbl)
        lay.addLayout(info_col, 1)

        btn_open = QPushButton("Open", self)
        btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open.setStyleSheet(f"""
            QPushButton {{
                background-color: #272730; color: {TEXT_PRIMARY};
                border: 1px solid {BORDER}; border-radius: 8px;
                padding: 5px 14px; font-size: 12px; font-weight: 600;
            }}
            QPushButton:hover {{ background-color: {ACCENT}; border-color: {ACCENT}; color: #ffffff; }}
        """)
        btn_open.clicked.connect(lambda: self.openClicked.emit(self.path))
        lay.addWidget(btn_open)

        btn_rm = QPushButton("×", self)
        btn_rm.setFixedSize(26, 26)
        btn_rm.setToolTip("Remove from recent")
        btn_rm.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_rm.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {TEXT_MUTED};
                border: none; border-radius: 6px; font-size: 15px;
            }}
            QPushButton:hover {{ background-color: #32323b; color: #f87171; }}
        """)
        btn_rm.clicked.connect(lambda: self.removeClicked.emit(self.path))
        lay.addWidget(btn_rm)


class EmptyState(QFrame):
    def __init__(self, title, subtitle, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet("QFrame { background-color: transparent; }")
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(8)

        t = QLabel(title, self)
        t.setStyleSheet(f"font-size: 14px; font-weight: 700; color: {TEXT_PRIMARY}; background: transparent;")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)

        s = QLabel(subtitle, self)
        s.setStyleSheet(f"font-size: 12.5px; color: {TEXT_MUTED}; background: transparent;")
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s.setWordWrap(True)

        layout.addWidget(t)
        layout.addWidget(s)


class _ToolParamDialog(QDialog):
    """Lightweight themed dialog for tool options (Compress, Rotate, Pages, PDF->Img, Security)."""
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        self.setStyleSheet(f"""
            QDialog {{ background-color: {SURFACE}; color: {TEXT_PRIMARY}; }}
            QLabel {{ color: {TEXT_PRIMARY}; font-size: 13px; }}
            QLineEdit, QComboBox {{
                background-color: {CARD}; color: {TEXT_PRIMARY};
                border: 1px solid #3f3f46; border-radius: 8px;
                padding: 7px 10px; font-size: 13px;
            }}
            QLineEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
            QRadioButton {{ color: {TEXT_PRIMARY}; font-size: 13px; spacing: 8px; }}
            QPushButton#OkBtn {{
                background-color: {ACCENT}; color: #ffffff; border: none;
                border-radius: 8px; padding: 8px 18px; font-weight: 700;
            }}
            QPushButton#OkBtn:hover {{ background-color: {ACCENT_HOVER}; }}
            QPushButton#CancelBtn {{
                background-color: {CARD}; color: {TEXT_SECONDARY};
                border: 1px solid {BORDER}; border-radius: 8px; padding: 8px 16px;
            }}
        """)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(22, 20, 22, 20)
        self.body.setSpacing(12)

    def add_buttons(self, ok_text="Run"):
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton("Cancel", self)
        cancel.setObjectName("CancelBtn")
        cancel.clicked.connect(self.reject)
        ok = QPushButton(ok_text, self)
        ok.setObjectName("OkBtn")
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        self.body.addLayout(row)


class HomePage(QWidget):
    openRequested = Signal()
    pdfSelected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.setStyleSheet(f"HomePage {{ background-color: {BG}; }}")
        self.setStyleSheet(f"""
    HomePage {{ background-color: {BG}; }}
    QWidget {{ font-family: "GeistMono Nerd Font", "Inter", sans-serif; }}
""")

        self.settings = QSettings("rt-PDF", "rt-PDF")
        self.recent_files = self.settings.value("recentFiles", [], type=list)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(36, 28, 36, 28)
        main_layout.setSpacing(20)

        # ---------- Hero Header ----------
        hero = QFrame(self)
        hero.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        hero.setStyleSheet(f"""
            QFrame {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 #181820, stop:1 #151926);
                border: 1px solid {BORDER};
                border-radius: 16px;
            }}
        """)
        hero_lay = QHBoxLayout(hero)
        hero_lay.setContentsMargins(24, 20, 24, 20)
        hero_lay.setSpacing(16)

        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        title = QLabel("rt-PDF", hero)
        title.setStyleSheet(f"font-size: 26px; font-weight: 800; color: {TEXT_PRIMARY}; background: transparent; border: none;")
        subtitle = QLabel("Edit PDF text inline, annotate with smooth ink, and organize documents — drag & drop a PDF anywhere.", hero)
        subtitle.setStyleSheet(f"font-size: 12.5px; color: {TEXT_SECONDARY}; background: transparent; border: none;")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        hero_lay.addLayout(title_col, 1)

        quick_tools_btn = QPushButton("PDF Toolkit", hero)
        quick_tools_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        quick_tools_btn.setFixedHeight(40)
        quick_tools_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {CARD}; color: {TEXT_PRIMARY};
                font-size: 13px; font-weight: 600;
                padding: 0 18px; border-radius: 10px; border: 1px solid {BORDER};
            }}
            QPushButton:hover {{ border-color: {ACCENT}; background-color: #25252e; }}
        """)
        quick_tools_btn.clicked.connect(lambda: (self.btn_tools_tab.setChecked(True), self.sections.setCurrentIndex(1)))
        hero_lay.addWidget(quick_tools_btn)

        open_btn = QPushButton("Open PDF", hero)
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.setFixedHeight(40)
        open_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {ACCENT}; color: #ffffff;
                font-size: 13px; font-weight: 700;
                padding: 0 22px; border-radius: 10px; border: none;
            }}
            QPushButton:hover {{ background-color: {ACCENT_HOVER}; }}
        """)
        open_btn.clicked.connect(self.openRequested.emit)
        hero_lay.addWidget(open_btn)
        main_layout.addWidget(hero)

        # ---------- Nav Tabs + Search ----------
        nav_row = QHBoxLayout()
        nav_row.setSpacing(8)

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
            QPushButton:hover {{ background-color: #242429; color: {TEXT_PRIMARY}; }}
            QPushButton:checked {{ background-color: {ACCENT}; color: #ffffff; border-color: {ACCENT}; }}
        """

        self.btn_recent_tab = QPushButton("Recent Files", self)
        self.btn_recent_tab.setCheckable(True)
        self.btn_recent_tab.setChecked(True)
        self.btn_recent_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_recent_tab.setStyleSheet(tab_style)

        self.btn_tools_tab = QPushButton("PDF Tools (8)", self)
        self.btn_tools_tab.setCheckable(True)
        self.btn_tools_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_tools_tab.setStyleSheet(tab_style)

        self.tab_group = QButtonGroup(self)
        self.tab_group.setExclusive(True)
        self.tab_group.addButton(self.btn_recent_tab)
        self.tab_group.addButton(self.btn_tools_tab)

        self.btn_recent_tab.clicked.connect(lambda: self.sections.setCurrentIndex(0))
        self.btn_tools_tab.clicked.connect(lambda: self.sections.setCurrentIndex(1))

        nav_row.addWidget(self.btn_recent_tab)
        nav_row.addWidget(self.btn_tools_tab)
        nav_row.addStretch()

        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Filter recent PDFs...")
        self.search_edit.setFixedWidth(230)
        self.search_edit.setStyleSheet(f"""
            QLineEdit {{
                background-color: {SURFACE}; color: {TEXT_PRIMARY};
                border: 1px solid {BORDER}; border-radius: 10px;
                padding: 6px 12px; font-size: 12.5px;
            }}
            QLineEdit:focus {{ border-color: {ACCENT}; }}
        """)
        self.search_edit.textChanged.connect(self.refresh_recent_files)
        nav_row.addWidget(self.search_edit)

        self.btn_clear_recent = QPushButton("Clear", self)
        self.btn_clear_recent.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear_recent.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent; color: {TEXT_MUTED};
                border: 1px solid transparent; border-radius: 8px;
                padding: 6px 10px; font-size: 12px; font-weight: 600;
            }}
            QPushButton:hover {{ color: #f87171; border-color: #3f2226; background: #1f1416; }}
        """)
        self.btn_clear_recent.clicked.connect(self.clear_recent_files)
        nav_row.addWidget(self.btn_clear_recent)

        main_layout.addLayout(nav_row)

        # ---------- Stacked Content ----------
        self.sections = QStackedWidget(self)

        # ---- Section 0: Recent Files ----
        recent_page = QWidget()
        recent_layout = QVBoxLayout(recent_page)
        recent_layout.setContentsMargins(0, 4, 0, 0)

        self.file_list = QListWidget(recent_page)
        self.file_list.setStyleSheet(f"""
            QListWidget {{
                background-color: {SURFACE};
                border: 1px solid {BORDER};
                border-radius: 14px;
                outline: none;
                padding: 10px;
            }}
            QListWidget::item {{
                background: transparent;
                border: none;
                margin-bottom: 8px;
            }}
        """)
        self.file_list.itemDoubleClicked.connect(self.open_selected_pdf)
        recent_layout.addWidget(self.file_list)
        self.sections.addWidget(recent_page)

        # ---- Section 1: PDF Toolkit (8 Tools in 2-column Grid) ----
        tools_scroll = QScrollArea(self)
        tools_scroll.setWidgetResizable(True)
        tools_scroll.setFrameShape(QFrame.Shape.NoFrame)
        tools_scroll.setStyleSheet("QScrollArea { background: transparent; }")

        tools_container = QWidget()
        tools_container.setStyleSheet("QWidget { background: transparent; }")
        tools_grid = QGridLayout(tools_container)
        tools_grid.setContentsMargins(0, 4, 4, 8)
        tools_grid.setSpacing(14)

        cards = [
            ("MERGE", "#2563eb", "Merge PDFs", "Combine multiple PDF documents into one ordered file.", "Merge", self.on_merge_clicked),
            ("SPLIT", "#0284c7", "Split PDF", "Split at a page, multiple cut points, ranges, or every page.", "Split", self.on_split_clicked),
            ("SHRINK", "#059669", "Compress PDF", "Reduce file size by optimizing streams and images.", "Compress", self.on_compress_clicked),
            ("PAGES", "#7c3aed", "Extract / Delete Pages", "Keep only selected pages or remove unwanted pages.", "Manage", self.on_pages_clicked),
            ("ROTATE", "#d97706", "Rotate Pages", "Rotate all or specific pages by 90°, 180°, or 270°.", "Rotate", self.on_rotate_clicked),
            ("EXPORT", "#db2777", "PDF to Images", "Export PDF pages to high-DPI PNG or JPEG images.", "Export", self.on_pdf_to_images_clicked),
            ("CONVERT", "#0891b2", "Images to PDF", "Combine PNG, JPG, or WebP images into a single PDF.", "Convert", self.on_images_to_pdf_clicked),
            ("LOCK", "#4f46e5", "Protect / Unlock PDF", "Encrypt a PDF with AES-256 or remove its password.", "Security", self.on_security_clicked),
        ]

        for idx, (badge, bcol, t_txt, d_txt, act_txt, handler) in enumerate(cards):
            card = ToolCard(badge, bcol, t_txt, d_txt, act_txt, tools_container)
            card.clicked.connect(handler)
            tools_grid.addWidget(card, idx // 2, idx % 2)

        tools_grid.setRowStretch((len(cards) + 1) // 2, 1)
        tools_scroll.setWidget(tools_container)
        self.sections.addWidget(tools_scroll)

        main_layout.addWidget(self.sections, 1)
        self.refresh_recent_files()

    def refresh_recent_files(self):
        self.file_list.clear()
        self.recent_files = [p for p in self.recent_files if os.path.isfile(p)]
        self.settings.setValue("recentFiles", self.recent_files)

        query = self.search_edit.text().strip().lower() if hasattr(self, "search_edit") else ""
        shown = [p for p in self.recent_files if not query or query in os.path.basename(p).lower()]

        if not shown:
            msg = (
                "No matching PDFs found." if query
                else "Open or drag & drop a PDF to start reading, editing text, and annotating."
            )
            empty = EmptyState("No recent PDFs", msg, self)
            item = QListWidgetItem()
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            item.setSizeHint(empty.sizeHint())
            self.file_list.addItem(item)
            self.file_list.setItemWidget(item, empty)
            return

        for path in shown:
            row = RecentFileRow(path, self.file_list)
            row.openClicked.connect(self.pdfSelected.emit)
            row.removeClicked.connect(self.remove_recent_file)
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setSizeHint(row.sizeHint())
            self.file_list.addItem(item)
            self.file_list.setItemWidget(item, row)

    def add_recent_file(self, path):
        if not path:
            return
        path = os.path.abspath(path)
        self.recent_files = [p for p in self.recent_files if p != path]
        self.recent_files.insert(0, path)
        self.recent_files = self.recent_files[:15]
        self.settings.setValue("recentFiles", self.recent_files)
        self.refresh_recent_files()

    def remove_recent_file(self, path: str):
        self.recent_files = [p for p in self.recent_files if p != path]
        self.settings.setValue("recentFiles", self.recent_files)
        self.refresh_recent_files()

    def clear_recent_files(self):
        self.recent_files = []
        self.settings.setValue("recentFiles", [])
        self.refresh_recent_files()

    def open_selected_pdf(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.pdfSelected.emit(path)

    # ---------- Tool Handlers ----------
    def _ask_open_result(self, title: str, message: str, path: str):
        reply = QMessageBox.question(
            self, title, f"{message}\n\nOpen the PDF now?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.pdfSelected.emit(path)

    def on_merge_clicked(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select PDF Files to Merge", "", "PDF Files (*.pdf)")
        if not files or len(files) < 2:
            if files:
                QMessageBox.warning(self, "Merge PDFs", "Please select at least 2 PDF files.")
            return
        output_path, _ = QFileDialog.getSaveFileName(self, "Save Merged PDF As", "merged.pdf", "PDF Files (*.pdf)")
        if not output_path:
            return
        if not output_path.lower().endswith(".pdf"):
            output_path += ".pdf"
        try:
            merge_pdf(files, output_path)
            self.add_recent_file(output_path)
            self._ask_open_result("Merge Successful", f"Merged {len(files)} PDFs!", output_path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to merge PDFs:\n{e}")

    def on_split_clicked(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select PDF to Split", "", "PDF Files (*.pdf)")
        if not file:
            return
        try:
            total_pages = len(PdfReader(file).pages)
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
                    self._ask_open_result(
                        "Split Complete",
                        f"Created {len(generated)} files in:\n{output_dir}",
                        generated[0],
                    )
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to split PDF:\n{e}")

    def on_images_to_pdf_clicked(self):
        images, _ = QFileDialog.getOpenFileNames(
            self, "Select Images to Convert", "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp);;All Files (*)"
        )
        if not images:
            return
        output_path, _ = QFileDialog.getSaveFileName(self, "Save Converted PDF As", "converted_images.pdf", "PDF Files (*.pdf)")
        if not output_path:
            return
        if not output_path.lower().endswith(".pdf"):
            output_path += ".pdf"
        try:
            convert_imagestopdf(images, output_path)
            self.add_recent_file(output_path)
            self._ask_open_result("Conversion Successful", f"Converted {len(images)} images to PDF!", output_path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to convert images:\n{e}")

    def on_compress_clicked(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select PDF to Compress", "", "PDF Files (*.pdf)")
        if not file:
            return

        orig_size = os.path.getsize(file)

        dlg = _ToolParamDialog("Compress PDF", self)
        dlg.body.addWidget(QLabel(f"File: {os.path.basename(file)} ({_fmt_size(orig_size)})"))

        # Mode selection: preset vs target size.
        mode_group = QButtonGroup(dlg)
        r_preset = QRadioButton("Use compression preset", dlg)
        r_target = QRadioButton("Target file size (MB)", dlg)
        r_preset.setChecked(True)
        mode_group.addButton(r_preset)
        mode_group.addButton(r_target)
        dlg.body.addWidget(r_preset)

        dlg.body.addWidget(QLabel("Compression preset:"))
        combo = QComboBox(dlg)
        combo.addItem("Balanced (120 DPI images + stream optimization)", "medium")
        combo.addItem("Strong (85 DPI images, smallest size)", "strong")
        combo.addItem("Lossless (stream & object cleanup only)", "lossless")
        dlg.body.addWidget(combo)

        dlg.body.addWidget(r_target)
        dlg.body.addWidget(QLabel(f"Current size: {_fmt_size(orig_size)}  —  enter a target size in MB:"))
        target_edit = QLineEdit(dlg)
        target_edit.setPlaceholderText("e.g. 1.5")
        target_edit.setEnabled(False)
        dlg.body.addWidget(target_edit)

        def _toggle_target():
            target_edit.setEnabled(r_target.isChecked())

        r_preset.toggled.connect(_toggle_target)
        r_target.toggled.connect(_toggle_target)

        dlg.add_buttons("Compress")
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        default_out = os.path.splitext(file)[0] + "_compressed.pdf"
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Compressed PDF", default_out, "PDF Files (*.pdf)")
        if not out_path:
            return
        if not out_path.lower().endswith(".pdf"):
            out_path += ".pdf"

        try:
            if r_target.isChecked():
                text = target_edit.text().strip()
                if not text:
                    QMessageBox.warning(self, "Compress PDF", "Please enter a target size in MB.")
                    return
                try:
                    target_mb = float(text)
                except ValueError:
                    QMessageBox.warning(self, "Compress PDF", "Invalid target size. Enter a number like 1.5.")
                    return
                if target_mb <= 0:
                    QMessageBox.warning(self, "Compress PDF", "Target size must be greater than 0 MB.")
                    return
                _, orig_b, new_b, achieved = compress_pdf_to_target(file, out_path, target_mb)
                status = "Target met." if achieved else "Target not met — closest achievable size saved."
            else:
                _, orig_b, new_b, _ = compress_pdf(file, out_path, level=combo.currentData())
                status = ""

            self.add_recent_file(out_path)
            pct = max(0.0, (1.0 - new_b / max(orig_b, 1)) * 100.0)
            msg = (
                f"{_fmt_size(orig_b)}  →  {_fmt_size(new_b)}  ({pct:.1f}% smaller)\n\n{status}"
            ).strip()
            self._ask_open_result("Compression Complete", msg, out_path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to compress PDF:\n{e}")

    def on_pages_clicked(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select PDF", "", "PDF Files (*.pdf)")
        if not file:
            return
        try:
            total = len(PdfReader(file).pages)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not read PDF:\n{e}")
            return

        dlg = _ToolParamDialog("Extract / Delete Pages", self)
        dlg.body.addWidget(QLabel(f"{os.path.basename(file)} — {total} pages"))
        r_extract = QRadioButton("Extract only these pages", dlg)
        r_delete = QRadioButton("Delete these pages", dlg)
        r_extract.setChecked(True)
        dlg.body.addWidget(r_extract)
        dlg.body.addWidget(r_delete)
        dlg.body.addWidget(QLabel("Pages / ranges (e.g. 1-3, 5, 8-10):"))
        rng_edit = QLineEdit(dlg)
        rng_edit.setPlaceholderText(f"e.g. 1-{min(3, total)}")
        dlg.body.addWidget(rng_edit)
        dlg.add_buttons("Apply")
        if dlg.exec() != QDialog.DialogCode.Accepted or not rng_edit.text().strip():
            return

        mode = "extract" if r_extract.isChecked() else "delete"
        default_out = os.path.splitext(file)[0] + f"_{mode}.pdf"
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Output PDF", default_out, "PDF Files (*.pdf)")
        if not out_path:
            return
        if not out_path.lower().endswith(".pdf"):
            out_path += ".pdf"
        try:
            _, count = extract_or_delete_pages(file, out_path, rng_edit.text(), mode=mode)
            self.add_recent_file(out_path)
            self._ask_open_result("Done", f"Saved {count} pages to {os.path.basename(out_path)}.", out_path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed:\n{e}")

    def on_rotate_clicked(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select PDF to Rotate", "", "PDF Files (*.pdf)")
        if not file:
            return
        dlg = _ToolParamDialog("Rotate Pages", self)
        dlg.body.addWidget(QLabel("Rotation:"))
        ang_combo = QComboBox(dlg)
        ang_combo.addItem("90° Clockwise", 90)
        ang_combo.addItem("180°", 180)
        ang_combo.addItem("90° Counter-Clockwise (270°)", 270)
        dlg.body.addWidget(ang_combo)
        dlg.body.addWidget(QLabel("Pages (leave blank for all pages):"))
        rng_edit = QLineEdit(dlg)
        rng_edit.setPlaceholderText("e.g. 1, 3-5 (or blank = all)")
        dlg.body.addWidget(rng_edit)
        dlg.add_buttons("Rotate")
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        default_out = os.path.splitext(file)[0] + "_rotated.pdf"
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Rotated PDF", default_out, "PDF Files (*.pdf)")
        if not out_path:
            return
        if not out_path.lower().endswith(".pdf"):
            out_path += ".pdf"
        try:
            rotate_pdf(file, out_path, angle=ang_combo.currentData(), range_str=rng_edit.text())
            self.add_recent_file(out_path)
            self._ask_open_result("Rotation Complete", f"Rotated {os.path.basename(file)}.", out_path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to rotate PDF:\n{e}")

    def on_pdf_to_images_clicked(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select PDF to Export", "", "PDF Files (*.pdf)")
        if not file:
            return
        dlg = _ToolParamDialog("PDF to Images", self)
        dlg.body.addWidget(QLabel("Image format:"))
        fmt_combo = QComboBox(dlg)
        fmt_combo.addItem("PNG (Lossless)", "png")
        fmt_combo.addItem("JPEG (Smaller)", "jpg")
        dlg.body.addWidget(fmt_combo)
        dlg.body.addWidget(QLabel("Resolution:"))
        dpi_combo = QComboBox(dlg)
        dpi_combo.addItem("150 DPI (Standard)", 150)
        dpi_combo.addItem("300 DPI (High Quality)", 300)
        dpi_combo.addItem("96 DPI (Fast / Web)", 96)
        dlg.body.addWidget(dpi_combo)
        dlg.body.addWidget(QLabel("Pages (blank = all pages):"))
        rng_edit = QLineEdit(dlg)
        rng_edit.setPlaceholderText("e.g. 1-5")
        dlg.body.addWidget(rng_edit)
        dlg.add_buttons("Choose Folder & Export")
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        out_dir = QFileDialog.getExistingDirectory(self, "Select Output Folder", os.path.dirname(file))
        if not out_dir:
            return
        try:
            files = pdf_to_images(
                file, out_dir,
                fmt=fmt_combo.currentData(),
                dpi=dpi_combo.currentData(),
                range_str=rng_edit.text(),
            )
            QMessageBox.information(self, "Export Complete", f"Exported {len(files)} images to:\n{out_dir}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to export images:\n{e}")

    def on_security_clicked(self):
        file, _ = QFileDialog.getOpenFileName(self, "Select PDF", "", "PDF Files (*.pdf)")
        if not file:
            return
        dlg = _ToolParamDialog("Protect / Unlock PDF", self)
        r_lock = QRadioButton("Protect PDF with password (AES-256)", dlg)
        r_unlock = QRadioButton("Unlock / remove password from PDF", dlg)
        r_lock.setChecked(True)
        dlg.body.addWidget(r_lock)
        dlg.body.addWidget(r_unlock)
        dlg.body.addWidget(QLabel("Password:"))
        pw_edit = QLineEdit(dlg)
        pw_edit.setEchoMode(QLineEdit.EchoMode.Password)
        dlg.body.addWidget(pw_edit)
        dlg.add_buttons("Continue")
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        is_lock = r_lock.isChecked()
        suffix = "_protected.pdf" if is_lock else "_unlocked.pdf"
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Save PDF As", os.path.splitext(file)[0] + suffix, "PDF Files (*.pdf)"
        )
        if not out_path:
            return
        if not out_path.lower().endswith(".pdf"):
            out_path += ".pdf"
        try:
            if is_lock:
                protect_pdf(file, out_path, pw_edit.text())
                QMessageBox.information(self, "Protected", f"Encrypted PDF saved to:\n{os.path.basename(out_path)}")
            else:
                unlock_pdf(file, out_path, pw_edit.text())
                self.add_recent_file(out_path)
                self._ask_open_result("Unlocked", "Password removed successfully.", out_path)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed:\n{e}")