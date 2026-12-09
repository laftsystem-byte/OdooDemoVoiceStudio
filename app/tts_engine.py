"""
TTS Engine Wrapper for OdooDemoVoiceStudio.
Unified interface for Cairo-TTS (primary) and XTTS-v2 (selectable option).
Handles voice cloning, GPU/CPU detection, and graceful fallbacks.
"""

import os
import sys
import shutil
import tempfile
import subprocess
from pathlib import Path
from typing import Optional, Callable, Tuple, List, Dict, Any
from dataclasses import dataclass
from abc import ABC, abstractmethod
import threading


@dataclass
class TTSEngineInfo:
    """Information about an available TTS engine."""
    name: str
    display_name: str
    available: bool
    error_message: Optional[str] = None
    gpu_support: bool = False
    version: Optional[str] = None


@dataclass
class GenerationResult:
    """Result of TTS generation."""
    success: bool
    audio_path: Optional[str] = None
    duration_sec: Optional[float] = None
    error_message: Optional[str] = None
    

class BaseTTSEngine(ABC):
    """Abstract base class for TTS engines."""
    
    def __init__(self, use_gpu: bool = True):
        self.use_gpu = use_gpu
        self.reference_audio: Optional[str] = None
        self._model = None
        self._lock = threading.Lock()
    
    @abstractmethod
    def get_info(self) -> TTSEngineInfo:
        """Get engine information and availability."""
        pass
    
    @abstractmethod
    def load_model(self) -> bool:
        """Load the TTS model. Returns True if successful."""
        pass
    
    @abstractmethod
    def set_reference_voice(self, audio_path: str) -> bool:
        """Set the reference voice for cloning."""
        pass
    
    @abstractmethod
    def generate(
        self, 
        text: str, 
        output_path: str,
        progress_callback: Optional[Callable[[float], None]] = None
    ) -> GenerationResult:
        """Generate speech from text."""
        pass
    
    def unload_model(self) -> None:
        """Unload the model to free memory."""
        self._model = None


