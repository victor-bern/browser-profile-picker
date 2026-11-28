from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from edge_profile_picker.browsers import (
    browser_spec_or_default,
    detect_installed_browsers,
    find_executable,
    user_data_dir_for,
)
from edge_profile_picker.config_manager import (
    CANCEL_DO_NOTHING,
    ROLE_PERSONAL,
    ROLE_WORK,
    ROLES,
    Config,
    ProfileSlot,
    default_role_label,
)
from edge_profile_picker.i18n import AUTO_LANGUAGE, LANGUAGE_NAMES, SUPPORTED_LANGUAGES, translate
from edge_profile_picker.profile_manager import BrowserProfile, ProfileReadError, read_profiles


class RoleEditor:
    def __init__(self, role: str, slot: ProfileSlot | None):
        self.role = role
        self.label_edit = QLineEdit(slot.label if slot else "")
        self.label_edit.setPlaceholderText(default_role_label(role))
        self.directory_combo = QComboBox()
        self.directory_combo.setMinimumContentsLength(28)
        self._initial_directory = slot.directory if slot else ""

    def populate(self, profiles: list[BrowserProfile]) -> None:
        current_directory = self.directory() or self._initial_directory
        self.directory_combo.clear()
        for profile in profiles:
            self.directory_combo.addItem(profile.description, profile.directory)
        known_directories = {profile.directory for profile in profiles}
        if current_directory and current_directory not in known_directories:
            self.directory_combo.addItem(translate("settings.not_found", name=current_directory), current_directory)
        index = self.directory_combo.findData(current_directory)
        self.directory_combo.setCurrentIndex(index if index >= 0 else 0)

    def directory(self) -> str:
        data = self.directory_combo.currentData()
        return data if isinstance(data, str) else ""

    def label(self) -> str:
        return self.label_edit.text().strip()

    def display_label(self) -> str:
        return self.label() or default_role_label(self.role)


