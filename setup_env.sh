#!/bin/bash
# OdooDemoVoiceStudio - Environment Setup Script (Linux/Mac)

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_PATH="$PROJECT_ROOT/.venv"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${CYAN}========================================"
echo " OdooDemoVoiceStudio Setup"
echo -e "========================================${NC}"
echo "Project Path: $PROJECT_ROOT"
echo ""

# Check Python
echo -e "${YELLOW}[*] Checking Python installation...${NC}"
PYTHON_CMD=""
for cmd in python3 python; do
    if command -v $cmd &> /dev/null; then
        version=$($cmd --version 2>&1)
        if [[ $version =~ Python\ 3\.(10|11|12) ]]; then
            PYTHON_CMD=$cmd
            echo -e "${GREEN}[✓] Found: $version${NC}"
            break
        fi
    fi
done

if [ -z "$PYTHON_CMD" ]; then
    echo -e "${RED}[✗] Python 3.10, 3.11, or 3.12 is required${NC}"
    exit 1
fi

# Check FFmpeg
echo -e "${YELLOW}[*] Checking FFmpeg...${NC}"
if command -v ffmpeg &> /dev/null; then
    echo -e "${GREEN}[✓] FFmpeg is installed${NC}"
else
    echo -e "${YELLOW}[!] FFmpeg not found. Install with:${NC}"
    echo "    Ubuntu/Debian: sudo apt install ffmpeg"
    echo "    macOS: brew install ffmpeg"
fi

# Create venv
echo -e "${YELLOW}[*] Creating virtual environment...${NC}"
if [ -d "$VENV_PATH" ]; then
    echo "    Virtual environment exists. Skipping creation."
else
    $PYTHON_CMD -m venv "$VENV_PATH"
    echo -e "${GREEN}[✓] Created: $VENV_PATH${NC}"
fi

# Activate and install
source "$VENV_PATH/bin/activate"
pip="$VENV_PATH/bin/pip"

echo -e "${YELLOW}[*] Upgrading pip...${NC}"
$pip install --upgrade pip wheel setuptools

echo -e "${YELLOW}[*] Installing core dependencies...${NC}"
$pip install customtkinter pillow soundfile sounddevice numpy scipy pydub librosa

echo -e "${YELLOW}[*] Installing PyTorch (CPU)...${NC}"
$pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu

echo -e "${YELLOW}[*] Installing TTS engines...${NC}"
$pip install TTS || echo -e "${YELLOW}[!] Coqui TTS installation had issues${NC}"

# Verify
echo -e "${CYAN}========================================"
echo " Verification"
echo -e "========================================${NC}"

python3 << 'EOF'
import sys
print(f"Python: {sys.version}")

modules = ['customtkinter', 'soundfile', 'sounddevice', 'numpy', 'torch']
for mod in modules:
    try:
        __import__(mod)
        print(f"  [OK] {mod}")
    except ImportError as e:
        print(f"  [MISSING] {mod}: {e}")

try:
    from TTS.api import TTS
    print("  [OK] Coqui TTS")
except ImportError:
    print("  [NOT INSTALLED] Coqui TTS")
EOF

echo ""
echo -e "${GREEN}========================================"
echo " Setup Complete"
echo -e "========================================${NC}"
echo ""
echo "To run the application:"
echo "  ./run_app.sh"
echo ""
echo "Or manually:"
echo "  source .venv/bin/activate"
echo "  python -m app.main"
echo ""