class CairoTTSEngine(BaseTTSEngine):
    """
    Cairo-TTS Engine - Primary engine for Egyptian Arabic.
    
    Cairo-TTS is optimized for Egyptian Arabic dialect with English code-switching support.
    It runs efficiently on CPU and even better on GPU.
    """
    
    ENGINE_NAME = "cairo-tts"
    DISPLAY_NAME = "Cairo-TTS (Egyptian Arabic)"
    
    def __init__(self, use_gpu: bool = True):
        super().__init__(use_gpu)
        self._tts_module = None
        self._import_error: Optional[str] = None
        
    def get_info(self) -> TTSEngineInfo:
        """Check if Cairo-TTS is available."""
        try:
            # Try importing cairo_tts
            import cairo_tts
            self._tts_module = cairo_tts
            
            version = getattr(cairo_tts, "__version__", "unknown")
            
            # Check GPU support
            gpu_support = False
            try:
                import torch
                gpu_support = torch.cuda.is_available()
            except ImportError:
                pass
            
            return TTSEngineInfo(
                name=self.ENGINE_NAME,
                display_name=self.DISPLAY_NAME,
                available=True,
                gpu_support=gpu_support,
                version=version,
            )
            
        except ImportError as e:
            self._import_error = str(e)
            return TTSEngineInfo(
                name=self.ENGINE_NAME,
                display_name=self.DISPLAY_NAME,
                available=False,
                error_message=f"cairo-tts not installed. Install with: pip install cairo-tts\nError: {e}",
            )
        except Exception as e:
            self._import_error = str(e)
            return TTSEngineInfo(
                name=self.ENGINE_NAME,
                display_name=self.DISPLAY_NAME,
                available=False,
                error_message=f"Error loading cairo-tts: {e}",
            )
    
    def load_model(self) -> bool:
        """Load the Cairo-TTS model."""
        if self._tts_module is None:
            info = self.get_info()
            if not info.available:
                return False
        
        try:
            with self._lock:
                # Initialize the TTS model
                # The exact API depends on cairo-tts implementation
                device = "cuda" if self.use_gpu else "cpu"
                try:
                    import torch
                    if device == "cuda" and not torch.cuda.is_available():
                        device = "cpu"
                        self.use_gpu = False
                except ImportError:
                    device = "cpu"
                    self.use_gpu = False
                
                # Load model (adjust based on actual cairo-tts API)
                if hasattr(self._tts_module, "CairoTTS"):
                    self._model = self._tts_module.CairoTTS(device=device)
                elif hasattr(self._tts_module, "load_model"):
                    self._model = self._tts_module.load_model(device=device)
                else:
                    # Fallback: try to find the main class/function
                    self._model = self._tts_module
                
                return True
                
        except Exception as e:
            self._import_error = str(e)
            print(f"Error loading Cairo-TTS model: {e}")
            return False
    
    def set_reference_voice(self, audio_path: str) -> bool:
        """Set reference voice for cloning."""
        if not Path(audio_path).exists():
            print(f"Reference audio not found: {audio_path}")
            return False
        
        self.reference_audio = audio_path
        return True
    
    def generate(
        self,
        text: str,
        output_path: str,
        progress_callback: Optional[Callable[[float], None]] = None
    ) -> GenerationResult:
        """Generate speech using Cairo-TTS."""
        if self._model is None:
            if not self.load_model():
                return GenerationResult(
                    success=False,
                    error_message="Failed to load Cairo-TTS model"
                )
        
        try:
            with self._lock:
                if progress_callback:
                    progress_callback(0.1)
                
                # Generate audio (adjust based on actual cairo-tts API)
                if hasattr(self._model, "tts"):
                    # Standard TTS API
                    if self.reference_audio:
                        audio = self._model.tts(
                            text=text,
                            speaker_wav=self.reference_audio,
                            language="ar"
                        )
                    else:
                        audio = self._model.tts(text=text, language="ar")
                    
                    if progress_callback:
                        progress_callback(0.8)
                    
                    # Save audio
                    if hasattr(self._model, "save_wav"):
                        self._model.save_wav(audio, output_path)
                    else:
                        import soundfile as sf
                        sf.write(output_path, audio, 24000)
                        
                elif hasattr(self._model, "synthesize"):
                    # Alternative API
                    self._model.synthesize(
                        text=text,
                        output_path=output_path,
                        speaker_wav=self.reference_audio
                    )
                else:
                    # Try direct call
                    self._model(
                        text=text,
                        output_path=output_path,
                        speaker_wav=self.reference_audio
                    )
                
                if progress_callback:
                    progress_callback(1.0)
                
                # Get duration
                duration = self._get_audio_duration(output_path)
                
                return GenerationResult(
                    success=True,
                    audio_path=output_path,
                    duration_sec=duration
                )
                
        except Exception as e:
            return GenerationResult(
                success=False,
                error_message=f"Cairo-TTS generation error: {e}"
            )
    
    def _get_audio_duration(self, audio_path: str) -> Optional[float]:
        """Get duration of audio file."""
        try:
            import soundfile as sf
            info = sf.info(audio_path)
            return info.duration
        except Exception:
            return None


