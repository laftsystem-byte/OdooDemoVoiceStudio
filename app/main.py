"""
OdooDemoVoiceStudio - Main GUI Application
Egyptian Arabic Voiceover Generator for Demo Videos

A desktop application using CustomTkinter for generating Egyptian Arabic
voiceovers with voice cloning support.
"""

import os
import sys
import json
import shutil
import threading
import webbrowser
from pathlib import Path
from typing import Optional, List, Dict, Any, Callable
from datetime import datetime

# Ensure UTF-8 encoding for Windows console
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Import customtkinter with fallback
try:
    import customtkinter as ctk
    from customtkinter import CTkImage
    CTK_AVAILABLE = True
except ImportError:
    CTK_AVAILABLE = False
    print("CustomTkinter not installed. Install with: pip install customtkinter")

# Import PIL for images
try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# Import audio playback
try:
    import sounddevice as sd
    import soundfile as sf
    AUDIO_PLAYBACK_AVAILABLE = True
except ImportError:
    AUDIO_PLAYBACK_AVAILABLE = False
    print("Audio playback not available. Install: pip install sounddevice soundfile")

# Local imports
from .config_manager import ConfigManager, get_config_manager, AppConfig
from .script_parser import ScriptParser, NarrationSegment
from .tts_engine import TTSEngineManager, validate_reference_audio, normalize_reference_audio
from .audio_merger import AudioMerger, MergeConfig, MergeResult


class SegmentCard(ctk.CTkFrame):
    """A card widget representing a single narration segment."""
    
    def __init__(
        self,
        master,
        segment: NarrationSegment,
        on_generate: Callable[[str], None],
        on_play: Callable[[str], None],
        on_text_change: Callable[[str, str], None],
        on_open_folder: Callable[[str], None],
        **kwargs
    ):
        super().__init__(master, **kwargs)
        
        self.segment = segment
        self.on_generate = on_generate
        self.on_play = on_play
        self.on_text_change = on_text_change
        self.on_open_folder = on_open_folder
        
        self.configure(fg_color=("gray90", "gray17"), corner_radius=8)
        
        self._build_ui()
    
    def _build_ui(self):
        """Build the segment card UI."""
        # Header row: ID, timing, status
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=10, pady=(10, 5))
        
        # Segment ID
        self.id_label = ctk.CTkLabel(
            header_frame,
            text=f"#{self.segment.id}",
            font=ctk.CTkFont(size=14, weight="bold"),
            width=50
        )
        self.id_label.pack(side="left")
        
        # Timing
        timing_text = f"{self.segment.start_sec:.1f}s → {self.segment.end_sec:.1f}s ({self.segment.duration_sec:.1f}s)"
        self.timing_label = ctk.CTkLabel(
            header_frame,
            text=timing_text,
            font=ctk.CTkFont(size=12),
            text_color=("gray50", "gray60")
        )
        self.timing_label.pack(side="left", padx=10)
        
        # Status indicator
        self.status_label = ctk.CTkLabel(
            header_frame,
            text=self._get_status_text(),
            font=ctk.CTkFont(size=11),
            text_color=self._get_status_color()
        )
        self.status_label.pack(side="right")
        
        # Text area (editable)
        self.text_entry = ctk.CTkTextbox(
            self,
            height=60,
            font=ctk.CTkFont(size=13),
            wrap="word"
        )
        self.text_entry.pack(fill="x", padx=10, pady=5)
        self.text_entry.insert("1.0", self.segment.text)
        self.text_entry.bind("<FocusOut>", self._on_text_focus_out)
        self.text_entry.bind("<KeyRelease>", self._on_text_key)
        
        # Button row
        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.pack(fill="x", padx=10, pady=(5, 10))
        
        self.generate_btn = ctk.CTkButton(
            button_frame,
            text="Generate",
            width=90,
            height=28,
            font=ctk.CTkFont(size=12),
            command=self._on_generate_click
        )
        self.generate_btn.pack(side="left", padx=(0, 5))
        
        self.play_btn = ctk.CTkButton(
            button_frame,
            text="▶ Play",
            width=70,
            height=28,
            font=ctk.CTkFont(size=12),
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=self._on_play_click,
            state="disabled" if not self.segment.is_generated else "normal"
        )
        self.play_btn.pack(side="left", padx=(0, 5))
        
        self.folder_btn = ctk.CTkButton(
            button_frame,
            text="📁",
            width=35,
            height=28,
            font=ctk.CTkFont(size=12),
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=self._on_folder_click,
            state="disabled" if not self.segment.audio_path else "normal"
        )
        self.folder_btn.pack(side="left")
        
        # Progress/status on right
        self.progress_label = ctk.CTkLabel(
            button_frame,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=("gray50", "gray60")
        )
        self.progress_label.pack(side="right")
    
    def _get_status_text(self) -> str:
        """Get status text based on segment state."""
        if self.segment.generation_status == "done":
            return "✓ Ready"
        elif self.segment.generation_status == "generating":
            return "⏳ Generating..."
        elif self.segment.generation_status == "error":
            return "✗ Error"
        return "○ Pending"
    
    def _get_status_color(self) -> str:
        """Get status color based on segment state."""
        if self.segment.generation_status == "done":
            return "green"
        elif self.segment.generation_status == "generating":
            return "orange"
        elif self.segment.generation_status == "error":
            return "red"
        return ("gray50", "gray60")
    
    def _on_text_focus_out(self, event):
        """Handle text focus out - save changes."""
        new_text = self.text_entry.get("1.0", "end-1c").strip()
        if new_text != self.segment.text:
            self.on_text_change(self.segment.id, new_text)
    
    def _on_text_key(self, event):
        """Handle text key release - mark as modified."""
        pass  # Could add visual indicator for unsaved changes
    
    def _on_generate_click(self):
        """Handle generate button click."""
        # Update text first
        new_text = self.text_entry.get("1.0", "end-1c").strip()
        if new_text != self.segment.text:
            self.on_text_change(self.segment.id, new_text)
        self.on_generate(self.segment.id)
    
    def _on_play_click(self):
        """Handle play button click."""
        self.on_play(self.segment.id)
    
    def _on_folder_click(self):
        """Handle folder button click."""
        self.on_open_folder(self.segment.id)
    
    def update_status(self, status: str, message: str = ""):
        """Update the segment status display."""
        self.segment.generation_status = status
        self.status_label.configure(
            text=self._get_status_text(),
            text_color=self._get_status_color()
        )
        self.progress_label.configure(text=message)
        
        # Update button states
        if status == "done":
            self.segment.is_generated = True
            self.play_btn.configure(state="normal")
            self.folder_btn.configure(state="normal")
        elif status == "generating":
            self.generate_btn.configure(state="disabled")
        else:
            self.generate_btn.configure(state="normal")
    
    def set_generating(self, is_generating: bool):
        """Set generating state."""
        if is_generating:
            self.generate_btn.configure(state="disabled", text="...")
        else:
            self.generate_btn.configure(state="normal", text="Generate")


