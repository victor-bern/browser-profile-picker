#!/bin/sh
set -eu

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$project_dir"

if ! command -v python3 >/dev/null 2>&1; then
    echo "erro: python3 não encontrado." >&2
    exit 1
fi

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
        echo "erro: instale o PyQt6 para Python 3 pelo gerenciador de pacotes da sua distribuição." >&2
        exit 1
    fi
    printf 'PyQt6 não está instalado. Executar "%s"? [s/N] ' "$*"
    read -r answer || answer=""
    case "$answer" in
        s|S|sim|y|Y|yes) "$@" ;;
        *) echo "Instalação cancelada: PyQt6 é necessário." >&2; exit 1 ;;
    esac
}

if ! python_has_pyqt6; then
    install_pyqt6
    python_has_pyqt6 || { echo "erro: PyQt6 continua indisponível." >&2; exit 1; }
fi

status=0
python3 -m edge_profile_picker.installer install "$@" || status=$?

if [ "$status" -eq 0 ]; then
    echo
    echo "Para trocar o navegador ou os perfis: botão Configurar… na janela de seleção"
    echo "ou execute: ~/.local/bin/edge-profile-picker --settings"
    echo "ou pelo terminal: ./install.sh --reconfigure"
fi
exit "$status"