class XTTSv2Engine(BaseTTSEngine):
    """
    XTTS-v2 Engine via Coqui TTS.
    
    Multilingual voice cloning model with good Arabic support.
    Heavier than Cairo-TTS but more versatile.
    """
    
    ENGINE_NAME = "xtts_v2"
    DISPLAY_NAME = "XTTS-v2 (Coqui TTS)"
    MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"
    
    def __init__(self, use_gpu: bool = True):
        super().__init__(use_gpu)
        self._tts_module = None
        self._import_error: Optional[str] = None
    
    def get_info(self) -> TTSEngineInfo:
        """Check if Coqui TTS / XTTS-v2 is available."""
        try:
            from TTS.api import TTS
            self._tts_module = TTS
            
            # Get version
            try:
                import TTS
                version = getattr(TTS, "__version__", "unknown")
            except:
                version = "unknown"
            
            # Check GPU support
            gpu_support = False
            try:
                import torch
                gpu_support = torch.cuda.is_available()
            except ImportError:
                pass
            
            return TTSEngineInfo(
                name=self.ENGINE_NAME,
                display_name=self.DISPLAY_NAME,
                available=True,
                gpu_support=gpu_support,
                version=version,
            )
            
        except ImportError as e:
            self._import_error = str(e)
            return TTSEngineInfo(
                name=self.ENGINE_NAME,
                display_name=self.DISPLAY_NAME,
                available=False,
                error_message=f"TTS (Coqui) not installed. Install with: pip install TTS\nError: {e}",
            )
        except Exception as e:
            self._import_error = str(e)
            return TTSEngineInfo(
                name=self.ENGINE_NAME,
                display_name=self.DISPLAY_NAME,
                available=False,
                error_message=f"Error loading Coqui TTS: {e}",
            )
    
    def load_model(self) -> bool:
        """Load the XTTS-v2 model."""
        if self._tts_module is None:
            info = self.get_info()
            if not info.available:
                return False
        
        try:
            with self._lock:
                device = "cuda" if self.use_gpu else "cpu"
                try:
                    import torch
                    if device == "cuda" and not torch.cuda.is_available():
                        device = "cpu"
                        self.use_gpu = False
                except ImportError:
                    device = "cpu"
                    self.use_gpu = False
                
                print(f"Loading XTTS-v2 model on {device}...")
                self._model = self._tts_module(self.MODEL_NAME).to(device)
                print("XTTS-v2 model loaded successfully")
                return True
                
        except Exception as e:
            self._import_error = str(e)
            print(f"Error loading XTTS-v2 model: {e}")
            return False
    
    def set_reference_voice(self, audio_path: str) -> bool:
        """Set reference voice for cloning."""
        if not Path(audio_path).exists():
            print(f"Reference audio not found: {audio_path}")
            return False
        
        self.reference_audio = audio_path
        return True
    
    def generate(
        self,
        text: str,
        output_path: str,
        progress_callback: Optional[Callable[[float], None]] = None
    ) -> GenerationResult:
        """Generate speech using XTTS-v2."""
        if self._model is None:
            if not self.load_model():
                return GenerationResult(
                    success=False,
                    error_message="Failed to load XTTS-v2 model"
                )
        
        if not self.reference_audio:
            return GenerationResult(
                success=False,
                error_message="No reference voice set for XTTS-v2 (required for voice cloning)"
            )
        
        try:
            with self._lock:
                if progress_callback:
                    progress_callback(0.1)
                
                # Generate with voice cloning
                self._model.tts_to_file(
                    text=text,
                    file_path=output_path,
                    speaker_wav=self.reference_audio,
                    language="ar"  # Arabic
                )
                
                if progress_callback:
                    progress_callback(1.0)
                
                # Get duration
                duration = self._get_audio_duration(output_path)
                
                return GenerationResult(
                    success=True,
                    audio_path=output_path,
                    duration_sec=duration
                )
                
        except Exception as e:
            return GenerationResult(
                success=False,
                error_message=f"XTTS-v2 generation error: {e}"
            )
    
    def _get_audio_duration(self, audio_path: str) -> Optional[float]:
        """Get duration of audio file."""
        try:
            import soundfile as sf
            info = sf.info(audio_path)
            return info.duration
        except Exception:
            return None


