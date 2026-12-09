"""
Audio Merger for OdooDemoVoiceStudio.
Handles FFmpeg alignment, timing/stretching/padding, and video muxing.
"""

import os
import shutil
import subprocess
import tempfile
import json
from pathlib import Path
from typing import List, Optional, Tuple, Callable, Dict, Any
from dataclasses import dataclass
import threading

from .script_parser import NarrationSegment


@dataclass
class MergeConfig:
    """Configuration for audio merging."""
    timing_mode: str = "pad_or_trim"  # "pad_or_trim", "gentle_tempo", "natural"
    tempo_min: float = 0.85
    tempo_max: float = 1.25
    crossfade_ms: int = 50
    normalize_audio: bool = True
    target_loudness: float = -16.0  # LUFS


@dataclass
class MergeResult:
    """Result of merge operation."""
    success: bool
    output_path: Optional[str] = None
    duration_sec: Optional[float] = None
    error_message: Optional[str] = None
    warnings: List[str] = None
    
    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []


class FFmpegHelper:
    """Helper class for FFmpeg operations."""
    
    def __init__(self, ffmpeg_path: Optional[str] = None):
        """
        Initialize FFmpeg helper.
        
        Args:
            ffmpeg_path: Path to ffmpeg binary. Auto-detected if None.
        """
        self.ffmpeg_path = ffmpeg_path or self._find_ffmpeg()
        self.ffprobe_path = self._find_ffprobe()
    
    def _find_ffmpeg(self) -> Optional[str]:
        """Find ffmpeg binary."""
        # Check PATH
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg:
            return ffmpeg
        
        # Check common Windows locations
        common_paths = [
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe",
            Path.home() / "scoop" / "shims" / "ffmpeg.exe",
        ]
        
        for p in common_paths:
            p = Path(p)
            if p.exists():
                return str(p)
        
        return None
    
    def _find_ffprobe(self) -> Optional[str]:
        """Find ffprobe binary."""
        # Try same directory as ffmpeg
        if self.ffmpeg_path:
            ffmpeg_dir = Path(self.ffmpeg_path).parent
            ffprobe = ffmpeg_dir / "ffprobe.exe" if os.name == "nt" else ffmpeg_dir / "ffprobe"
            if ffprobe.exists():
                return str(ffprobe)
        
        # Check PATH
        return shutil.which("ffprobe")
    
    def is_available(self) -> Tuple[bool, str]:
        """
        Check if FFmpeg is available.
        
        Returns:
            Tuple of (is_available, message).
        """
        if not self.ffmpeg_path:
            return False, (
                "FFmpeg not found in PATH or common locations.\n"
                "Install with: winget install Gyan.FFmpeg\n"
                "Or download from: https://ffmpeg.org/download.html"
            )
        
        try:
            result = subprocess.run(
                [self.ffmpeg_path, "-version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace"
            )
            if result.returncode == 0:
                version_line = result.stdout.split("\n")[0]
                return True, f"FFmpeg available: {version_line}"
            else:
                return False, f"FFmpeg error: {result.stderr}"
        except Exception as e:
            return False, f"Error running FFmpeg: {e}"
    
    def get_media_info(self, file_path: str) -> Optional[Dict[str, Any]]:
        """
        Get media file information using ffprobe.
        
        Args:
            file_path: Path to media file.
            
        Returns:
            Dictionary with media info or None on error.
        """
        if not self.ffprobe_path:
            return None
        
        try:
            cmd = [
                self.ffprobe_path,
                "-v", "quiet",
                "-print_format", "json",
                "-show_format",
                "-show_streams",
                str(file_path)
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace"
            )
            
            if result.returncode == 0:
                return json.loads(result.stdout)
            return None
            
        except Exception as e:
            print(f"Error getting media info: {e}")
            return None
    
    def get_duration(self, file_path: str) -> Optional[float]:
        """Get duration of media file in seconds."""
        info = self.get_media_info(file_path)
        if info and "format" in info:
            try:
                return float(info["format"].get("duration", 0))
            except (ValueError, TypeError):
                pass
        return None
    
    def run_command(
        self,
        args: List[str],
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> Tuple[bool, str]:
        """
        Run an FFmpeg command.
        
        Args:
            args: Command arguments (without ffmpeg path).
            progress_callback: Optional callback for progress updates.
            
        Returns:
            Tuple of (success, message/error).
        """
        if not self.ffmpeg_path:
            return False, "FFmpeg not available"
        
        cmd = [self.ffmpeg_path] + args
        
        try:
            # Quote paths with spaces for Windows
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace"
            )
            
            stdout, stderr = process.communicate()
            
            if process.returncode == 0:
                return True, "Success"
            else:
                return False, stderr
                
        except Exception as e:
            return False, f"Error running FFmpeg: {e}"


class AudioMerger:
    """
    Merges audio segments with video, handling timing and alignment.
    """
    
    def __init__(
        self,
        ffmpeg_path: Optional[str] = None,
        config: Optional[MergeConfig] = None
    ):
        """
        Initialize the audio merger.
        
        Args:
            ffmpeg_path: Path to ffmpeg binary.
            config: Merge configuration.
        """
        self.ffmpeg = FFmpegHelper(ffmpeg_path)
        self.config = config or MergeConfig()
        self._cancel_flag = threading.Event()
    
    def cancel(self) -> None:
        """Cancel ongoing merge operation."""
        self._cancel_flag.set()
    
    def reset_cancel(self) -> None:
        """Reset cancel flag."""
        self._cancel_flag.clear()
    
    def is_ffmpeg_available(self) -> Tuple[bool, str]:
        """Check if FFmpeg is available."""
        return self.ffmpeg.is_available()
    
    def adjust_segment_timing(
        self,
        audio_path: str,
        target_duration: float,
        output_path: str
    ) -> Tuple[bool, str]:
        """
        Adjust audio segment to match target duration.
        
        Args:
            audio_path: Path to audio segment.
            target_duration: Desired duration in seconds.
            output_path: Path for output file.
            
        Returns:
            Tuple of (success, message).
        """
        actual_duration = self.ffmpeg.get_duration(audio_path)
        if actual_duration is None:
            return False, "Could not determine audio duration"
        
        if abs(actual_duration - target_duration) < 0.1:
            # Close enough, just copy
            shutil.copy2(audio_path, output_path)
            return True, "Duration match (copied)"
        
        if self.config.timing_mode == "natural":
            # Keep natural length, no adjustment
            shutil.copy2(audio_path, output_path)
            return True, "Natural mode (no adjustment)"
        
        elif self.config.timing_mode == "gentle_tempo":
            # Use tempo adjustment within safe bounds
            tempo = actual_duration / target_duration
            tempo = max(self.config.tempo_min, min(self.config.tempo_max, tempo))
            
            if tempo == 1.0:
                shutil.copy2(audio_path, output_path)
                return True, "No tempo adjustment needed"
            
            # For extreme ratios, use atempo chain
            filter_parts = []
            remaining_tempo = tempo
            
            while remaining_tempo > 2.0:
                filter_parts.append("atempo=2.0")
                remaining_tempo /= 2.0
            while remaining_tempo < 0.5:
                filter_parts.append("atempo=0.5")
                remaining_tempo *= 2.0
            
            if remaining_tempo != 1.0:
                filter_parts.append(f"atempo={remaining_tempo:.4f}")
            
            filter_str = ",".join(filter_parts) if filter_parts else "acopy"
            
            args = [
                "-y",
                "-i", str(audio_path),
                "-af", filter_str,
                "-ar", "24000",
                str(output_path)
            ]
            
            success, msg = self.ffmpeg.run_command(args)
            if success:
                return True, f"Tempo adjusted to {tempo:.2f}x"
            return False, msg
        
        else:  # pad_or_trim
            if actual_duration > target_duration:
                # Trim with fade out
                fade_duration = min(0.3, target_duration * 0.1)
                args = [
                    "-y",
                    "-i", str(audio_path),
                    "-af", f"afade=t=out:st={target_duration - fade_duration}:d={fade_duration}",
                    "-t", str(target_duration),
                    "-ar", "24000",
                    str(output_path)
                ]
            else:
                # Pad with silence
                pad_duration = target_duration - actual_duration
                args = [
                    "-y",
                    "-i", str(audio_path),
                    "-af", f"apad=pad_dur={pad_duration}",
                    "-t", str(target_duration),
                    "-ar", "24000",
                    str(output_path)
                ]
            
            success, msg = self.ffmpeg.run_command(args)
            if success:
                action = "trimmed" if actual_duration > target_duration else "padded"
                return True, f"Audio {action} to {target_duration:.2f}s"
            return False, msg
    
    def create_timeline_audio(
        self,
        segments: List[NarrationSegment],
        output_path: str,
        total_duration: float,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> MergeResult:
        """
        Create a single audio track from segments aligned to timeline.
        
        Args:
            segments: List of narration segments with audio paths.
            output_path: Path for output audio file.
            total_duration: Total duration of the timeline in seconds.
            progress_callback: Optional progress callback.
            
        Returns:
            MergeResult with status and details.
        """
        self.reset_cancel()
        warnings = []
        
        # Validate segments
        valid_segments = []
        for seg in segments:
            if seg.audio_path and Path(seg.audio_path).exists():
                valid_segments.append(seg)
            else:
                warnings.append(f"Segment {seg.id}: Audio file missing or not generated")
        
        if not valid_segments:
            return MergeResult(
                success=False,
                error_message="No valid audio segments to merge",
                warnings=warnings
            )
        
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_dir = Path(temp_dir)
                
                # Process each segment
                processed_segments = []
                for i, seg in enumerate(valid_segments):
                    if self._cancel_flag.is_set():
                        return MergeResult(
                            success=False,
                            error_message="Operation cancelled",
                            warnings=warnings
                        )
                    
                    if progress_callback:
                        progress = (i / len(valid_segments)) * 0.6
                        progress_callback(progress, f"Processing segment {seg.id}...")
                    
                    # Adjust timing if needed
                    target_duration = seg.duration_sec
                    temp_path = temp_dir / f"seg_{seg.id}.wav"
                    
                    success, msg = self.adjust_segment_timing(
                        seg.audio_path,
                        target_duration,
                        str(temp_path)
                    )
                    
                    if success:
                        processed_segments.append({
                            "path": str(temp_path),
                            "start": seg.start_sec,
                            "duration": target_duration,
                        })
                    else:
                        warnings.append(f"Segment {seg.id}: {msg}")
                
                if not processed_segments:
                    return MergeResult(
                        success=False,
                        error_message="No segments could be processed",
                        warnings=warnings
                    )
                
                if progress_callback:
                    progress_callback(0.7, "Building timeline...")
                
                # Build complex filter for timeline placement
                filter_parts = []
                inputs = []
                
                # Create silence base track
                silence_path = temp_dir / "silence.wav"
                args = [
                    "-y",
                    "-f", "lavfi",
                    "-i", f"anullsrc=channel_layout=mono:sample_rate=24000:duration={total_duration}",
                    str(silence_path)
                ]
                success, msg = self.ffmpeg.run_command(args)
                if not success:
                    return MergeResult(
                        success=False,
                        error_message=f"Failed to create base track: {msg}",
                        warnings=warnings
                    )
                
                # Build filter complex for mixing
                # Input 0 is silence base
                filter_inputs = ["-i", str(silence_path)]
                filter_complex_parts = []
                mix_inputs = ["[0:a]"]
                
                for i, seg_info in enumerate(processed_segments):
                    input_idx = i + 1
                    filter_inputs.extend(["-i", seg_info["path"]])
                    
                    # Delay the segment to its start time
                    delay_ms = int(seg_info["start"] * 1000)
                    filter_complex_parts.append(
                        f"[{input_idx}:a]adelay={delay_ms}|{delay_ms}[s{i}]"
                    )
                    mix_inputs.append(f"[s{i}]")
                
                # Mix all tracks
                mix_count = len(mix_inputs)
                filter_complex = ";".join(filter_complex_parts)
                if filter_complex:
                    filter_complex += ";"
                
                # Build the final mix with optional normalization
                mix_filter = "".join(mix_inputs) + f"amix=inputs={mix_count}:duration=longest"
                
                # Add normalization to the filter chain if enabled
                if self.config.normalize_audio:
                    mix_filter += f",loudnorm=I={self.config.target_loudness}:TP=-1.5:LRA=11"
                
                filter_complex += mix_filter + "[out]"
                
                # Run final merge
                if progress_callback:
                    progress_callback(0.85, "Mixing audio tracks...")
                
                args = [
                    "-y",
                ] + filter_inputs + [
                    "-filter_complex", filter_complex,
                    "-map", "[out]",
                    "-ar", "24000",
                    "-ac", "1",
                    str(output_path)
                ]
                
                success, msg = self.ffmpeg.run_command(args)
                
                if not success:
                    return MergeResult(
                        success=False,
                        error_message=f"Failed to merge audio: {msg}",
                        warnings=warnings
                    )
                
                if progress_callback:
                    progress_callback(1.0, "Audio timeline complete")
                
                duration = self.ffmpeg.get_duration(output_path)
                
                return MergeResult(
                    success=True,
                    output_path=output_path,
                    duration_sec=duration,
                    warnings=warnings
                )
                
        except Exception as e:
            return MergeResult(
                success=False,
                error_message=f"Error creating timeline: {e}",
                warnings=warnings
            )
    
    def merge_audio_with_video(
        self,
        video_path: str,
        audio_path: str,
        output_path: str,
        replace_audio: bool = True,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> MergeResult:
        """
        Merge audio track with video file.
        
        Args:
            video_path: Path to video file.
            audio_path: Path to audio file.
            output_path: Path for output video.
            replace_audio: If True, replace original audio. If False, mix.
            progress_callback: Optional progress callback.
            
        Returns:
            MergeResult with status and details.
        """
        if not Path(video_path).exists():
            return MergeResult(
                success=False,
                error_message=f"Video file not found: {video_path}"
            )
        
        if not Path(audio_path).exists():
            return MergeResult(
                success=False,
                error_message=f"Audio file not found: {audio_path}"
            )
        
        if progress_callback:
            progress_callback(0.1, "Preparing video merge...")
        
        try:
            if replace_audio:
                # Replace audio entirely
                args = [
                    "-y",
                    "-i", str(video_path),
                    "-i", str(audio_path),
                    "-map", "0:v",
                    "-map", "1:a",
                    "-c:v", "copy",
                    "-c:a", "aac",
                    "-b:a", "192k",
                    "-shortest",
                    str(output_path)
                ]
            else:
                # Mix with original audio
                args = [
                    "-y",
                    "-i", str(video_path),
                    "-i", str(audio_path),
                    "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first[aout]",
                    "-map", "0:v",
                    "-map", "[aout]",
                    "-c:v", "copy",
                    "-c:a", "aac",
                    "-b:a", "192k",
                    str(output_path)
                ]
            
            if progress_callback:
                progress_callback(0.3, "Merging video and audio...")
            
            success, msg = self.ffmpeg.run_command(args)
            
            if progress_callback:
                progress_callback(1.0, "Video merge complete")
            
            if success:
                duration = self.ffmpeg.get_duration(output_path)
                return MergeResult(
                    success=True,
                    output_path=output_path,
                    duration_sec=duration
                )
            else:
                return MergeResult(
                    success=False,
                    error_message=f"Failed to merge video: {msg}"
                )
                
        except Exception as e:
            return MergeResult(
                success=False,
                error_message=f"Error merging video: {e}"
            )
    
    def build_final_demo(
        self,
        segments: List[NarrationSegment],
        video_path: str,
        output_path: str,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> MergeResult:
        """
        Build final demo video with aligned audio segments.
        
        Args:
            segments: List of narration segments with audio.
            video_path: Path to silent/base video.
            output_path: Path for final output video.
            progress_callback: Optional progress callback.
            
        Returns:
            MergeResult with status and details.
        """
        self.reset_cancel()
        
        # Get video duration
        video_duration = self.ffmpeg.get_duration(video_path)
        if video_duration is None:
            return MergeResult(
                success=False,
                error_message="Could not determine video duration"
            )
        
        # Determine total duration (max of video and segments)
        segment_max = max((s.end_sec for s in segments), default=0)
        total_duration = max(video_duration, segment_max)
        
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_dir = Path(temp_dir)
                
                # Step 1: Create timeline audio
                if progress_callback:
                    progress_callback(0.0, "Building audio timeline...")
                
                temp_audio = temp_dir / "timeline_audio.wav"
                
                def audio_progress(p: float, msg: str) -> None:
                    if progress_callback:
                        progress_callback(p * 0.6, msg)
                
                result = self.create_timeline_audio(
                    segments,
                    str(temp_audio),
                    total_duration,
                    audio_progress
                )
                
                if not result.success:
                    return result
                
                # Step 2: Merge with video
                if progress_callback:
                    progress_callback(0.65, "Merging with video...")
                
                def merge_progress(p: float, msg: str) -> None:
                    if progress_callback:
                        progress_callback(0.65 + p * 0.35, msg)
                
                return self.merge_audio_with_video(
                    video_path,
                    str(temp_audio),
                    output_path,
                    replace_audio=True,
                    progress_callback=merge_progress
                )
                
        except Exception as e:
            return MergeResult(
                success=False,
                error_message=f"Error building demo: {e}"
            )


# Module testing
if __name__ == "__main__":
    print("=== Audio Merger Test ===\n")
    
    merger = AudioMerger()
    
    # Check FFmpeg
    available, msg = merger.is_ffmpeg_available()
    print(f"FFmpeg available: {available}")
    print(f"  {msg}")
    
    if available:
        # Test with mock segments (would need real audio files)
        print("\nAudio merger ready for use.")
