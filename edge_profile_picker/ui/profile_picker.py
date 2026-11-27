from dataclasses import dataclass

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QFont, QIcon, QKeySequence, QPalette, QShortcut
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from edge_profile_picker.i18n import translate
from edge_profile_picker.ui import PickerResult
from edge_profile_picker.url_handler import TargetUrl

URL_PREVIEW_WIDTH = 360
PROFILE_BUTTON_HEIGHT = 76
PROFILE_ICON_SIZE = 32


@dataclass(frozen=True)
class PickerOption:
    role: str
    label: str
    detail: str
    icon_names: tuple[str, ...]
    shortcut_keys: tuple[str, ...]


def _theme_icon(icon_names: tuple[str, ...]) -> QIcon:
    for icon_name in icon_names:
        icon = QIcon.fromTheme(icon_name)
        if not icon.isNull():
            return icon
    return QIcon()


def _secondary_text_label(text: str) -> QLabel:
    label = QLabel(text)
    palette = label.palette()
    palette.setColor(QPalette.ColorRole.WindowText, palette.color(QPalette.ColorRole.PlaceholderText))
    label.setPalette(palette)
    return label


class ProfilePickerDialog(QDialog):
    def __init__(
        self,
        target: TargetUrl,
        options: list[PickerOption],
        browser_name: str,
        browser_icon_name: str,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.selected_role: str | None = None
        self.configure_requested = False
        self._profile_buttons: list[QPushButton] = []

        self.setWindowTitle(translate("picker.window_title", browser=browser_name))
        self.setWindowIcon(_theme_icon((browser_icon_name, "web-browser")))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setSizeGripEnabled(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(10)

        layout.addWidget(_secondary_text_label(translate("picker.question")))

        host_label = QLabel(target.display_host)
        host_font = QFont(host_label.font())
        host_font.setPointSizeF(host_font.pointSizeF() * 1.35)
        host_font.setBold(True)
        host_label.setFont(host_font)
        host_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(host_label)

        url_label = _secondary_text_label("")
        url_label.setText(url_label.fontMetrics().elidedText(target.url, Qt.TextElideMode.ElideMiddle, URL_PREVIEW_WIDTH))
        url_label.setToolTip(target.url)
        url_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(url_label)

        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)
        for index, option in enumerate(options):
            button = self._create_profile_button(option, index + 1)
            buttons_row.addWidget(button)
            self._profile_buttons.append(button)
        layout.addSpacing(4)
        layout.addLayout(buttons_row)

        footer = QHBoxLayout()
        hint = " · ".join(f"{index + 1} {option.label}" for index, option in enumerate(options))
        footer.addWidget(_secondary_text_label(f"{hint} · {translate('picker.escape_hint')}"))
        footer.addStretch(1)
        configure_button = QPushButton(_theme_icon(("configure", "preferences-system")), translate("picker.configure"))
        configure_button.setAutoDefault(False)
        configure_button.setToolTip(translate("picker.configure_tooltip"))
        configure_button.clicked.connect(self._request_configure)
        QShortcut(QKeySequence("Ctrl+,"), self).activated.connect(self._request_configure)
        footer.addWidget(configure_button)
        cancel_button = QPushButton(_theme_icon(("dialog-cancel",)), translate("picker.cancel"))
        cancel_button.setAutoDefault(False)
        cancel_button.clicked.connect(self.reject)
        footer.addWidget(cancel_button)
        layout.addLayout(footer)

        if self._profile_buttons:
            self._profile_buttons[0].setDefault(True)
            self._profile_buttons[0].setFocus()

        self.setFixedSize(self.sizeHint().expandedTo(QSize(400, 0)))

    def _create_profile_button(self, option: PickerOption, position: int) -> QPushButton:
        text = option.label if not option.detail else f"{option.label}\n{option.detail}"
        button = QPushButton(_theme_icon(option.icon_names), text)
        button.setIconSize(QSize(PROFILE_ICON_SIZE, PROFILE_ICON_SIZE))
        button.setMinimumHeight(PROFILE_BUTTON_HEIGHT)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        button.setAutoDefault(True)
        button.setToolTip(translate("picker.shortcut_tooltip", keys=", ".join((str(position), *option.shortcut_keys))))
        button_font = QFont(button.font())
        button_font.setPointSizeF(button_font.pointSizeF() * 1.1)
        button.setFont(button_font)
        button.clicked.connect(lambda checked=False, role=option.role: self._choose(role))

        for key in (str(position), *option.shortcut_keys):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(lambda role=option.role: self._choose(role))
        return button

    def _request_configure(self) -> None:
        self.configure_requested = True
        self.reject()

    def _choose(self, role: str) -> None:
        self.selected_role = role
        self.accept()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right) and self._profile_buttons:
            self._move_focus(-1 if key == Qt.Key.Key_Left else 1)
            return
        super().keyPressEvent(event)

    def _move_focus(self, step: int) -> None:
        focused_index = next(
            (index for index, button in enumerate(self._profile_buttons) if button.hasFocus()),
            0,
        )
        target_index = (focused_index + step) % len(self._profile_buttons)
        self._profile_buttons[target_index].setFocus()


def pick_profile(
    target: TargetUrl,
    options: list[PickerOption],
    browser_name: str,
    browser_icon_name: str,
) -> PickerResult:
    dialog = ProfilePickerDialog(target, options, browser_name, browser_icon_name)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    dialog.exec()
    return PickerResult(role=dialog.selected_role, configure_requested=dialog.configure_requested)
