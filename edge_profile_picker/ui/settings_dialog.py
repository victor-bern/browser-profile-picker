from pathlib import Path

from PyQt6.QtWidgets import (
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
    DEFAULT_ROLE_LABELS,
    ROLE_PERSONAL,
    ROLE_WORK,
    ROLES,
    Config,
    ProfileSlot,
)
from edge_profile_picker.profile_manager import BrowserProfile, ProfileReadError, read_profiles

MISSING_PROFILE_SUFFIX = " — não encontrado"


class RoleEditor:
    def __init__(self, role: str, slot: ProfileSlot | None):
        self.role = role
        self.label_edit = QLineEdit(slot.label if slot else DEFAULT_ROLE_LABELS[role])
        self.label_edit.setPlaceholderText(DEFAULT_ROLE_LABELS[role])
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
            self.directory_combo.addItem(f"{current_directory}{MISSING_PROFILE_SUFFIX}", current_directory)
        index = self.directory_combo.findData(current_directory)
        self.directory_combo.setCurrentIndex(index if index >= 0 else 0)

    def directory(self) -> str:
        data = self.directory_combo.currentData()
        return data if isinstance(data, str) else ""

    def label(self) -> str:
        return self.label_edit.text().strip() or DEFAULT_ROLE_LABELS[self.role]


class SettingsDialog(QDialog):
    def __init__(self, config: Config, parent: QWidget | None = None):
        super().__init__(parent)
        self.result_config: Config | None = None
        self._base_config = config

        self.setWindowTitle("Configurar perfis")
        self.setMinimumWidth(620)

        layout = QVBoxLayout(self)

        browser_group = QGroupBox("Navegador")
        browser_form = QFormLayout(browser_group)
        self._installed_browsers = {browser.spec.browser_id: browser for browser in detect_installed_browsers()}
        self.browser_combo = QComboBox()
        for browser in self._installed_browsers.values():
            self.browser_combo.addItem(browser.spec.name, browser.spec.browser_id)
        if config.browser not in self._installed_browsers:
            self.browser_combo.addItem(f"{config.browser_spec.name} (não encontrado)", config.browser)
        self.browser_combo.setCurrentIndex(self.browser_combo.findData(config.browser))
        self.browser_combo.currentIndexChanged.connect(self._browser_changed)
        browser_form.addRow("Navegador:", self.browser_combo)

        initial_executable = config.browser_executable or find_executable(config.browser_spec) or ""
        self.executable_edit = QLineEdit(initial_executable)
        detect_button = QPushButton("Detectar")
        detect_button.clicked.connect(self._detect_executable)
        browse_executable_button = QPushButton("Procurar…")
        browse_executable_button.clicked.connect(self._browse_executable)
        browser_form.addRow("Executável:", self._row(self.executable_edit, detect_button, browse_executable_button))

        self.user_data_edit = QLineEdit(config.user_data_dir)
        reload_button = QPushButton("Recarregar perfis")
        reload_button.clicked.connect(self._reload_profiles)
        browse_data_button = QPushButton("Procurar…")
        browse_data_button.clicked.connect(self._browse_user_data_dir)
        browser_form.addRow("Diretório de dados:", self._row(self.user_data_edit, reload_button, browse_data_button))
        self.profiles_status = QLabel()
        browser_form.addRow("", self.profiles_status)
        layout.addWidget(browser_group)

        self.role_editors = {role: RoleEditor(role, config.profiles.get(role)) for role in ROLES}
        for role in ROLES:
            editor = self.role_editors[role]
            group = QGroupBox(DEFAULT_ROLE_LABELS[role])
            form = QFormLayout(group)
            form.addRow("Nome exibido:", editor.label_edit)
            form.addRow("Perfil do navegador:", editor.directory_combo)
            layout.addWidget(group)

        behavior_group = QGroupBox("Comportamento")
        behavior_form = QFormLayout(behavior_group)
        self.cancel_combo = QComboBox()
        self.cancel_combo.addItem("Não abrir o link", CANCEL_DO_NOTHING)
        self.cancel_combo.addItem("Abrir no perfil Pessoal", ROLE_PERSONAL)
        self.cancel_combo.addItem("Abrir no perfil Trabalho", ROLE_WORK)
        cancel_index = self.cancel_combo.findData(config.on_cancel)
        self.cancel_combo.setCurrentIndex(cancel_index if cancel_index >= 0 else 0)
        behavior_form.addRow("Ao cancelar:", self.cancel_combo)
        layout.addWidget(behavior_group)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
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
            QMessageBox.warning(self, self.windowTitle(), f"O {spec.name} não foi encontrado no sistema.")

    def _browse_executable(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Executável do navegador", "/usr/bin")
        if path:
            self.executable_edit.setText(path)

    def _browse_user_data_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Diretório de dados do navegador", self.user_data_edit.text())
        if path:
            self.user_data_edit.setText(path)
            self._reload_profiles()

    def _reload_profiles(self) -> None:
        try:
            profiles = read_profiles(Path(self.user_data_edit.text().strip()))
            self.profiles_status.setText(f"{len(profiles)} perfil(is) encontrado(s).")
        except ProfileReadError as error:
            profiles = []
            self.profiles_status.setText(str(error))
        for editor in self.role_editors.values():
            editor.populate(profiles)

    def _save(self) -> None:
        executable = self.executable_edit.text().strip()
        if not executable:
            QMessageBox.warning(self, self.windowTitle(), "Informe o executável do navegador.")
            return

        directories = {role: editor.directory() for role, editor in self.role_editors.items()}
        if not all(directories.values()):
            QMessageBox.warning(self, self.windowTitle(), "Escolha um perfil do navegador para Pessoal e para Trabalho.")
            return
        if directories[ROLE_PERSONAL] == directories[ROLE_WORK]:
            QMessageBox.warning(self, self.windowTitle(), "Pessoal e Trabalho precisam usar perfis diferentes.")
            return

        self.result_config = Config(
            browser=self._selected_browser_id(),
            browser_executable=executable,
            user_data_dir=self.user_data_edit.text().strip(),
            on_cancel=self.cancel_combo.currentData(),
            remember_domains=self._base_config.remember_domains,
            profiles={role: ProfileSlot(editor.label(), editor.directory()) for role, editor in self.role_editors.items()},
        )
        self.accept()


def edit_settings(config: Config) -> Config | None:
    dialog = SettingsDialog(config)
    dialog.exec()
    return dialog.result_config