class MockTTSEngine(BaseTTSEngine):
    """
    Mock TTS Engine for testing without real TTS models.
    Generates silent audio files with correct duration.
    """
    
    ENGINE_NAME = "mock"
    DISPLAY_NAME = "Mock TTS (Testing)"
    
    def get_info(self) -> TTSEngineInfo:
        return TTSEngineInfo(
            name=self.ENGINE_NAME,
            display_name=self.DISPLAY_NAME,
            available=True,
            gpu_support=False,
            version="1.0.0",
        )
    
    def load_model(self) -> bool:
        return True
    
    def set_reference_voice(self, audio_path: str) -> bool:
        self.reference_audio = audio_path
        return True
    
    def generate(
        self,
        text: str,
        output_path: str,
        progress_callback: Optional[Callable[[float], None]] = None
    ) -> GenerationResult:
        """Generate a silent audio file for testing."""
        try:
            import numpy as np
            import soundfile as sf
            
            if progress_callback:
                progress_callback(0.5)
            
            # Estimate duration from text (rough estimate)
            word_count = len(text.split())
            duration = max(2.0, word_count * 0.4)  # ~0.4 sec per word
            
            # Generate silence
            sample_rate = 24000
            samples = int(duration * sample_rate)
            audio = np.zeros(samples, dtype=np.float32)
            
            # Save
            sf.write(output_path, audio, sample_rate)
            
            if progress_callback:
                progress_callback(1.0)
            
            return GenerationResult(
                success=True,
                audio_path=output_path,
                duration_sec=duration
            )
            
        except Exception as e:
            return GenerationResult(
                success=False,
                error_message=f"Mock TTS error: {e}"
            )


class TTSEngineManager:
    """
    Manages TTS engines and provides a unified interface.
    """
    
    def __init__(self, use_gpu: bool = True):
        self.use_gpu = use_gpu
        self._engines: Dict[str, BaseTTSEngine] = {}
        self._current_engine: Optional[BaseTTSEngine] = None
        self._current_engine_name: str = ""
        
        # Register available engines
        self._register_engines()
    
    def _register_engines(self) -> None:
        """Register all available TTS engines."""
        self._engines = {
            "cairo-tts": CairoTTSEngine(self.use_gpu),
            "xtts_v2": XTTSv2Engine(self.use_gpu),
            "mock": MockTTSEngine(self.use_gpu),
        }
    
    def get_available_engines(self) -> List[TTSEngineInfo]:
        """Get list of all engines with their availability status."""
        return [engine.get_info() for engine in self._engines.values()]
    
    def get_working_engines(self) -> List[TTSEngineInfo]:
        """Get list of engines that are actually available and working."""
        return [info for info in self.get_available_engines() if info.available]
    
    def select_engine(self, engine_name: str) -> bool:
        """
        Select and activate a TTS engine.
        
        Args:
            engine_name: Name of the engine ("cairo-tts", "xtts_v2", or "mock").
            
        Returns:
            True if engine was selected successfully.
        """
        if engine_name not in self._engines:
            print(f"Unknown engine: {engine_name}")
            return False
        
        engine = self._engines[engine_name]
        info = engine.get_info()
        
        if not info.available:
            print(f"Engine {engine_name} is not available: {info.error_message}")
            return False
        
        self._current_engine = engine
        self._current_engine_name = engine_name
        return True
    
    def select_best_available(self) -> bool:
        """Select the best available engine (Cairo-TTS preferred, then XTTS, then mock)."""
        priority = ["cairo-tts", "xtts_v2", "mock"]
        
        for engine_name in priority:
            if self.select_engine(engine_name):
                print(f"Selected TTS engine: {engine_name}")
                return True
        
        return False
    
    def get_current_engine(self) -> Optional[BaseTTSEngine]:
        """Get the currently selected engine."""
        return self._current_engine
    
    def get_current_engine_name(self) -> str:
        """Get the name of the currently selected engine."""
        return self._current_engine_name
    
    def set_reference_voice(self, audio_path: str) -> bool:
        """Set reference voice for the current engine."""
        if self._current_engine is None:
            print("No engine selected")
            return False
        return self._current_engine.set_reference_voice(audio_path)
    
    def generate(
        self,
        text: str,
        output_path: str,
        progress_callback: Optional[Callable[[float], None]] = None
    ) -> GenerationResult:
        """Generate speech using the current engine."""
        if self._current_engine is None:
            # Try to select best available
            if not self.select_best_available():
                return GenerationResult(
                    success=False,
                    error_message="No TTS engine available"
                )
        
        return self._current_engine.generate(text, output_path, progress_callback)
    
    def load_model(self) -> bool:
        """Pre-load the current engine's model."""
        if self._current_engine is None:
            return False
        return self._current_engine.load_model()
    
    def unload_model(self) -> None:
        """Unload the current engine's model."""
        if self._current_engine:
            self._current_engine.unload_model()