class SettingsDialog(QDialog):
    def __init__(self, config: Config, parent: QWidget | None = None):
        super().__init__(parent)
        self.result_config: Config | None = None
        self._base_config = config

        self.setWindowTitle(translate("settings.window_title"))
        self.setMinimumWidth(620)

        layout = QVBoxLayout(self)

        browser_group = QGroupBox(translate("settings.browser_group"))
        browser_form = QFormLayout(browser_group)
        self._installed_browsers = {browser.spec.browser_id: browser for browser in detect_installed_browsers()}
        self.browser_combo = QComboBox()
        for browser in self._installed_browsers.values():
            self.browser_combo.addItem(browser.spec.name, browser.spec.browser_id)
        if config.browser not in self._installed_browsers:
            self.browser_combo.addItem(translate("settings.not_found", name=config.browser_spec.name), config.browser)
        self.browser_combo.setCurrentIndex(self.browser_combo.findData(config.browser))
        self.browser_combo.currentIndexChanged.connect(self._browser_changed)
        browser_form.addRow(translate("settings.browser"), self.browser_combo)

        initial_executable = config.browser_executable or find_executable(config.browser_spec) or ""
        self.executable_edit = QLineEdit(initial_executable)
        detect_button = QPushButton(translate("settings.detect"))
        detect_button.clicked.connect(self._detect_executable)
        browse_executable_button = QPushButton(translate("settings.browse"))
        browse_executable_button.clicked.connect(self._browse_executable)
        browser_form.addRow(translate("settings.executable"), self._row(self.executable_edit, detect_button, browse_executable_button))

        self.user_data_edit = QLineEdit(config.user_data_dir)
        reload_button = QPushButton(translate("settings.reload_profiles"))
        reload_button.clicked.connect(self._reload_profiles)
        browse_data_button = QPushButton(translate("settings.browse"))
        browse_data_button.clicked.connect(self._browse_user_data_dir)
        browser_form.addRow(translate("settings.data_directory"), self._row(self.user_data_edit, reload_button, browse_data_button))
        self.profiles_status = QLabel()
        browser_form.addRow("", self.profiles_status)
        layout.addWidget(browser_group)

        self.role_editors = {role: RoleEditor(role, config.profiles.get(role)) for role in ROLES}
        for role in ROLES:
            editor = self.role_editors[role]
            group = QGroupBox(default_role_label(role))
            form = QFormLayout(group)
            form.addRow(translate("settings.display_name"), editor.label_edit)
            form.addRow(translate("settings.browser_profile"), editor.directory_combo)
            layout.addWidget(group)

        behavior_group = QGroupBox(translate("settings.behavior_group"))
        behavior_form = QFormLayout(behavior_group)
        self.cancel_combo = QComboBox()
        self.cancel_combo.addItem(translate("settings.cancel_do_nothing"), CANCEL_DO_NOTHING)
        for role in (ROLE_PERSONAL, ROLE_WORK):
            self.cancel_combo.addItem(translate("settings.cancel_open_in", label=config.display_label(role)), role)
        cancel_index = self.cancel_combo.findData(config.on_cancel)
        self.cancel_combo.setCurrentIndex(cancel_index if cancel_index >= 0 else 0)
        behavior_form.addRow(translate("settings.on_cancel"), self.cancel_combo)

        self.only_open_profile_check = QCheckBox(translate("settings.only_open_profile"))
        self.only_open_profile_check.setToolTip(translate("settings.only_open_profile_tooltip"))
        self.only_open_profile_check.setChecked(config.open_in_only_open_profile)
        behavior_form.addRow("", self.only_open_profile_check)

        self.language_combo = QComboBox()
        self.language_combo.addItem(translate("settings.language_automatic"), AUTO_LANGUAGE)
        for language in SUPPORTED_LANGUAGES:
            self.language_combo.addItem(LANGUAGE_NAMES[language], language)
        language_index = self.language_combo.findData(config.language)
        self.language_combo.setCurrentIndex(language_index if language_index >= 0 else 0)
        behavior_form.addRow(translate("settings.language"), self.language_combo)
        layout.addWidget(behavior_group)

        buttons = QDialogButtonBox()
        save_button = buttons.addButton(translate("settings.save"), QDialogButtonBox.ButtonRole.AcceptRole)
        save_button.setIcon(QIcon.fromTheme("document-save"))
        save_button.setDefault(True)
        cancel_button = buttons.addButton(translate("settings.cancel"), QDialogButtonBox.ButtonRole.RejectRole)
        cancel_button.setIcon(QIcon.fromTheme("dialog-cancel"))
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._reload_profiles()

    @staticmethod
    def _row(*widgets: QWidget) -> QWidget:
        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)
        for widget in widgets:
            row.addWidget(widget, 1 if isinstance(widget, QLineEdit) else 0)
        return container

    def _selected_browser_id(self) -> str:
        data = self.browser_combo.currentData()
        return data if isinstance(data, str) else ""

    def _browser_changed(self) -> None:
        spec = browser_spec_or_default(self._selected_browser_id())
        installed = self._installed_browsers.get(spec.browser_id)
        self.executable_edit.setText(installed.executable if installed else "")
        self.user_data_edit.setText(str(user_data_dir_for(spec)))
        self._reload_profiles()

    def _detect_executable(self) -> None:
        spec = browser_spec_or_default(self._selected_browser_id())
        detected = find_executable(spec)
        if detected:
            self.executable_edit.setText(detected)
        else:
            QMessageBox.warning(self, self.windowTitle(), translate("settings.browser_not_installed", browser=spec.name))

    def _browse_executable(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, translate("settings.executable_dialog"), "/usr/bin")
        if path:
            self.executable_edit.setText(path)

    def _browse_user_data_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, translate("settings.data_directory_dialog"), self.user_data_edit.text()
        )
        if path:
            self.user_data_edit.setText(path)
            self._reload_profiles()

    def _reload_profiles(self) -> None:
        try:
            profiles = read_profiles(Path(self.user_data_edit.text().strip()))
            self.profiles_status.setText(translate("settings.profiles_found", count=len(profiles)))
        except ProfileReadError as error:
            profiles = []
            self.profiles_status.setText(str(error))
        for editor in self.role_editors.values():
            editor.populate(profiles)

    def _save(self) -> None:
        executable = self.executable_edit.text().strip()
        if not executable:
            QMessageBox.warning(self, self.windowTitle(), translate("settings.executable_required"))
            return

        directories = {role: editor.directory() for role, editor in self.role_editors.items()}
        labels = {
            "personal": self.role_editors[ROLE_PERSONAL].display_label(),
            "work": self.role_editors[ROLE_WORK].display_label(),
        }
        if not all(directories.values()):
            QMessageBox.warning(self, self.windowTitle(), translate("settings.profiles_required", **labels))
            return
        if directories[ROLE_PERSONAL] == directories[ROLE_WORK]:
            QMessageBox.warning(self, self.windowTitle(), translate("settings.profiles_must_differ", **labels))
            return

        self.result_config = Config(
            browser=self._selected_browser_id(),
            browser_executable=executable,
            user_data_dir=self.user_data_edit.text().strip(),
            on_cancel=self.cancel_combo.currentData(),
            remember_domains=self._base_config.remember_domains,
            open_in_only_open_profile=self.only_open_profile_check.isChecked(),
            language=self.language_combo.currentData(),
            profiles={role: ProfileSlot(editor.label(), editor.directory()) for role, editor in self.role_editors.items()},
        )
        self.accept()


def edit_settings(config: Config) -> Config | None:
    dialog = SettingsDialog(config)
    dialog.exec()
    return dialog.result_config
