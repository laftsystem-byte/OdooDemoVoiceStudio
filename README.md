# OdooDemoVoiceStudio

Egyptian Arabic Voiceover Generator for Demo Videos - A desktop application for generating professional voiceovers with voice cloning support.

## Features

- **Voice Cloning**: Clone your voice from a reference audio sample
- **Egyptian Arabic Support**: Optimized for Egyptian dialect with English code-switching
- **Multiple TTS Engines**: Cairo-TTS (primary) and XTTS-v2 (Coqui TTS) support
- **Script Formats**: JSON, timestamped text, or plain text input
- **Segment-by-Segment Control**: Preview, edit, and regenerate individual segments
- **Video Integration**: Merge voiceover with silent demo videos using FFmpeg
- **Timing Modes**: Pad/trim, tempo adjustment, or natural speech length
- **GPU Acceleration**: CUDA support for faster generation (optional)

## Requirements

- **Python**: 3.10, 3.11, or 3.12
- **FFmpeg**: For audio/video processing
- **Windows/Linux/macOS**: Cross-platform support

## Installation

### Windows (PowerShell)

```powershell
# 1. Clone or download the project to D:\Projects\OdooDemoVoiceStudio
#    (or C:\Projects\OdooDemoVoiceStudio if D:\ doesn't exist)

# 2. Run setup (CPU mode)
.\setup_env.ps1

# 3. For GPU acceleration (CUDA)
.\setup_env.ps1 -GPU

# 4. Launch the application
.\run_app.ps1
```

### Linux/macOS (Bash)

```bash
# 1. Run setup
chmod +x setup_env.sh run_app.sh
./setup_env.sh

# 2. Launch the application
./run_app.sh
```

### Manual Setup

```bash
# Create virtual environment
python -m venv .venv

# Activate (Windows)
.\.venv\Scripts\Activate.ps1

# Activate (Linux/Mac)
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# For GPU support (CUDA 12.1)
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu121

# Run
python -m app.main
```

## FFmpeg Installation

### Windows
```powershell
winget install Gyan.FFmpeg
```

### Linux (Ubuntu/Debian)
```bash
sudo apt install ffmpeg
```

### macOS
```bash
brew install ffmpeg
```

## Project Structure

```
OdooDemoVoiceStudio/
├── app/
│   ├── __init__.py
│   ├── main.py              # Desktop GUI entry point
│   ├── tts_engine.py        # TTS wrapper (Cairo-TTS + XTTS-v2)
│   ├── audio_merger.py      # FFmpeg alignment and video muxing
│   ├── script_parser.py     # Script parsing (JSON/timestamped/plain)
│   └── config_manager.py    # Settings and configuration
├── assets/
│   └── voices/              # Reference voice samples
├── workspace/
│   └── projects/            # Project folders with segments and output
├── requirements.txt
├── setup_env.ps1            # Windows setup script
├── setup_env.sh             # Linux/Mac setup script
├── run_app.ps1              # Windows launcher
└── run_app.sh               # Linux/Mac launcher
```

## Usage

### 1. Create/Open Project
Click "New Project" or "Open Project" to create a workspace for your demo.

### 2. Select Reference Voice
Click "Select Voice..." to choose a WAV file of your voice (minimum 2 seconds). The app will normalize it automatically.

### 3. Enter Script
Paste your script in one of these formats:

**JSON (Recommended)**
```json
[
  {"id": "1", "start_sec": 0, "end_sec": 8, "text": "أهلاً بيكم في شرح Odoo"},
  {"id": "2", "start_sec": 8, "end_sec": 18, "text": "هنفتح الـ POS ونشوف الخطوات"}
]
```

**Timestamped Text**
```
[00:00-00:08] أهلاً بيكم في شرح Odoo
[00:08-00:18] هنفتح الـ POS ونشوف الخطوات
```

**Plain Text** (auto-assigns timing)
```
أهلاً بيكم في شرح Odoo

هنفتح الـ POS ونشوف الخطوات
```

### 4. Generate Audio
- Click "Parse Script" to load segments
- Click "Generate All" or generate individual segments
- Preview with "Play" button
- Edit text and regenerate if pronunciation needs fixing

### 5. Build Final Video
- Click "Load Video..." to select your silent demo video
- Click "Build Final Video" to merge audio at correct timestamps
- Output saved to `workspace/projects/<project>/output/final_demo.mp4`

## Settings

Access settings via the ⚙ button:

- **TTS Engine**: Switch between Cairo-TTS and XTTS-v2
- **GPU Acceleration**: Enable/disable CUDA
- **Timing Mode**:
  - *Pad or Trim*: Adjusts audio to exact segment duration
  - *Gentle Tempo*: Speed up/slow down speech (0.85x-1.25x)
  - *Natural*: Keep original speech length
- **FFmpeg Path**: Override auto-detected path if needed

## Tips

### Pronunciation Fixes
If Arabic/English words are mispronounced:
1. Try phonetic spelling (e.g., "بوس" instead of "POS")
2. Add diacritics/tashkeel for clarity
3. Split long segments into shorter ones

### Reference Voice Quality
- Use a clean recording (no echo, background noise)
- 5-30 seconds of natural speech works best
- Include some English if your demos have English terms

### Performance
- GPU mode is significantly faster for XTTS-v2
- Cairo-TTS works well on CPU
- First run downloads model weights (~1-2 GB)

## Troubleshooting

### "FFmpeg not found"
Install FFmpeg and ensure it's in PATH, or set the path in Settings.

### "No TTS engine available"
Install TTS engines:
```bash
pip install cairo-tts   # For Egyptian Arabic
pip install TTS         # For XTTS-v2
```

### Audio playback not working
Install audio libraries:
```bash
pip install sounddevice soundfile
```

### Arabic text garbled
Ensure your terminal and files use UTF-8 encoding.

## License

MIT License - See LICENSE file for details.
