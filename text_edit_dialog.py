import pymupdf  # PyMuPDF

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QDoubleSpinBox, QLineEdit, QListWidget, QListWidgetItem,
    QFrame, QDialogButtonBox, QColorDialog, QMessageBox,
)


def pymupdf_color_to_qcolor(color_int: int) -> QColor:
    """Convert PyMuPDF integer color (0xRRGGBB) to QColor."""
    r = (color_int >> 16) & 255
    g = (color_int >> 8) & 255
    b = color_int & 255
    return QColor(r, g, b)


class TextEditDialog(QDialog):
    """
    Dialog to auto-detect existing PDF text and replace it.
    Call get_values() after exec() to retrieve the edit details.
    """

    def __init__(self, file_path: str, total_pages: int, parent=None):
        super().__init__(parent)
        self.file_path = file_path
        self.total_pages = total_pages
        self.detected = None  # holds dict: text, font, size, color, bbox, page

        self.setWindowTitle("Edit Existing PDF Text")
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setMinimumHeight(400)

        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(16, 16, 16, 16)

        # ---------- Page selection ----------
        page_row = QHBoxLayout()
        page_row.addWidget(QLabel("Page:"))
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, max(1, self.total_pages))
        self.page_spin.setValue(1)
        page_row.addWidget(self.page_spin)

        self.btn_scan = QPushButton("Scan Page for Text")
        self.btn_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_scan.clicked.connect(self._scan_page)
        page_row.addWidget(self.btn_scan)
        page_row.addStretch()
        layout.addLayout(page_row)

        # ---------- Detected text list ----------
        layout.addWidget(QLabel("Detected text spans on this page:"))
        self.text_list = QListWidget()
        self.text_list.setMaximumHeight(120)
        self.text_list.itemSelectionChanged.connect(self._on_select_span)
        layout.addWidget(self.text_list)

        # ---------- Detected properties (read-only) ----------
        info_frame = QFrame()
        info_frame.setStyleSheet("""
            QFrame {
                background-color: #252527;
                border-radius: 8px;
                border: 1px solid #3a3a3c;
            }
            QLabel { color: #e5e5ea; font-size: 13px; }
        """)
        info_layout = QVBoxLayout(info_frame)
        info_layout.setContentsMargins(12, 10, 12, 10)

        info_layout.addWidget(QLabel("Detected properties (auto-read from PDF):"))

        self.lbl_font = QLabel("Font: —")
        self.lbl_size = QLabel("Size: — pt")
        self.lbl_color = QLabel("Color: —")
        info_layout.addWidget(self.lbl_font)
        info_layout.addWidget(self.lbl_size)
        info_layout.addWidget(self.lbl_color)

        layout.addWidget(info_frame)

        # ---------- Replacement controls ----------
        layout.addWidget(QLabel("Replacement text:"))
        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("Type new text here...")
        layout.addWidget(self.text_input)

        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("Font size (pt):"))
        self.size_spin = QDoubleSpinBox()
        self.size_spin.setRange(4.0, 144.0)
        self.size_spin.setSingleStep(0.5)
        self.size_spin.setValue(12.0)
        size_row.addWidget(self.size_spin)
        size_row.addStretch()
        layout.addLayout(size_row)

        color_row = QHBoxLayout()
        color_row.addWidget(QLabel("Text color:"))
        self.color_btn = QPushButton("Choose Color")
        self.color_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.color = QColor("#000000")
        self._update_color_btn()
        self.color_btn.clicked.connect(self._choose_color)
        color_row.addWidget(self.color_btn)
        color_row.addStretch()
        layout.addLayout(color_row)

        # ---------- Dialog buttons ----------
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Replace Text")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancel")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # ----- detection -----
    def _scan_page(self):
        page_index = self.page_spin.value() - 1  # 0-based
        self.text_list.clear()
        self.detected = None
        self._clear_detected_info()

        try:
            doc = pymupdf.open(self.file_path)
            if page_index >= len(doc):
                QMessageBox.warning(self, "Error", "Page index out of range.")
                doc.close()
                return

            page = doc[page_index]
            d = page.get_text("dict")
            count = 0
            for block in d["blocks"]:
                if block.get("type") != 0:  # 0 = text block
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if not text:
                            continue
                        item = QListWidgetItem(text)
                        item.setData(Qt.ItemDataRole.UserRole, {
                            "text": text,
                            "font": span.get("font", "helv"),
                            "size": span.get("size", 12.0),
                            "color": span.get("color", 0x000000),
                            "bbox": span.get("bbox"),  # (x0, y0, x1, y1)
                            "page": page_index,
                        })
                        self.text_list.addItem(item)
                        count += 1
            doc.close()

            if count == 0:
                QMessageBox.information(self, "No Text", "No text spans found on this page.")
            else:
                self.text_list.setCurrentRow(0)
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to scan page: {e}")

    def _on_select_span(self):
        item = self.text_list.currentItem()
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        self.detected = data

        self.lbl_font.setText(f"Font: {data.get('font', '—')}")
        self.lbl_size.setText(f"Size: {data.get('size', 0):.1f} pt")
        self.color = pymupdf_color_to_qcolor(int(data.get("color", 0x000000)))
        self._update_color_btn()
        self.lbl_color.setText(f"Color: {self.color.name()}")

        # Pre-fill replacement controls with detected values
        self.text_input.setText(data.get("text", ""))
        self.size_spin.setValue(float(data.get("size", 12.0)))

    def _clear_detected_info(self):
        self.lbl_font.setText("Font: —")
        self.lbl_size.setText("Size: — pt")
        self.lbl_color.setText("Color: —")
        self.text_input.clear()
        self.size_spin.setValue(12.0)
        self.color = QColor("#000000")
        self._update_color_btn()

    # ----- color -----
    def _update_color_btn(self):
        self.color_btn.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {self.color.name()};
                color: #ffffff;
                border: 1px solid #666;
                border-radius: 6px;
                padding: 6px 12px;
                font-size: 12px;
            }}
            QPushButton:hover {{ border: 1px solid #3b82f6; }}
            """
        )

    def _choose_color(self):
        c = QColorDialog.getColor(self.color, self, "Select Text Color")
        if c.isValid():
            self.color = c
            self._update_color_btn()

    # ----- result -----
    def get_values(self):
        if not self.detected:
            return None
        return {
            "page": self.detected.get("page"),
            "rect": self.detected.get("bbox"),          # (x0, y0, x1, y1) in PDF points
            "text": self.text_input.text(),
            "font_size": self.size_spin.value(),
            "color": (
                self.color.redF(),
                self.color.greenF(),
                self.color.blueF(),
            ),
            "original_text": self.detected.get("text", ""),
        }
