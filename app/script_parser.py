"""
Script Parser for OdooDemoVoiceStudio.
Parses structured JSON or plain/timestamped text into narration segments.
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Union
from dataclasses import dataclass, asdict, field


@dataclass
class NarrationSegment:
    """Represents a single narration segment."""
    id: str
    text: str
    start_sec: float
    end_sec: float
    
    # Computed/derived fields
    duration_sec: float = field(init=False)
    
    # Status fields
    audio_path: Optional[str] = None
    is_generated: bool = False
    generation_status: str = "pending"  # "pending", "generating", "done", "error"
    error_message: Optional[str] = None
    
    def __post_init__(self):
        self.duration_sec = self.end_sec - self.start_sec
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "NarrationSegment":
        """Create from dictionary."""
        # Handle both duration_sec and end_sec formats
        if "end_sec" not in data and "duration_sec" in data:
            data["end_sec"] = data["start_sec"] + data["duration_sec"]
        
        return cls(
            id=str(data.get("id", "")),
            text=data.get("text", ""),
            start_sec=float(data.get("start_sec", 0)),
            end_sec=float(data.get("end_sec", 0)),
            audio_path=data.get("audio_path"),
            is_generated=data.get("is_generated", False),
            generation_status=data.get("generation_status", "pending"),
            error_message=data.get("error_message"),
        )


class ScriptParser:
    """Parses narration scripts in various formats."""
    
    # Regex patterns for timestamp parsing
    TIMESTAMP_PATTERN = re.compile(
        r'\[?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*[-–]\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*\]?\s*(.+)',
        re.UNICODE
    )
    
    # Pattern for simple time range like "00:00-00:08"
    SIMPLE_TIME_PATTERN = re.compile(
        r'(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})\s*(.+)',
        re.UNICODE
    )
    
    # Default segment duration for plain text (seconds)
    DEFAULT_SEGMENT_DURATION = 8.0
    
    # Minimum pause between segments (seconds)
    MIN_SEGMENT_GAP = 0.5
    
    def __init__(self):
        self.segments: List[NarrationSegment] = []
    
    def parse(self, content: str, format_hint: Optional[str] = None) -> List[NarrationSegment]:
        """
        Parse script content and return list of segments.
        
        Args:
            content: Script content (JSON string or plain text).
            format_hint: Optional hint - "json", "timestamped", or "plain".
            
        Returns:
            List of NarrationSegment objects.
        """
        content = content.strip()
        
        if not content:
            return []
        
        # Try to detect format
        # Check timestamps first since timestamped format may start with [
        if format_hint == "timestamped" or (format_hint is None and self._has_timestamps(content)):
            return self._parse_timestamped(content)
        elif format_hint == "json" or (format_hint is None and self._looks_like_json(content)):
            return self._parse_json(content)
        else:
            return self._parse_plain(content)
    
    def parse_file(self, file_path: Union[str, Path]) -> List[NarrationSegment]:
        """
        Parse a script file.
        
        Args:
            file_path: Path to the script file (.json or .txt).
            
        Returns:
            List of NarrationSegment objects.
        """
        file_path = Path(file_path)
        
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        
        format_hint = None
        if file_path.suffix.lower() == ".json":
            format_hint = "json"
        
        return self.parse(content, format_hint)
    
    def _looks_like_json(self, content: str) -> bool:
        """Check if content looks like JSON."""
        content = content.strip()
        return (content.startswith("[") or content.startswith("{"))
    
    def _has_timestamps(self, content: str) -> bool:
        """Check if content has timestamp markers."""
        return bool(self.TIMESTAMP_PATTERN.search(content) or 
                   self.SIMPLE_TIME_PATTERN.search(content))
    
    def _parse_json(self, content: str) -> List[NarrationSegment]:
        """
        Parse JSON format script.
        
        Expected format:
        [
            {"id": "1", "start_sec": 0, "end_sec": 8, "text": "النص هنا"},
            {"id": "2", "start_sec": 8, "duration_sec": 10, "text": "النص الثاني"}
        ]
        """
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON format: {e}")
        
        if isinstance(data, dict):
            # Handle single segment or wrapped format
            if "segments" in data:
                data = data["segments"]
            else:
                data = [data]
        
        if not isinstance(data, list):
            raise ValueError("JSON must be an array of segments")
        
        segments = []
        for i, item in enumerate(data):
            if not isinstance(item, dict):
                continue
            
            # Ensure id exists
            if "id" not in item:
                item["id"] = str(i + 1)
            
            # Handle text field variations
            if "text" not in item:
                item["text"] = item.get("content", item.get("narration", ""))
            
            # Handle timing variations
            if "start_sec" not in item:
                item["start_sec"] = item.get("start", item.get("start_time", 0))
            
            if "end_sec" not in item and "duration_sec" not in item:
                if "end" in item:
                    item["end_sec"] = item["end"]
                elif "end_time" in item:
                    item["end_sec"] = item["end_time"]
                elif "duration" in item:
                    item["duration_sec"] = item["duration"]
                else:
                    # Estimate duration based on text length
                    item["duration_sec"] = self._estimate_duration(item["text"])
            
            try:
                segment = NarrationSegment.from_dict(item)
                segments.append(segment)
            except (KeyError, ValueError) as e:
                print(f"Warning: Skipping invalid segment {i}: {e}")
        
        self.segments = segments
        return segments
    
    def _parse_timestamped(self, content: str) -> List[NarrationSegment]:
        """
        Parse timestamped text format.
        
        Expected formats:
        [00:00-00:08] هنبدأ نشرح الموديول...
        00:08-00:15 النص الثاني
        [0:00 - 0:08] Another format
        """
        segments = []
        lines = content.strip().split("\n")
        segment_id = 1
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Try full timestamp pattern first
            match = self.TIMESTAMP_PATTERN.match(line)
            if match:
                groups = match.groups()
                start_min, start_sec = int(groups[0]), int(groups[1])
                start_ms = int(groups[2]) if groups[2] else 0
                end_min, end_sec = int(groups[3]), int(groups[4])
                end_ms = int(groups[5]) if groups[5] else 0
                text = groups[6].strip()
                
                start_total = start_min * 60 + start_sec + start_ms / 1000
                end_total = end_min * 60 + end_sec + end_ms / 1000
            else:
                # Try simple pattern
                match = self.SIMPLE_TIME_PATTERN.match(line)
                if match:
                    groups = match.groups()
                    start_min, start_sec = int(groups[0]), int(groups[1])
                    end_min, end_sec = int(groups[2]), int(groups[3])
                    text = groups[4].strip()
                    
                    start_total = start_min * 60 + start_sec
                    end_total = end_min * 60 + end_sec
                else:
                    # No timestamp found, skip or treat as continuation
                    continue
            
            if text:
                segment = NarrationSegment(
                    id=str(segment_id),
                    text=text,
                    start_sec=start_total,
                    end_sec=end_total,
                )
                segments.append(segment)
                segment_id += 1
        
        self.segments = segments
        return segments
    
    def _parse_plain(self, content: str) -> List[NarrationSegment]:
        """
        Parse plain text format (line-by-line or paragraph-by-paragraph).
        Auto-assigns default durations based on text length.
        """
        segments = []
        
        # Split by double newlines (paragraphs) or single newlines
        if "\n\n" in content:
            blocks = content.split("\n\n")
        else:
            blocks = content.split("\n")
        
        current_time = 0.0
        segment_id = 1
        
        for block in blocks:
            text = block.strip()
            if not text:
                continue
            
            # Estimate duration based on text length
            duration = self._estimate_duration(text)
            
            segment = NarrationSegment(
                id=str(segment_id),
                text=text,
                start_sec=current_time,
                end_sec=current_time + duration,
            )
            segments.append(segment)
            
            current_time += duration + self.MIN_SEGMENT_GAP
            segment_id += 1
        
        self.segments = segments
        return segments
    
    def _estimate_duration(self, text: str) -> float:
        """
        Estimate speech duration based on text length.
        
        Uses an approximate speaking rate for Arabic/English mixed content.
        ~150 words per minute in Arabic, ~180 in English.
        """
        if not text:
            return self.DEFAULT_SEGMENT_DURATION
        
        # Count words (handle Arabic and English)
        words = len(text.split())
        
        # Also count Arabic characters for more accuracy
        arabic_chars = sum(1 for c in text if '\u0600' <= c <= '\u06FF')
        
        # Estimate: Arabic characters / 5 ≈ words, speaking rate ~150 wpm
        # English words at ~180 wpm
        # Blended estimate
        estimated_words = max(words, arabic_chars / 5)
        
        # Speaking rate: ~2.5 words per second (150 wpm)
        duration = estimated_words / 2.5
        
        # Clamp to reasonable bounds
        return max(2.0, min(duration, 60.0))
    
    def to_json(self, pretty: bool = True) -> str:
        """
        Export segments to JSON string.
        
        Args:
            pretty: Whether to format with indentation.
            
        Returns:
            JSON string representation of segments.
        """
        data = [seg.to_dict() for seg in self.segments]
        if pretty:
            return json.dumps(data, indent=2, ensure_ascii=False)
        return json.dumps(data, ensure_ascii=False)
    
    def save_to_file(self, file_path: Union[str, Path]) -> None:
        """Save segments to a JSON file."""
        file_path = Path(file_path)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(self.to_json())
    
    def update_segment(self, segment_id: str, **kwargs) -> Optional[NarrationSegment]:
        """
        Update a segment by ID.
        
        Args:
            segment_id: ID of the segment to update.
            **kwargs: Fields to update.
            
        Returns:
            Updated segment or None if not found.
        """
        for seg in self.segments:
            if seg.id == segment_id:
                for key, value in kwargs.items():
                    if hasattr(seg, key):
                        setattr(seg, key, value)
                # Recalculate duration if times changed
                if "start_sec" in kwargs or "end_sec" in kwargs:
                    seg.duration_sec = seg.end_sec - seg.start_sec
                return seg
        return None
    
    def get_segment(self, segment_id: str) -> Optional[NarrationSegment]:
        """Get a segment by ID."""
        for seg in self.segments:
            if seg.id == segment_id:
                return seg
        return None
    
    def get_total_duration(self) -> float:
        """Get total duration of all segments."""
        if not self.segments:
            return 0.0
        return max(seg.end_sec for seg in self.segments)


# Example usage and testing
if __name__ == "__main__":
    parser = ScriptParser()
    
    # Test JSON parsing
    json_script = '''
    [
        {"id": "1", "start_sec": 0, "end_sec": 8, "text": "هنبدأ نشرح موديول المبيعات في Odoo"},
        {"id": "2", "start_sec": 8, "duration_sec": 10, "text": "أول حاجة هنفتح صفحة الـ POS"},
        {"id": "3", "start_sec": 18, "end_sec": 25, "text": "دلوقتي هنضيف Invoice جديدة"}
    ]
    '''
    
    segments = parser.parse(json_script)
    print("=== JSON Parsing ===")
    for seg in segments:
        print(f"[{seg.id}] {seg.start_sec:.1f}s - {seg.end_sec:.1f}s ({seg.duration_sec:.1f}s): {seg.text[:40]}...")
    
    # Test timestamped parsing
    timestamped_script = '''
    [00:00-00:08] هنبدأ نشرح موديول المبيعات في Odoo
    [00:08-00:18] أول حاجة هنفتح صفحة الـ POS
    [00:18-00:25] دلوقتي هنضيف Invoice جديدة
    '''
    
    segments = parser.parse(timestamped_script)
    print("\n=== Timestamped Parsing ===")
    for seg in segments:
        print(f"[{seg.id}] {seg.start_sec:.1f}s - {seg.end_sec:.1f}s ({seg.duration_sec:.1f}s): {seg.text[:40]}...")
    
    # Test plain text parsing
    plain_script = '''
    هنبدأ نشرح موديول المبيعات في Odoo
    
    أول حاجة هنفتح صفحة الـ POS ونشوف الـ products
    
    دلوقتي هنضيف Invoice جديدة ونشوف الـ Workflow
    '''
    
    segments = parser.parse(plain_script)
    print("\n=== Plain Text Parsing ===")
    for seg in segments:
        print(f"[{seg.id}] {seg.start_sec:.1f}s - {seg.end_sec:.1f}s ({seg.duration_sec:.1f}s): {seg.text[:40]}...")
    
    # Test JSON export
    print("\n=== JSON Export ===")
    print(parser.to_json())
