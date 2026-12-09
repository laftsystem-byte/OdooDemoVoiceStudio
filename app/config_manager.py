"""
Configuration Manager for OdooDemoVoiceStudio.
Handles saving/loading settings, reference voice paths, engine choice, and project paths.
"""

import json
import os
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass, field, asdict


@dataclass
class AppConfig:
    """Application configuration settings."""
    # TTS Engine settings
    tts_engine: str = "cairo-tts"  # "cairo-tts" or "xtts_v2"
    use_gpu: bool = True  # Auto-detected, can be overridden
    
    # Reference voice settings
    reference_voice_path: str = ""
    reference_voice_sample_rate: int = 24000
    
    # Audio settings
    output_sample_rate: int = 24000
    audio_format: str = "wav"
    
    # Timing settings
    timing_mode: str = "pad_or_trim"  # "pad_or_trim", "gentle_tempo", "natural"
    tempo_min: float = 0.85
    tempo_max: float = 1.25
    
    # Paths
    ffmpeg_path: str = ""  # Auto-detected if empty
    last_project_dir: str = ""
    last_video_path: str = ""
    
    # UI settings
    theme: str = "dark"
    window_width: int = 1400
    window_height: int = 900


class ConfigManager:
    """Manages application configuration persistence."""
    
    DEFAULT_CONFIG_FILENAME = "config.json"
    
    def __init__(self, app_root: Optional[Path] = None):
        """
        Initialize the config manager.
        
        Args:
            app_root: Root directory of the application. Defaults to parent of app/ folder.
        """
        if app_root is None:
            app_root = Path(__file__).parent.parent
        
        self.app_root = Path(app_root)
        self.config_path = self.app_root / self.DEFAULT_CONFIG_FILENAME
        self.config = AppConfig()
        
        # Ensure directories exist
        self._ensure_directories()
        
        # Load existing config or create default
        self.load()
    
    def _ensure_directories(self) -> None:
        """Ensure required directories exist."""
        dirs = [
            self.app_root / "assets" / "voices",
            self.app_root / "workspace" / "projects",
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)
    
    @property
    def voices_dir(self) -> Path:
        """Get the voices directory path."""
        return self.app_root / "assets" / "voices"
    
    @property
    def projects_dir(self) -> Path:
        """Get the projects directory path."""
        return self.app_root / "workspace" / "projects"
    
    def load(self) -> AppConfig:
        """
        Load configuration from file.
        
        Returns:
            Loaded configuration, or default if file doesn't exist.
        """
        if self.config_path.exists():
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                # Update config with loaded values
                for key, value in data.items():
                    if hasattr(self.config, key):
                        setattr(self.config, key, value)
                
            except (json.JSONDecodeError, IOError) as e:
                print(f"Warning: Could not load config from {self.config_path}: {e}")
                print("Using default configuration.")
        
        # Auto-detect GPU availability
        self._detect_gpu()
        
        # Auto-detect ffmpeg
        self._detect_ffmpeg()
        
        return self.config
    
    def save(self) -> bool:
        """
        Save current configuration to file.
        
        Returns:
            True if saved successfully, False otherwise.
        """
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(asdict(self.config), f, indent=2, ensure_ascii=False)
            return True
        except IOError as e:
            print(f"Error: Could not save config to {self.config_path}: {e}")
            return False
    
    def _detect_gpu(self) -> None:
        """Detect CUDA GPU availability."""
        try:
            import torch
            self.config.use_gpu = torch.cuda.is_available()
        except ImportError:
            self.config.use_gpu = False
    
    def _detect_ffmpeg(self) -> None:
        """Detect ffmpeg installation path."""
        import shutil
        
        if self.config.ffmpeg_path and Path(self.config.ffmpeg_path).exists():
            return
        
        # Check if ffmpeg is in PATH
        ffmpeg_in_path = shutil.which("ffmpeg")
        if ffmpeg_in_path:
            self.config.ffmpeg_path = ffmpeg_in_path
            return
        
        # Check common Windows locations
        common_paths = [
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe",
            Path.home() / "scoop" / "shims" / "ffmpeg.exe",
            Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages" / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe" / "ffmpeg-*" / "bin" / "ffmpeg.exe",
        ]
        
        for p in common_paths:
            p = Path(p)
            if p.exists():
                self.config.ffmpeg_path = str(p)
                return
            # Handle glob patterns
            if "*" in str(p):
                matches = list(p.parent.parent.glob(p.name))
                if matches:
                    self.config.ffmpeg_path = str(matches[0])
                    return
    
    def get_project_path(self, project_name: str) -> Path:
        """
        Get or create a project directory.
        
        Args:
            project_name: Name of the project.
            
        Returns:
            Path to the project directory.
        """
        project_path = self.projects_dir / project_name
        project_path.mkdir(parents=True, exist_ok=True)
        
        # Create project subdirectories
        (project_path / "segments").mkdir(exist_ok=True)
        (project_path / "output").mkdir(exist_ok=True)
        
        return project_path
    
    def update(self, **kwargs) -> None:
        """
        Update configuration values.
        
        Args:
            **kwargs: Configuration key-value pairs to update.
        """
        for key, value in kwargs.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
        self.save()
    
    def reset_to_defaults(self) -> None:
        """Reset configuration to default values."""
        self.config = AppConfig()
        self._detect_gpu()
        self._detect_ffmpeg()
        self.save()


def get_app_root() -> Path:
    """
    Determine the application root directory.
    Handles both Windows paths (D:\\ or C:\\) and development paths.
    
    Returns:
        Path to the application root.
    """
    # Check for Windows project paths
    windows_paths = [
        Path(r"D:\Projects\OdooDemoVoiceStudio"),
        Path(r"C:\Projects\OdooDemoVoiceStudio"),
    ]
    
    for p in windows_paths:
        if p.exists():
            print(f"[ConfigManager] Using project path: {p}")
            return p
    
    # Fallback to relative path from this file
    fallback = Path(__file__).parent.parent
    print(f"[ConfigManager] Using fallback path: {fallback}")
    return fallback


# Module-level singleton
_config_manager: Optional[ConfigManager] = None


def get_config_manager() -> ConfigManager:
    """Get the singleton ConfigManager instance."""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager(get_app_root())
    return _config_manager


if __name__ == "__main__":
    # Test the config manager
    cm = get_config_manager()
    print(f"App root: {cm.app_root}")
    print(f"Config path: {cm.config_path}")
    print(f"Voices dir: {cm.voices_dir}")
    print(f"Projects dir: {cm.projects_dir}")
    print(f"GPU available: {cm.config.use_gpu}")
    print(f"FFmpeg path: {cm.config.ffmpeg_path}")
    print(f"TTS engine: {cm.config.tts_engine}")
    
    # Test save/load
    cm.update(tts_engine="xtts_v2")
    cm.load()
    print(f"After reload - TTS engine: {cm.config.tts_engine}")
