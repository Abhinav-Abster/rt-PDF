from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSpinBox


BG = "#0f0f12"
SURFACE = "#18181b"
CARD = "#1f1f23"
BORDER = "#2a2a2f"
ACCENT = "#3b82f6"
TEXT_PRIMARY = "#f3f4f6"
TEXT_SECONDARY = "#a1a1aa"


class BottomBar(QFrame):
    prevPageRequested = Signal()
    nextPageRequested = Signal()
    jumpPageRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(48)
        self.current_page = 0
        self.total_pages = 0
        self.zoom = 1.0

        self.setStyleSheet(f"""
            BottomBar {{
                background-color: {SURFACE};
                border-top: 1px solid {BORDER};
            }}
            QLabel#PageIndicator {{
                color: {TEXT_PRIMARY};
                font-size: 12px;
                font-weight: 600;
                background-color: {CARD};
                border: 1px solid {BORDER};
                border-radius: 10px;
                padding: 4px 16px;
            }}
            QPushButton#NavBtn {{
                background: transparent;
                color: {TEXT_SECONDARY};
                border: none;
                border-radius: 8px;
                padding: 4px 10px;
                font-size: 12px;
                font-weight: 700;
            }}
            QPushButton#NavBtn:hover {{
                background-color: {CARD};
                color: {TEXT_PRIMARY};
                border: 1px solid {BORDER};
            }}
            QPushButton#NavBtn:disabled {{
                color: #4b4b53;
            }}
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 16, 0)
        layout.setSpacing(10)

        # Prev button
        self.prev_btn = QPushButton("Previous", self)
        self.prev_btn.setObjectName("NavBtn")
        self.prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_btn.clicked.connect(self.prevPageRequested.emit)
        layout.addWidget(self.prev_btn)

        # Center page indicator
        self.page_label = QLabel("Page 0 / 0", self)
        self.page_label.setObjectName("PageIndicator")
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.page_label)

        # Next button
        self.next_btn = QPushButton("Next", self)
        self.next_btn.setObjectName("NavBtn")
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.clicked.connect(self.nextPageRequested.emit)
        layout.addWidget(self.next_btn)

        # Jump to page
        jump_lbl = QLabel("Go to page", self)
        jump_lbl.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-size: 12px; font-weight: 600; background: transparent;"
        )
        self.page_spin = QSpinBox(self)
        self.page_spin.setRange(1, 1)
        self.page_spin.setValue(1)
        self.page_spin.setFixedWidth(56)
        self.page_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.page_spin.setStyleSheet(f"""
            QSpinBox {{
                background-color: {CARD};
                color: {TEXT_PRIMARY};
                border: 1px solid {BORDER};
                border-radius: 8px;
                padding: 4px 8px;
                font-size: 12px;
            }}
            QSpinBox:focus {{
                border: 1px solid {ACCENT};
            }}
        """)
        self.page_spin.editingFinished.connect(
            lambda: self.jumpPageRequested.emit(self.page_spin.value())
        )
        layout.addWidget(jump_lbl)
        layout.addWidget(self.page_spin)

        # Zoom indicator
        self.zoom_label = QLabel("100%", self)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_label.setStyleSheet(f"""
            QLabel {{
                color: {TEXT_PRIMARY};
                font-size: 12px;
                font-weight: 700;
                background-color: {CARD};
                border: 1px solid {BORDER};
                border-radius: 8px;
                padding: 4px 12px;
            }}
        """)
        layout.addWidget(self.zoom_label)

        layout.addStretch()

        self._update_display()

    def set_document(self, page_count: int):
        self.total_pages = page_count
        self.current_page = 0 if page_count > 0 else -1
        self.page_spin.setRange(1, max(1, page_count))
        self.page_spin.setEnabled(page_count > 0)
        self._update_display()

    def set_page(self, page_idx: int):
        self.current_page = page_idx
        self.page_spin.setValue(max(1, min(page_idx + 1, self.total_pages)))
        self._update_display()

    def set_zoom(self, z: float):
        self.zoom = z
        self.zoom_label.setText(f"{int(round(z * 100))}%")

    def _update_display(self):
        if self.total_pages <= 0:
            self.page_label.setText("No document")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
        else:
            self.page_label.setText(f"Page {self.current_page + 1} of {self.total_pages}")
            self.prev_btn.setEnabled(self.current_page > 0)
            self.next_btn.setEnabled(self.current_page < self.total_pages - 1)