class SettingsDialog(ctk.CTkToplevel):
    """Settings dialog window."""
    
    def __init__(self, master, config_manager: ConfigManager, tts_manager: TTSEngineManager):
        super().__init__(master)
        
        self.config_manager = config_manager
        self.tts_manager = tts_manager
        self.result = None
        
        self.title("Settings")
        self.geometry("500x450")
        self.resizable(False, False)
        
        # Make modal
        self.transient(master)
        self.grab_set()
        
        self._build_ui()
        
        # Center on parent
        self.update_idletasks()
        x = master.winfo_x() + (master.winfo_width() - 500) // 2
        y = master.winfo_y() + (master.winfo_height() - 450) // 2
        self.geometry(f"+{x}+{y}")
    
    def _build_ui(self):
        """Build the settings dialog UI."""
        # Main container with padding
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=20, pady=20)
        
        # TTS Engine Section
        engine_label = ctk.CTkLabel(
            container,
            text="TTS Engine",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        engine_label.pack(anchor="w", pady=(0, 5))
        
        # Engine dropdown
        engines = self.tts_manager.get_available_engines()
        engine_names = [e.name for e in engines]
        engine_display = {e.name: f"{e.display_name} {'✓' if e.available else '✗'}" for e in engines}
        
        self.engine_var = ctk.StringVar(value=self.config_manager.config.tts_engine)
        self.engine_dropdown = ctk.CTkComboBox(
            container,
            values=list(engine_display.values()),
            variable=self.engine_var,
            width=400,
            state="readonly"
        )
        # Set current value
        current_engine = self.config_manager.config.tts_engine
        if current_engine in engine_display:
            self.engine_dropdown.set(engine_display[current_engine])
        self.engine_dropdown.pack(anchor="w", pady=(0, 15))
        
        # Store mapping for retrieval
        self._engine_map = {v: k for k, v in engine_display.items()}
        
        # GPU Section
        gpu_label = ctk.CTkLabel(
            container,
            text="GPU Acceleration",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        gpu_label.pack(anchor="w", pady=(0, 5))
        
        self.gpu_var = ctk.BooleanVar(value=self.config_manager.config.use_gpu)
        self.gpu_checkbox = ctk.CTkCheckBox(
            container,
            text="Use GPU if available (CUDA)",
            variable=self.gpu_var
        )
        self.gpu_checkbox.pack(anchor="w", pady=(0, 15))
        
        # Timing Mode Section
        timing_label = ctk.CTkLabel(
            container,
            text="Timing Mode",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        timing_label.pack(anchor="w", pady=(0, 5))
        
        timing_modes = {
            "pad_or_trim": "Pad or Trim (adjust to exact timing)",
            "gentle_tempo": "Gentle Tempo (speed up/slow down speech)",
            "natural": "Natural (keep original speech length)"
        }
        
        self.timing_var = ctk.StringVar(value=self.config_manager.config.timing_mode)
        self.timing_dropdown = ctk.CTkComboBox(
            container,
            values=list(timing_modes.values()),
            width=400,
            state="readonly"
        )
        current_timing = self.config_manager.config.timing_mode
        if current_timing in timing_modes:
            self.timing_dropdown.set(timing_modes[current_timing])
        self.timing_dropdown.pack(anchor="w", pady=(0, 15))
        
        self._timing_map = {v: k for k, v in timing_modes.items()}
        
        # FFmpeg Path Section
        ffmpeg_label = ctk.CTkLabel(
            container,
            text="FFmpeg Path",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        ffmpeg_label.pack(anchor="w", pady=(0, 5))
        
        ffmpeg_frame = ctk.CTkFrame(container, fg_color="transparent")
        ffmpeg_frame.pack(fill="x", pady=(0, 15))
        
        self.ffmpeg_entry = ctk.CTkEntry(
            ffmpeg_frame,
            width=340,
            placeholder_text="Auto-detected"
        )
        if self.config_manager.config.ffmpeg_path:
            self.ffmpeg_entry.insert(0, self.config_manager.config.ffmpeg_path)
        self.ffmpeg_entry.pack(side="left", padx=(0, 5))
        
        self.ffmpeg_browse_btn = ctk.CTkButton(
            ffmpeg_frame,
            text="Browse",
            width=55,
            command=self._browse_ffmpeg
        )
        self.ffmpeg_browse_btn.pack(side="left")
        
        # Spacer
        spacer = ctk.CTkFrame(container, fg_color="transparent", height=30)
        spacer.pack(fill="x")
        
        # Buttons
        button_frame = ctk.CTkFrame(container, fg_color="transparent")
        button_frame.pack(fill="x", side="bottom")
        
        self.cancel_btn = ctk.CTkButton(
            button_frame,
            text="Cancel",
            width=100,
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=self._on_cancel
        )
        self.cancel_btn.pack(side="right", padx=(5, 0))
        
        self.save_btn = ctk.CTkButton(
            button_frame,
            text="Save",
            width=100,
            command=self._on_save
        )
        self.save_btn.pack(side="right")
    
    def _browse_ffmpeg(self):
        """Browse for FFmpeg executable."""
        from tkinter import filedialog
        path = filedialog.askopenfilename(
            title="Select FFmpeg Executable",
            filetypes=[("Executable", "*.exe"), ("All Files", "*.*")]
        )
        if path:
            self.ffmpeg_entry.delete(0, "end")
            self.ffmpeg_entry.insert(0, path)
    
    def _on_save(self):
        """Save settings and close."""
        # Get selected engine
        engine_display = self.engine_dropdown.get()
        engine_name = self._engine_map.get(engine_display, "cairo-tts")
        
        # Get timing mode
        timing_display = self.timing_dropdown.get()
        timing_mode = self._timing_map.get(timing_display, "pad_or_trim")
        
        # Update config
        self.config_manager.update(
            tts_engine=engine_name,
            use_gpu=self.gpu_var.get(),
            timing_mode=timing_mode,
            ffmpeg_path=self.ffmpeg_entry.get() or ""
        )
        
        self.result = True
        self.destroy()
    
    def _on_cancel(self):
        """Cancel and close."""
        self.result = False
        self.destroy()


class OdooDemoVoiceStudioApp(ctk.CTk):
    """Main application window."""
    
    APP_NAME = "OdooDemoVoiceStudio"
    APP_VERSION = "1.0.0"
    
    def __init__(self):
        super().__init__()
        
        # Initialize managers
        self.config_manager = get_config_manager()
        self.script_parser = ScriptParser()
        self.tts_manager = TTSEngineManager(use_gpu=self.config_manager.config.use_gpu)
        self.audio_merger = AudioMerger(
            ffmpeg_path=self.config_manager.config.ffmpeg_path or None
        )
        
        # State
        self.current_project_name: Optional[str] = None
        self.current_project_path: Optional[Path] = None
        self.segment_cards: Dict[str, SegmentCard] = {}
        self.video_path: Optional[str] = None
        self.reference_voice_path: Optional[str] = None
        self._playback_stream = None
        self._generation_thread: Optional[threading.Thread] = None
        self._cancel_generation = threading.Event()
        
        # Configure window
        self.title(f"{self.APP_NAME} - Egyptian Arabic Voiceover Generator")
        self.geometry(f"{self.config_manager.config.window_width}x{self.config_manager.config.window_height}")
        self.minsize(1000, 700)
        
        # Set theme
        ctk.set_appearance_mode(self.config_manager.config.theme)
        ctk.set_default_color_theme("blue")
        
        # Build UI
        self._build_ui()
        
        # Initialize TTS engine
        self._init_tts_engine()
        
        # Check dependencies
        self.after(500, self._check_dependencies)
    
    def _build_ui(self):
        """Build the main application UI."""
        # Configure grid
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        
        # === Top Toolbar ===
        self._build_toolbar()
        
        # === Main Content Area ===
        self._build_main_content()
        
        # === Bottom Status Bar ===
        self._build_status_bar()
    
    def _build_toolbar(self):
        """Build the top toolbar."""
        toolbar = ctk.CTkFrame(self, height=50, corner_radius=0)
        toolbar.grid(row=0, column=0, sticky="ew", padx=0, pady=0)
        toolbar.grid_columnconfigure(10, weight=1)  # Spacer
        
        # Project section
        self.new_project_btn = ctk.CTkButton(
            toolbar,
            text="New Project",
            width=100,
            command=self._new_project
        )
        self.new_project_btn.grid(row=0, column=0, padx=(10, 5), pady=10)
        
        self.open_project_btn = ctk.CTkButton(
            toolbar,
            text="Open Project",
            width=100,
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=self._open_project
        )
        self.open_project_btn.grid(row=0, column=1, padx=5, pady=10)
        
        # Separator
        sep1 = ctk.CTkFrame(toolbar, width=2, height=30, fg_color=("gray70", "gray40"))
        sep1.grid(row=0, column=2, padx=10, pady=10)
        
        # Reference Voice section
        self.voice_label = ctk.CTkLabel(toolbar, text="Voice:", font=ctk.CTkFont(size=12))
        self.voice_label.grid(row=0, column=3, padx=(5, 2), pady=10)
        
        self.voice_btn = ctk.CTkButton(
            toolbar,
            text="Select Voice...",
            width=120,
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=self._select_reference_voice
        )
        self.voice_btn.grid(row=0, column=4, padx=5, pady=10)
        
        self.test_voice_btn = ctk.CTkButton(
            toolbar,
            text="Test Voice",
            width=90,
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=self._test_voice_sample,
            state="disabled"
        )
        self.test_voice_btn.grid(row=0, column=5, padx=5, pady=10)
        
        # Separator
        sep2 = ctk.CTkFrame(toolbar, width=2, height=30, fg_color=("gray70", "gray40"))
        sep2.grid(row=0, column=6, padx=10, pady=10)
        
        # Video section
        self.video_btn = ctk.CTkButton(
            toolbar,
            text="Load Video...",
            width=100,
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=self._select_video
        )
        self.video_btn.grid(row=0, column=7, padx=5, pady=10)
        
        self.video_label = ctk.CTkLabel(
            toolbar,
            text="No video loaded",
            font=ctk.CTkFont(size=11),
            text_color=("gray50", "gray60")
        )
        self.video_label.grid(row=0, column=8, padx=5, pady=10)
        
        # Spacer
        spacer = ctk.CTkFrame(toolbar, fg_color="transparent")
        spacer.grid(row=0, column=10, sticky="ew")
        
        # Settings button (right side)
        self.settings_btn = ctk.CTkButton(
            toolbar,
            text="⚙",
            width=35,
            font=ctk.CTkFont(size=16),
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=self._open_settings
        )
        self.settings_btn.grid(row=0, column=11, padx=(5, 10), pady=10)
    
    def _build_main_content(self):
        """Build the main content area."""
        # Main container
        main_frame = ctk.CTkFrame(self, fg_color="transparent")
        main_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)
        main_frame.grid_columnconfigure(0, weight=1)
        main_frame.grid_columnconfigure(1, weight=2)
        main_frame.grid_rowconfigure(0, weight=1)
        
        # === Left Panel: Script Input ===
        left_panel = ctk.CTkFrame(main_frame)
        left_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 5), pady=0)
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)
        
        # Script header
        script_header = ctk.CTkFrame(left_panel, fg_color="transparent")
        script_header.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        
        script_label = ctk.CTkLabel(
            script_header,
            text="Script Input",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        script_label.pack(side="left")
        
        self.format_label = ctk.CTkLabel(
            script_header,
            text="JSON / Timestamped / Plain",
            font=ctk.CTkFont(size=11),
            text_color=("gray50", "gray60")
        )
        self.format_label.pack(side="right")
        
        # Script text area
        self.script_text = ctk.CTkTextbox(
            left_panel,
            font=ctk.CTkFont(size=12),
            wrap="word"
        )
        self.script_text.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 5))
        
        # Insert example
        example_script = '''[
  {"id": "1", "start_sec": 0, "end_sec": 8, "text": "أهلاً بيكم في شرح موديول المبيعات في Odoo"},
  {"id": "2", "start_sec": 8, "end_sec": 18, "text": "أول حاجة هنفتح صفحة الـ POS ونشوف الـ products"},
  {"id": "3", "start_sec": 18, "end_sec": 25, "text": "دلوقتي هنضيف Invoice جديدة ونشوف الـ Workflow"}
]'''
        self.script_text.insert("1.0", example_script)
        
        # Script buttons
        script_buttons = ctk.CTkFrame(left_panel, fg_color="transparent")
        script_buttons.grid(row=2, column=0, sticky="ew", padx=10, pady=10)
        
        self.load_script_btn = ctk.CTkButton(
            script_buttons,
            text="Load from File",
            width=110,
            fg_color=("gray70", "gray30"),
            hover_color=("gray60", "gray40"),
            command=self._load_script_file
        )
        self.load_script_btn.pack(side="left", padx=(0, 5))
        
        self.parse_script_btn = ctk.CTkButton(
            script_buttons,
            text="Parse Script",
            width=110,
            command=self._parse_script
        )
        self.parse_script_btn.pack(side="left")
        
        # === Right Panel: Segments ===
        right_panel = ctk.CTkFrame(main_frame)
        right_panel.grid(row=0, column=1, sticky="nsew", padx=(5, 0), pady=0)
        right_panel.grid_rowconfigure(1, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)
        
        # Segments header
        segments_header = ctk.CTkFrame(right_panel, fg_color="transparent")
        segments_header.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        
        segments_label = ctk.CTkLabel(
            segments_header,
            text="Narration Segments",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        segments_label.pack(side="left")
        
        self.segments_count_label = ctk.CTkLabel(
            segments_header,
            text="0 segments",
            font=ctk.CTkFont(size=11),
            text_color=("gray50", "gray60")
        )
        self.segments_count_label.pack(side="left", padx=10)
        
        # Generate All button
        self.generate_all_btn = ctk.CTkButton(
            segments_header,
            text="Generate All",
            width=100,
            command=self._generate_all_segments,
            state="disabled"
        )
        self.generate_all_btn.pack(side="right", padx=(5, 0))
        
        # Build Final button
        self.build_final_btn = ctk.CTkButton(
            segments_header,
            text="Build Final Video",
            width=120,
            fg_color="green",
            hover_color="#1a7a1a",
            command=self._build_final_video,
            state="disabled"
        )
        self.build_final_btn.pack(side="right")
        
        # Segments scroll area
        self.segments_scroll = ctk.CTkScrollableFrame(right_panel)
        self.segments_scroll.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.segments_scroll.grid_columnconfigure(0, weight=1)
        
        # Placeholder
        self.segments_placeholder = ctk.CTkLabel(
            self.segments_scroll,
            text="Parse a script to see segments here",
            font=ctk.CTkFont(size=13),
            text_color=("gray50", "gray60")
        )
        self.segments_placeholder.grid(row=0, column=0, pady=50)
    
    def _build_status_bar(self):
        """Build the bottom status bar."""
        status_bar = ctk.CTkFrame(self, height=30, corner_radius=0)
        status_bar.grid(row=2, column=0, sticky="ew", padx=0, pady=0)
        status_bar.grid_columnconfigure(1, weight=1)
        
        # Status text
        self.status_label = ctk.CTkLabel(
            status_bar,
            text="Ready",
            font=ctk.CTkFont(size=11),
            text_color=("gray50", "gray60")
        )
        self.status_label.grid(row=0, column=0, padx=10, pady=5)
        
        # Progress bar (hidden by default)
        self.progress_bar = ctk.CTkProgressBar(status_bar, width=200)
        self.progress_bar.grid(row=0, column=1, padx=10, pady=5, sticky="e")
        self.progress_bar.set(0)
        self.progress_bar.grid_remove()  # Hide initially
        
        # Engine indicator
        self.engine_label = ctk.CTkLabel(
            status_bar,
            text=f"Engine: {self.config_manager.config.tts_engine}",
            font=ctk.CTkFont(size=11),
            text_color=("gray50", "gray60")
        )
        self.engine_label.grid(row=0, column=2, padx=10, pady=5)
    
    def _init_tts_engine(self):
        """Initialize the TTS engine."""
        engine_name = self.config_manager.config.tts_engine
        
        if not self.tts_manager.select_engine(engine_name):
            # Try to select best available
            if self.tts_manager.select_best_available():
                selected = self.tts_manager.get_current_engine_name()
                self.set_status(f"Using {selected} (preferred {engine_name} not available)")
                self.engine_label.configure(text=f"Engine: {selected}")
            else:
                self.set_status("No TTS engine available - check installation")
        else:
            self.engine_label.configure(text=f"Engine: {engine_name}")
        
        # Load reference voice if set
        if self.config_manager.config.reference_voice_path:
            path = self.config_manager.config.reference_voice_path
            if Path(path).exists():
                self._set_reference_voice(path)
    
    def _check_dependencies(self):
        """Check for required dependencies and show warnings."""
        warnings = []
        
        # Check FFmpeg
        available, msg = self.audio_merger.is_ffmpeg_available()
        if not available:
            warnings.append(f"FFmpeg: {msg}")
        
        # Check TTS engines
        working = self.tts_manager.get_working_engines()
        if not working:
            warnings.append(
                "No TTS engines available.\n"
                "Install cairo-tts: pip install cairo-tts\n"
                "Or Coqui TTS: pip install TTS"
            )
        
        # Show warnings if any
        if warnings:
            warning_text = "\n\n".join(warnings)
            self._show_message("Dependency Check", warning_text, "warning")
    
    def set_status(self, message: str):
        """Update the status bar message."""
        self.status_label.configure(text=message)
    
    def show_progress(self, value: float, message: str = ""):
        """Show and update progress bar."""
        self.progress_bar.grid()
        self.progress_bar.set(value)
        if message:
            self.set_status(message)
    
    def hide_progress(self):
        """Hide the progress bar."""
        self.progress_bar.grid_remove()
        self.progress_bar.set(0)
    
    def _show_message(self, title: str, message: str, msg_type: str = "info"):
        """Show a message dialog."""
        dialog = ctk.CTkToplevel(self)
        dialog.title(title)
        dialog.geometry("400x200")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        
        # Center on parent
        dialog.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - 400) // 2
        y = self.winfo_y() + (self.winfo_height() - 200) // 2
        dialog.geometry(f"+{x}+{y}")
        
        # Icon based on type
        icons = {"info": "ℹ", "warning": "⚠", "error": "✗", "success": "✓"}
        colors = {"info": "blue", "warning": "orange", "error": "red", "success": "green"}
        
        icon_label = ctk.CTkLabel(
            dialog,
            text=icons.get(msg_type, "ℹ"),
            font=ctk.CTkFont(size=36),
            text_color=colors.get(msg_type, "blue")
        )
        icon_label.pack(pady=(20, 10))
        
        msg_label = ctk.CTkLabel(
            dialog,
            text=message,
            font=ctk.CTkFont(size=12),
            wraplength=350
        )
        msg_label.pack(pady=10, padx=20)
        
        ok_btn = ctk.CTkButton(dialog, text="OK", width=80, command=dialog.destroy)
        ok_btn.pack(pady=10)
    
    # === Project Management ===
    
    def _new_project(self):
        """Create a new project."""
        from tkinter import simpledialog
        
        name = simpledialog.askstring(
            "New Project",
            "Enter project name:",
            parent=self
        )
        
        if name:
            # Sanitize name
            name = "".join(c for c in name if c.isalnum() or c in " -_").strip()
            if not name:
                self._show_message("Error", "Invalid project name", "error")
                return
            
            self.current_project_name = name
            self.current_project_path = self.config_manager.get_project_path(name)
            
            # Clear segments
            self._clear_segments()
            self.script_text.delete("1.0", "end")
            
            self.set_status(f"Created project: {name}")
            self.title(f"{self.APP_NAME} - {name}")
    
    def _open_project(self):
        """Open an existing project."""
        from tkinter import filedialog
        
        projects_dir = self.config_manager.projects_dir
        path = filedialog.askdirectory(
            title="Select Project Folder",
            initialdir=str(projects_dir)
        )
        
        if path:
            path = Path(path)
            self.current_project_name = path.name
            self.current_project_path = path
            
            # Try to load script.json
            script_file = path / "script.json"
            if script_file.exists():
                try:
                    with open(script_file, "r", encoding="utf-8") as f:
                        content = f.read()
                    self.script_text.delete("1.0", "end")
                    self.script_text.insert("1.0", content)
                    self._parse_script()
                except Exception as e:
                    self._show_message("Error", f"Could not load script: {e}", "error")
            
            self.set_status(f"Opened project: {self.current_project_name}")
            self.title(f"{self.APP_NAME} - {self.current_project_name}")
    
    # === Voice Selection ===
    
    def _select_reference_voice(self):
        """Select a reference voice file."""
        from tkinter import filedialog
        
        path = filedialog.askopenfilename(
            title="Select Reference Voice",
            initialdir=str(self.config_manager.voices_dir),
            filetypes=[
                ("Audio Files", "*.wav *.mp3 *.m4a *.flac *.ogg"),
                ("WAV Files", "*.wav"),
                ("All Files", "*.*")
            ]
        )
        
        if path:
            self._set_reference_voice(path)
    
    def _set_reference_voice(self, path: str):
        """Set and validate reference voice."""
        # Validate
        is_valid, message = validate_reference_audio(path)
        
        if not is_valid:
            self._show_message("Invalid Audio", message, "error")
            return
        
        # Normalize if needed
        path = Path(path)
        normalized_path = self.config_manager.voices_dir / f"normalized_{path.stem}.wav"
        
        self.set_status("Normalizing reference audio...")
        success, msg = normalize_reference_audio(
            str(path),
            str(normalized_path),
            ffmpeg_path=self.config_manager.config.ffmpeg_path or None
        )
        
        if success:
            self.reference_voice_path = str(normalized_path)
        else:
            # Use original if normalization failed
            self.reference_voice_path = str(path)
            self.set_status(f"Using original audio (normalization failed: {msg})")
        
        # Set in TTS manager
        if self.tts_manager.set_reference_voice(self.reference_voice_path):
            self.voice_btn.configure(text=path.stem[:15] + "..." if len(path.stem) > 15 else path.stem)
            self.test_voice_btn.configure(state="normal")
            self.config_manager.update(reference_voice_path=self.reference_voice_path)
            self.set_status(f"Reference voice loaded: {path.name}")
        else:
            self._show_message("Error", "Could not set reference voice", "error")
    
    def _test_voice_sample(self):
        """Generate a test voice sample."""
        if not self.reference_voice_path:
            self._show_message("Error", "No reference voice selected", "error")
            return
        
        test_text = "أهلاً وسهلاً، ده اختبار للصوت. Hello, this is a voice test."
        
        self.set_status("Generating test sample...")
        self.show_progress(0.3, "Generating test sample...")
        
        def generate():
            try:
                output_path = self.config_manager.voices_dir / "test_sample.wav"
                result = self.tts_manager.generate(test_text, str(output_path))
                
                self.after(0, lambda: self._on_test_complete(result, str(output_path)))
            except Exception as e:
                self.after(0, lambda: self._on_test_error(str(e)))
        
        thread = threading.Thread(target=generate, daemon=True)
        thread.start()
    
    def _on_test_complete(self, result, output_path: str):
        """Handle test generation completion."""
        self.hide_progress()
        
        if result.success:
            self.set_status("Test sample generated - playing...")
            self._play_audio(output_path)
        else:
            self._show_message("Generation Failed", result.error_message, "error")
            self.set_status("Test failed")
    
    def _on_test_error(self, error: str):
        """Handle test generation error."""
        self.hide_progress()
        self._show_message("Error", f"Test generation failed: {error}", "error")
        self.set_status("Test failed")
    
    # === Video Selection ===
    
    def _select_video(self):
        """Select a video file."""
        from tkinter import filedialog
        
        path = filedialog.askopenfilename(
            title="Select Demo Video",
            filetypes=[
                ("Video Files", "*.mp4 *.mkv *.mov *.webm *.avi"),
                ("MP4 Files", "*.mp4"),
                ("All Files", "*.*")
            ]
        )
        
        if path:
            self.video_path = path
            name = Path(path).name
            self.video_label.configure(text=name[:30] + "..." if len(name) > 30 else name)
            self.config_manager.update(last_video_path=path)
            
            # Get duration
            duration = self.audio_merger.ffmpeg.get_duration(path)
            if duration:
                self.set_status(f"Video loaded: {duration:.1f}s")
            
            self._update_build_button_state()
    
    # === Script Parsing ===
    
    def _load_script_file(self):
        """Load script from file."""
        from tkinter import filedialog
        
        path = filedialog.askopenfilename(
            title="Load Script",
            filetypes=[
                ("Script Files", "*.json *.txt"),
                ("JSON Files", "*.json"),
                ("Text Files", "*.txt"),
                ("All Files", "*.*")
            ]
        )
        
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                self.script_text.delete("1.0", "end")
                self.script_text.insert("1.0", content)
                self.set_status(f"Loaded script: {Path(path).name}")
            except Exception as e:
                self._show_message("Error", f"Could not load file: {e}", "error")
    
    def _parse_script(self):
        """Parse the script and display segments."""
        content = self.script_text.get("1.0", "end-1c").strip()
        
        if not content:
            self._show_message("Error", "No script content to parse", "error")
            return
        
        try:
            segments = self.script_parser.parse(content)
            
            if not segments:
                self._show_message("Error", "No segments found in script", "error")
                return
            
            # Update segment paths based on project
            if self.current_project_path:
                for seg in segments:
                    seg.audio_path = str(
                        self.current_project_path / "segments" / f"segment_{seg.id}.wav"
                    )
                    # Check if already generated
                    if Path(seg.audio_path).exists():
                        seg.is_generated = True
                        seg.generation_status = "done"
            
            self._display_segments(segments)
            self.set_status(f"Parsed {len(segments)} segments")
            
            # Save script to project
            if self.current_project_path:
                script_file = self.current_project_path / "script.json"
                self.script_parser.save_to_file(script_file)
                
        except Exception as e:
            self._show_message("Parse Error", str(e), "error")
    
    def _clear_segments(self):
        """Clear all segment cards."""
        for widget in self.segments_scroll.winfo_children():
            widget.destroy()
        self.segment_cards.clear()
        self.segments_count_label.configure(text="0 segments")
        self.generate_all_btn.configure(state="disabled")
        self._update_build_button_state()
    
    def _display_segments(self, segments: List[NarrationSegment]):
        """Display segment cards."""
        self._clear_segments()
        
        # Remove placeholder
        for widget in self.segments_scroll.winfo_children():
            widget.destroy()
        
        for i, segment in enumerate(segments):
            card = SegmentCard(
                self.segments_scroll,
                segment,
                on_generate=self._generate_segment,
                on_play=self._play_segment,
                on_text_change=self._on_segment_text_change,
                on_open_folder=self._open_segment_folder
            )
            card.grid(row=i, column=0, sticky="ew", padx=5, pady=5)
            self.segment_cards[segment.id] = card
        
        self.segments_count_label.configure(text=f"{len(segments)} segments")
        self.generate_all_btn.configure(state="normal")
        self._update_build_button_state()
    
    def _on_segment_text_change(self, segment_id: str, new_text: str):
        """Handle segment text change."""
        self.script_parser.update_segment(segment_id, text=new_text)
        
        # Mark as needing regeneration
        segment = self.script_parser.get_segment(segment_id)
        if segment and segment.is_generated:
            segment.is_generated = False
            segment.generation_status = "pending"
            if segment_id in self.segment_cards:
                self.segment_cards[segment_id].update_status("pending", "Text modified")
    
    def _update_build_button_state(self):
        """Update the Build Final Video button state."""
        has_segments = len(self.segment_cards) > 0
        has_video = self.video_path is not None
        has_generated = any(
            seg.is_generated for seg in self.script_parser.segments
        )
        
        if has_segments and has_video and has_generated:
            self.build_final_btn.configure(state="normal")
        else:
            self.build_final_btn.configure(state="disabled")
    
    # === Audio Generation ===
    
    def _generate_segment(self, segment_id: str):
        """Generate audio for a single segment."""
        segment = self.script_parser.get_segment(segment_id)
        if not segment:
            return
        
        if not self.reference_voice_path:
            self._show_message("Error", "Please select a reference voice first", "error")
            return
        
        if not self.current_project_path:
            self._show_message("Error", "Please create or open a project first", "error")
            return
        
        card = self.segment_cards.get(segment_id)
        if card:
            card.set_generating(True)
            card.update_status("generating", "Generating...")
        
        def generate():
            try:
                output_path = self.current_project_path / "segments" / f"segment_{segment_id}.wav"
                output_path.parent.mkdir(parents=True, exist_ok=True)
                
                result = self.tts_manager.generate(segment.text, str(output_path))
                
                self.after(0, lambda: self._on_segment_generated(segment_id, result, str(output_path)))
            except Exception as e:
                self.after(0, lambda: self._on_segment_error(segment_id, str(e)))
        
        thread = threading.Thread(target=generate, daemon=True)
        thread.start()
    
    def _on_segment_generated(self, segment_id: str, result, output_path: str):
        """Handle segment generation completion."""
        segment = self.script_parser.get_segment(segment_id)
        card = self.segment_cards.get(segment_id)
        
        if result.success:
            if segment:
                segment.audio_path = output_path
                segment.is_generated = True
                segment.generation_status = "done"
            
            if card:
                card.set_generating(False)
                duration_str = f"{result.duration_sec:.1f}s" if result.duration_sec else ""
                card.update_status("done", duration_str)
            
            self._update_build_button_state()
        else:
            if segment:
                segment.generation_status = "error"
                segment.error_message = result.error_message
            
            if card:
                card.set_generating(False)
                card.update_status("error", result.error_message[:30] + "...")
    
    def _on_segment_error(self, segment_id: str, error: str):
        """Handle segment generation error."""
        segment = self.script_parser.get_segment(segment_id)
        card = self.segment_cards.get(segment_id)
        
        if segment:
            segment.generation_status = "error"
            segment.error_message = error
        
        if card:
            card.set_generating(False)
            card.update_status("error", error[:30] + "...")
    
    def _generate_all_segments(self):
        """Generate all segments."""
        if not self.reference_voice_path:
            self._show_message("Error", "Please select a reference voice first", "error")
            return
        
        if not self.current_project_path:
            self._show_message("Error", "Please create or open a project first", "error")
            return
        
        segments = self.script_parser.segments
        if not segments:
            return
        
        # Disable button during generation
        self.generate_all_btn.configure(state="disabled", text="Generating...")
        self._cancel_generation.clear()
        
        def generate_all():
            total = len(segments)
            
            for i, segment in enumerate(segments):
                if self._cancel_generation.is_set():
                    break
                
                # Update progress
                progress = (i + 1) / total
                self.after(0, lambda p=progress, s=segment.id: self._update_generation_progress(p, f"Generating {s}..."))
                
                # Set card to generating
                self.after(0, lambda sid=segment.id: self._set_card_generating(sid, True))
                
                try:
                    output_path = self.current_project_path / "segments" / f"segment_{segment.id}.wav"
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    
                    result = self.tts_manager.generate(segment.text, str(output_path))
                    
                    self.after(0, lambda sid=segment.id, r=result, p=str(output_path): 
                              self._on_segment_generated(sid, r, p))
                except Exception as e:
                    self.after(0, lambda sid=segment.id, err=str(e): 
                              self._on_segment_error(sid, err))
            
            self.after(0, self._on_all_generated)
        
        self._generation_thread = threading.Thread(target=generate_all, daemon=True)
        self._generation_thread.start()
    
    def _set_card_generating(self, segment_id: str, is_generating: bool):
        """Set card generating state."""
        card = self.segment_cards.get(segment_id)
        if card:
            card.set_generating(is_generating)
            if is_generating:
                card.update_status("generating", "Generating...")
    
    def _update_generation_progress(self, progress: float, message: str):
        """Update generation progress."""
        self.show_progress(progress, message)
    
    def _on_all_generated(self):
        """Handle completion of all generations."""
        self.hide_progress()
        self.generate_all_btn.configure(state="normal", text="Generate All")
        self._update_build_button_state()
        
        # Count results
        done = sum(1 for s in self.script_parser.segments if s.generation_status == "done")
        total = len(self.script_parser.segments)
        
        self.set_status(f"Generated {done}/{total} segments")
    
    # === Audio Playback ===
    
    def _play_segment(self, segment_id: str):
        """Play a segment's audio."""
        segment = self.script_parser.get_segment(segment_id)
        if segment and segment.audio_path and Path(segment.audio_path).exists():
            self._play_audio(segment.audio_path)
    
    def _play_audio(self, path: str):
        """Play an audio file."""
        if not AUDIO_PLAYBACK_AVAILABLE:
            self._show_message("Error", "Audio playback not available", "error")
            return
        
        try:
            # Stop any current playback
            self._stop_playback()
            
            # Load and play
            audio, sample_rate = sf.read(path)
            sd.play(audio, sample_rate)
            self.set_status(f"Playing: {Path(path).name}")
            
        except Exception as e:
            self._show_message("Playback Error", str(e), "error")
    
    def _stop_playback(self):
        """Stop current audio playback."""
        if AUDIO_PLAYBACK_AVAILABLE:
            sd.stop()
    
    def _open_segment_folder(self, segment_id: str):
        """Open the segment's folder in file explorer."""
        segment = self.script_parser.get_segment(segment_id)
        if segment and segment.audio_path:
            folder = Path(segment.audio_path).parent
            if folder.exists():
                if sys.platform == "win32":
                    os.startfile(str(folder))
                elif sys.platform == "darwin":
                    subprocess.run(["open", str(folder)])
                else:
                    subprocess.run(["xdg-open", str(folder)])
    
    # === Final Video Build ===
    
    def _build_final_video(self):
        """Build the final video with merged audio."""
        if not self.video_path:
            self._show_message("Error", "Please load a video file first", "error")
            return
        
        if not self.current_project_path:
            self._show_message("Error", "Please create or open a project first", "error")
            return
        
        segments = [s for s in self.script_parser.segments if s.is_generated]
        if not segments:
            self._show_message("Error", "No generated segments to merge", "error")
            return
        
        self.build_final_btn.configure(state="disabled", text="Building...")
        self.show_progress(0, "Starting video build...")
        
        def build():
            try:
                output_path = self.current_project_path / "output" / "final_demo.mp4"
                output_path.parent.mkdir(parents=True, exist_ok=True)
                
                def progress_callback(p: float, msg: str):
                    self.after(0, lambda: self.show_progress(p, msg))
                
                result = self.audio_merger.build_final_demo(
                    segments,
                    self.video_path,
                    str(output_path),
                    progress_callback
                )
                
                self.after(0, lambda: self._on_build_complete(result))
                
            except Exception as e:
                self.after(0, lambda: self._on_build_error(str(e)))
        
        thread = threading.Thread(target=build, daemon=True)
        thread.start()
    
    def _on_build_complete(self, result: MergeResult):
        """Handle build completion."""
        self.hide_progress()
        self.build_final_btn.configure(state="normal", text="Build Final Video")
        
        if result.success:
            self.set_status(f"Video built successfully: {result.duration_sec:.1f}s")
            
            # Show success with option to open folder
            if result.warnings:
                warnings_text = "\n".join(result.warnings)
                self._show_message(
                    "Build Complete",
                    f"Video saved to:\n{result.output_path}\n\nWarnings:\n{warnings_text}",
                    "success"
                )
            else:
                self._show_message(
                    "Build Complete",
                    f"Video saved to:\n{result.output_path}",
                    "success"
                )
            
            # Open output folder
            if result.output_path:
                folder = Path(result.output_path).parent
                if sys.platform == "win32":
                    os.startfile(str(folder))
                elif sys.platform == "darwin":
                    subprocess.run(["open", str(folder)])
                else:
                    subprocess.run(["xdg-open", str(folder)])
        else:
            self._show_message("Build Failed", result.error_message, "error")
    
    def _on_build_error(self, error: str):
        """Handle build error."""
        self.hide_progress()
        self.build_final_btn.configure(state="normal", text="Build Final Video")
        self._show_message("Build Error", error, "error")
    
    # === Settings ===
    
    def _open_settings(self):
        """Open settings dialog."""
        dialog = SettingsDialog(self, self.config_manager, self.tts_manager)
        self.wait_window(dialog)
        
        if dialog.result:
            # Apply settings
            self._init_tts_engine()
            self.engine_label.configure(text=f"Engine: {self.config_manager.config.tts_engine}")
            
            # Update merger config
            self.audio_merger.config.timing_mode = self.config_manager.config.timing_mode
            if self.config_manager.config.ffmpeg_path:
                self.audio_merger.ffmpeg.ffmpeg_path = self.config_manager.config.ffmpeg_path


def main():
    """Main entry point."""
    if not CTK_AVAILABLE:
        print("Error: CustomTkinter is required but not installed.")
        print("Install with: pip install customtkinter")
        sys.exit(1)
    
    app = OdooDemoVoiceStudioApp()
    app.mainloop()


if __name__ == "__main__":
    main()
