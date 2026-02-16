"""
Call Stack Capture
==================

Frame-safe call stack capture for observations.
Provides minimal, structured stack information without overhead.
"""

import inspect
import sys
from typing import List, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class StackFrame:
    """Structured stack frame information."""
    filename: str
    line_number: int
    function_name: str
    module_name: str
    code_context: Optional[str] = None
    
    def to_string(self) -> str:
        """Convert to compact string representation."""
        return f"{self.module_name}.{self.function_name}:{self.line_number}"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "file": self.filename,
            "line": self.line_number,
            "function": self.function_name,
            "module": self.module_name,
        }


def capture_call_stack(
    skip_frames: int = 0,
    max_depth: int = 20,
    include_context: bool = False,
) -> List[StackFrame]:
    """
    Capture current call stack safely.
    
    Args:
        skip_frames: Number of frames to skip (e.g., skip this function)
        max_depth: Maximum stack depth to capture
        include_context: Whether to include code context
        
    Returns:
        List of StackFrame objects
    """
    frames = []
    
    try:
        # Get current frame
        current_frame = inspect.currentframe()
        if current_frame is None:
            return frames
        
        # Skip this function and requested frames
        for _ in range(skip_frames + 1):
            if current_frame.f_back:
                current_frame = current_frame.f_back
            else:
                break
        
        # Capture frames
        depth = 0
        while current_frame and depth < max_depth:
            try:
                frame_info = inspect.getframeinfo(current_frame)
                
                # Extract module name
                module_name = current_frame.f_globals.get('__name__', '<unknown>')
                
                # Get code context if requested
                code_context = None
                if include_context and frame_info.code_context:
                    code_context = frame_info.code_context[0].strip()
                
                frame = StackFrame(
                    filename=frame_info.filename,
                    line_number=frame_info.lineno,
                    function_name=frame_info.function,
                    module_name=module_name,
                    code_context=code_context,
                )
                
                frames.append(frame)
                
            except Exception:
                # Skip problematic frames
                pass
            
            current_frame = current_frame.f_back
            depth += 1
            
    except Exception:
        # If anything goes wrong, return what we have
        pass
    
    return frames


def format_call_stack(frames: List[StackFrame]) -> List[str]:
    """
    Format call stack for observation storage.
    
    Args:
        frames: List of StackFrame objects
        
    Returns:
        List of formatted strings
    """
    return [frame.to_string() for frame in frames]


def get_caller_info(skip_frames: int = 0) -> Optional[StackFrame]:
    """
    Get information about the calling function.
    
    Args:
        skip_frames: Additional frames to skip
        
    Returns:
        StackFrame of caller or None
    """
    frames = capture_call_stack(skip_frames=skip_frames + 1, max_depth=1)
    return frames[0] if frames else None


def is_nakshatra_frame(frame: StackFrame) -> bool:
    """Check if frame is from Nakshatra code."""
    return frame.module_name.startswith('nakshatra.')


def filter_application_frames(
    frames: List[StackFrame],
    exclude_nakshatra: bool = True,
) -> List[StackFrame]:
    """
    Filter stack frames to application code only.
    
    Args:
        frames: List of frames
        exclude_nakshatra: Whether to exclude Nakshatra internal frames
        
    Returns:
        Filtered frames
    """
    filtered = []
    
    for frame in frames:
        # Skip standard library
        if '/lib/python' in frame.filename:
            continue
        
        # Skip site-packages
        if '/site-packages/' in frame.filename:
            continue
        
        # Skip Nakshatra internals if requested
        if exclude_nakshatra and is_nakshatra_frame(frame):
            continue
        
        filtered.append(frame)
    
    return filtered
