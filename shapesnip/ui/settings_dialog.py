from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import background
from ..settings import Settings
from ..smart import engine, model


class _Progress(QObject):
    changed = Signal(int)


class SettingsDialog(QDialog):
    #: The user pressed Save. The dialog stays open if the shortcut was refused.
    applied = Signal()

    def __init__(self, settings: Settings, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("ShapeSnip settings")
        self.setMinimumWidth(480)
        self._settings = settings
        self._color = settings.outline_color
        self._closed = False

        self.hotkey = QKeySequenceEdit(QKeySequence(settings.hotkey))
        self.hotkey.setMaximumSequenceLength(1)
        self.hotkey.setClearButtonEnabled(True)
        self.folder = QLineEdit(str(settings.save_folder()))
        browse = QPushButton("Choose…")
        browse.clicked.connect(self._choose_folder)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setStyleSheet("color: #c0392b;")
        self.problem.hide()

        general = QFormLayout()
        general.addRow("Capture shortcut", self.hotkey)
        general.addRow("", self.problem)
        general.addRow("Save snips in", _row(self.folder, browse))

        self.width_box = QSpinBox(minimum=1, maximum=40, value=settings.outline_width, suffix=" px")
        self.color_button = QPushButton()
        self.color_button.clicked.connect(self._choose_color)
        self._show_color()
        style = QFormLayout()
        style.addRow("Outline", _row(self.width_box, self.color_button))

        self.engine = QComboBox()
        for value, label in (
            ("auto", "Automatic"),
            ("system", "Built into this computer"),
            ("tesseract", "Tesseract"),
        ):
            self.engine.addItem(label, value)
        self.engine.setCurrentIndex(max(0, self.engine.findData(settings.ocr_engine)))
        self.languages = QLineEdit(settings.ocr_languages)
        self.languages.setPlaceholderText("Automatic, or codes such as eng+fra")
        text = QFormLayout()
        text.addRow("Read text with", self.engine)
        text.addRow("Languages", self.languages)

        self.model_state = QLabel()
        self.model_state.setWordWrap(True)
        self.model_button = QPushButton()
        self.model_button.clicked.connect(self._toggle_model)
        self.model_progress = QProgressBar()
        self.model_progress.hide()
        smart = QVBoxLayout()
        smart.addWidget(self.model_state)
        smart.addWidget(self.model_progress)
        smart.addWidget(self.model_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self._show_model()

        self.keep = QCheckBox("Keep a history of snips on this computer")
        self.keep.setChecked(settings.history_enabled)
        self.index = QCheckBox("Read the text in each snip, so history can be searched")
        self.index.setChecked(settings.history_text)
        self.limit = QSpinBox(minimum=1, maximum=5000, value=settings.history_limit, suffix=" snips")
        self.keep.toggled.connect(self.index.setEnabled)
        self.keep.toggled.connect(self.limit.setEnabled)
        self.index.setEnabled(settings.history_enabled)
        self.limit.setEnabled(settings.history_enabled)
        history = QFormLayout()
        history.addRow(self.keep)
        history.addRow(self.index)
        history.addRow("Keep the latest", self.limit)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._apply)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        for title, content in (
            ("General", general),
            ("Style", style),
            ("Smart select", smart),
            ("Text recognition", text),
            ("History", history),
        ):
            box = QGroupBox(title)
            box.setLayout(content)
            layout.addWidget(box)
        layout.addWidget(buttons)

    def _choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Save snips in", self.folder.text())
        if folder:
            self.folder.setText(folder)

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._color), self, "Outline colour")
        if color.isValid():
            self._color = color.name()
            self._show_color()

    def _show_color(self) -> None:
        dark = QColor(self._color).lightnessF() < 0.55
        self.color_button.setText(self._color)
        self.color_button.setStyleSheet(
            f"background: {self._color}; color: {'white' if dark else 'black'}; padding: 4px 12px;"
        )

    def show_problem(self, message: str) -> None:
        self.problem.setText(message)
        self.problem.setVisible(bool(message))

    def _apply(self) -> None:
        s = self._settings
        s.hotkey = self.hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        folder = self.folder.text().strip()
        s.save_dir = "" if folder == str(Settings().save_folder()) else folder
        s.outline_width, s.outline_color = self.width_box.value(), self._color
        s.ocr_engine, s.ocr_languages = self.engine.currentData(), self.languages.text().strip()
        s.history_enabled, s.history_text = self.keep.isChecked(), self.index.isChecked()
        s.history_limit = self.limit.value()
        s.save()
        self.show_problem("")
        self.applied.emit()

    # The AI model

    def _show_model(self) -> None:
        if model.is_installed():
            self.model_state.setText("The AI model is installed. One click selects a whole object.")
            self.model_button.setText("Remove the model")
        else:
            self.model_state.setText(
                "Smart select works now by dragging a box. Download the AI model to select "
                "an object with one click. It runs on this computer and never uploads your screen."
            )
            self.model_button.setText(f"Download the model ({model.TOTAL_MB} MB)")

    def _toggle_model(self) -> None:
        if model.is_installed():
            engine.unload()
            try:
                model.remove()
            except OSError as error:
                QMessageBox.warning(self, "ShapeSnip", f"The model could not be removed: {error}")
            self._show_model()
            return
        self.model_button.setEnabled(False)
        self.model_progress.setValue(0)
        self.model_progress.show()
        relay = _Progress(self)
        relay.changed.connect(self.model_progress.setValue, Qt.ConnectionType.QueuedConnection)
        last = [-1]

        def report(percent: int) -> None:
            if percent != last[0] and not self._closed:
                last[0] = percent
                relay.changed.emit(percent)

        background.run(lambda: model.download(report), lambda _: self._model_done(), self._model_done)

    def _model_done(self, error: Exception | None = None) -> None:
        if self._closed:
            return
        self.model_progress.hide()
        self.model_button.setEnabled(True)
        self._show_model()
        if error is not None:
            self.model_state.setText(str(error))

    def done(self, result: int) -> None:
        self._closed = True
        super().done(result)


def _row(*widgets: QWidget) -> QWidget:
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 0, 0, 0)
    for index, widget in enumerate(widgets):
        layout.addWidget(widget, 1 if index == 0 else 0)
    return holder