def validate_reference_audio(audio_path: str, ffmpeg_path: Optional[str] = None) -> Tuple[bool, str]:
    """
    Validate a reference audio file for voice cloning.
    
    Checks:
    - File exists
    - Duration > 2 seconds
    - Non-silent audio
    
    Args:
        audio_path: Path to the audio file.
        ffmpeg_path: Optional path to ffmpeg binary.
        
    Returns:
        Tuple of (is_valid, message).
    """
    audio_path = Path(audio_path)
    
    if not audio_path.exists():
        return False, f"File not found: {audio_path}"
    
    try:
        import soundfile as sf
        import numpy as np
        
        # Read audio
        audio, sample_rate = sf.read(str(audio_path))
        
        # Check duration
        duration = len(audio) / sample_rate
        if duration < 2.0:
            return False, f"Audio too short ({duration:.1f}s). Minimum 2 seconds required."
        
        # Check if audio is mono or stereo
        if len(audio.shape) > 1:
            audio = audio.mean(axis=1)  # Convert to mono for analysis
        
        # Check RMS energy (silence detection)
        rms = np.sqrt(np.mean(audio ** 2))
        if rms < 0.001:
            return False, "Audio appears to be silent or nearly silent."
        
        return True, f"Valid audio: {duration:.1f}s, RMS: {rms:.4f}"
        
    except Exception as e:
        return False, f"Error reading audio: {e}"


def normalize_reference_audio(
    input_path: str,
    output_path: str,
    target_sample_rate: int = 24000,
    ffmpeg_path: Optional[str] = None
) -> Tuple[bool, str]:
    """
    Normalize reference audio for TTS using ffmpeg.
    
    - Converts to mono PCM WAV
    - Resamples to target sample rate
    - Trims silence from beginning and end
    - Normalizes volume
    
    Args:
        input_path: Path to input audio.
        output_path: Path for normalized output.
        target_sample_rate: Target sample rate (default 24000).
        ffmpeg_path: Optional path to ffmpeg binary.
        
    Returns:
        Tuple of (success, message).
    """
    # Find ffmpeg
    if ffmpeg_path is None:
        ffmpeg_path = shutil.which("ffmpeg")
    
    if ffmpeg_path is None:
        return False, "ffmpeg not found. Please install ffmpeg."
    
    try:
        # Build ffmpeg command
        cmd = [
            ffmpeg_path,
            "-y",  # Overwrite output
            "-i", str(input_path),
            "-af", f"silenceremove=1:0:-40dB:1:5:-40dB,loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ar", str(target_sample_rate),
            "-ac", "1",  # Mono
            "-acodec", "pcm_s16le",
            str(output_path)
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace"
        )
        
        if result.returncode != 0:
            return False, f"ffmpeg error: {result.stderr}"
        
        return True, f"Normalized audio saved to {output_path}"
        
    except Exception as e:
        return False, f"Error normalizing audio: {e}"


# Module-level testing
if __name__ == "__main__":
    print("=== TTS Engine Manager Test ===\n")
    
    manager = TTSEngineManager(use_gpu=True)
    
    print("Available engines:")
    for info in manager.get_available_engines():
        status = "✓" if info.available else "✗"
        gpu = "(GPU)" if info.gpu_support else "(CPU)"
        print(f"  {status} {info.display_name} {gpu}")
        if not info.available:
            print(f"      {info.error_message}")
    
    print("\nSelecting best available engine...")
    if manager.select_best_available():
        print(f"Selected: {manager.get_current_engine_name()}")
        
        # Test generation
        print("\nTesting generation...")
        result = manager.generate(
            text="هذا اختبار للصوت",
            output_path="/tmp/test_output.wav"
        )
        
        if result.success:
            print(f"Generated: {result.audio_path} ({result.duration_sec:.2f}s)")
        else:
            print(f"Generation failed: {result.error_message}")
    else:
        print("No TTS engine available!")
