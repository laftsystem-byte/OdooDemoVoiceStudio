#!/bin/bash
# OdooDemoVoiceStudio - Application Launcher (Linux/Mac)

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_PATH="$PROJECT_ROOT/.venv"
VENV_PYTHON="$VENV_PATH/bin/python"

# Check venv
if [ ! -f "$VENV_PYTHON" ]; then
    echo "[!] Virtual environment not found."
    echo "    Run ./setup_env.sh first."
    exit 1
fi

cd "$PROJECT_ROOT"

echo "[*] Starting OdooDemoVoiceStudio..."
echo ""

export PYTHONIOENCODING=utf-8
"$VENV_PYTHON" -m app.main
