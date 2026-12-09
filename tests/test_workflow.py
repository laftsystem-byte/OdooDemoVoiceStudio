"""
End-to-end workflow test for OdooDemoVoiceStudio.
Tests the complete pipeline with mock TTS.
"""

import os
import sys
import tempfile
import json
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config_manager import ConfigManager
from app.script_parser import ScriptParser, NarrationSegment
from app.tts_engine import TTSEngineManager, MockTTSEngine
from app.audio_merger import AudioMerger, MergeConfig


def test_script_parsing():
    """Test script parsing in all formats."""
    print("Testing script parsing...")
    
    parser = ScriptParser()
    
    # JSON format
    json_script = '''[
        {"id": "1", "start_sec": 0, "end_sec": 8, "text": "أهلاً بيكم في شرح Odoo"},
        {"id": "2", "start_sec": 8, "end_sec": 18, "text": "هنفتح الـ POS"},
        {"id": "3", "start_sec": 18, "end_sec": 25, "text": "نضيف Invoice جديدة"}
    ]'''
    
    segments = parser.parse(json_script, format_hint="json")
    assert len(segments) == 3, f"Expected 3 segments, got {len(segments)}"
    assert segments[0].text == "أهلاً بيكم في شرح Odoo"
    assert segments[0].start_sec == 0
    assert segments[0].end_sec == 8
    print(f"  ✓ JSON parsing: {len(segments)} segments")
    
    # Timestamped format
    ts_script = '''[00:00-00:08] أهلاً بيكم
[00:08-00:18] هنفتح الـ POS'''
    
    segments = parser.parse(ts_script)
    assert len(segments) == 2
    assert segments[0].start_sec == 0
    assert segments[0].end_sec == 8
    print(f"  ✓ Timestamped parsing: {len(segments)} segments")
    
    # Plain text format
    plain_script = '''الجملة الأولى

الجملة الثانية

الجملة الثالثة'''
    
    segments = parser.parse(plain_script)
    assert len(segments) == 3
    print(f"  ✓ Plain text parsing: {len(segments)} segments")
    
    print("  ✓ All script parsing tests passed!")
    return True


def test_tts_engine():
    """Test TTS engine manager and mock generation."""
    print("\nTesting TTS engine...")
    
    manager = TTSEngineManager(use_gpu=False)
    
    # Check available engines
    engines = manager.get_available_engines()
    assert len(engines) >= 1  # At least mock should be available
    print(f"  ✓ Found {len(engines)} registered engines")
    
    # Select mock engine
    assert manager.select_engine("mock")
    print(f"  ✓ Selected mock engine")
    
    # Test generation
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        output_path = f.name
    
    try:
        result = manager.generate(
            text="هذا اختبار للصوت",
            output_path=output_path
        )
        
        assert result.success, f"Generation failed: {result.error_message}"
        assert Path(output_path).exists()
        assert result.duration_sec > 0
        print(f"  ✓ Generated test audio: {result.duration_sec:.2f}s")
    finally:
        Path(output_path).unlink(missing_ok=True)
    
    print("  ✓ All TTS engine tests passed!")
    return True


def test_audio_merger():
    """Test audio merger FFmpeg detection."""
    print("\nTesting audio merger...")
    
    merger = AudioMerger()
    
    available, msg = merger.is_ffmpeg_available()
    if available:
        print(f"  ✓ FFmpeg is available")
    else:
        print(f"  ! FFmpeg not available: {msg}")
        print("    (Video features will not work)")
    
    # Test config
    config = MergeConfig(timing_mode="pad_or_trim")
    assert config.timing_mode == "pad_or_trim"
    print(f"  ✓ MergeConfig works")
    
    print("  ✓ Audio merger tests passed!")
    return True


def test_config_manager():
    """Test configuration management."""
    print("\nTesting config manager...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        
        # Create required directories
        (tmpdir / "assets" / "voices").mkdir(parents=True)
        (tmpdir / "workspace" / "projects").mkdir(parents=True)
        
        cm = ConfigManager(tmpdir)
        
        # Check default values
        assert cm.config.tts_engine == "cairo-tts"
        assert cm.config.timing_mode == "pad_or_trim"
        print(f"  ✓ Default config loaded")
        
        # Test update
        cm.update(tts_engine="xtts_v2", timing_mode="gentle_tempo")
        assert cm.config.tts_engine == "xtts_v2"
        print(f"  ✓ Config update works")
        
        # Test save/load
        cm.save()
        assert cm.config_path.exists()
        
        cm2 = ConfigManager(tmpdir)
        assert cm2.config.tts_engine == "xtts_v2"
        print(f"  ✓ Config persistence works")
        
        # Test project path
        project = cm.get_project_path("test_project")
        assert project.exists()
        assert (project / "segments").exists()
        print(f"  ✓ Project path creation works")
    
    print("  ✓ All config manager tests passed!")
    return True


def test_full_workflow():
    """Test the complete workflow with mock TTS."""
    print("\nTesting full workflow...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        
        # Setup directories
        (tmpdir / "assets" / "voices").mkdir(parents=True)
        (tmpdir / "workspace" / "projects").mkdir(parents=True)
        
        # Initialize components
        cm = ConfigManager(tmpdir)
        parser = ScriptParser()
        tts = TTSEngineManager(use_gpu=False)
        tts.select_engine("mock")
        
        # Parse script
        script = '''[
            {"id": "1", "start_sec": 0, "end_sec": 5, "text": "مرحبا"},
            {"id": "2", "start_sec": 5, "end_sec": 10, "text": "أهلاً وسهلاً"}
        ]'''
        
        segments = parser.parse(script, format_hint="json")
        print(f"  ✓ Parsed {len(segments)} segments")
        
        # Create project
        project_path = cm.get_project_path("test_workflow")
        segments_dir = project_path / "segments"
        
        # Generate audio for each segment
        for seg in segments:
            output_path = segments_dir / f"segment_{seg.id}.wav"
            result = tts.generate(seg.text, str(output_path))
            
            assert result.success, f"Generation failed for segment {seg.id}"
            seg.audio_path = str(output_path)
            seg.is_generated = True
            seg.generation_status = "done"
        
        print(f"  ✓ Generated {len(segments)} audio segments")
        
        # Verify files
        for seg in segments:
            assert Path(seg.audio_path).exists()
        
        print(f"  ✓ All segment files verified")
        
        # Save project script
        script_path = project_path / "script.json"
        parser.save_to_file(script_path)
        assert script_path.exists()
        print(f"  ✓ Project script saved")
    
    print("  ✓ Full workflow test passed!")
    return True


def main():
    """Run all tests."""
    print("=" * 50)
    print("OdooDemoVoiceStudio - Workflow Tests")
    print("=" * 50)
    
    tests = [
        test_script_parsing,
        test_tts_engine,
        test_audio_merger,
        test_config_manager,
        test_full_workflow,
    ]
    
    passed = 0
    failed = 0
    
    for test in tests:
        try:
            if test():
                passed += 1
        except Exception as e:
            print(f"  ✗ FAILED: {e}")
            failed += 1
    
    print()
    print("=" * 50)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 50)
    
    return failed == 0


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
