#!/bin/sh
set -eu

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$project_dir"

if ! command -v python3 >/dev/null 2>&1; then
    echo "error: python3 not found." >&2
    exit 1
fi

message() {
    python3 -m edge_profile_picker.i18n "$@"
}

python_has_pyqt6() {
    python3 -c "import PyQt6.QtWidgets" >/dev/null 2>&1
}

install_pyqt6() {
    if command -v pacman >/dev/null 2>&1; then
        set -- sudo pacman -S --needed python-pyqt6
    elif command -v apt-get >/dev/null 2>&1; then
        set -- sudo apt-get install -y python3-pyqt6
    elif command -v dnf >/dev/null 2>&1; then
        set -- sudo dnf install -y python3-pyqt6
    elif command -v zypper >/dev/null 2>&1; then
        set -- sudo zypper install -y python3-PyQt6
    else
        message shell.pyqt_manual >&2
        exit 1
    fi
    printf '%s %s ' "$(message shell.pyqt_missing "command=$*")" "$(message prompt.yes_no_hint)"
    read -r answer || answer=""
    if python3 -m edge_profile_picker.i18n --is-yes "$answer"; then
        "$@"
    else
        message shell.pyqt_required >&2
        exit 1
    fi
}

if ! python_has_pyqt6; then
    install_pyqt6
    python_has_pyqt6 || { message shell.pyqt_still_missing >&2; exit 1; }
fi

exec python3 -m edge_profile_picker.installer install "$@"
