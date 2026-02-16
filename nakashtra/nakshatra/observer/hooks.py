"""
Observer Hooks
==============

Provides decorators and instrumentation for automatic observation capture.

CRITICAL: Hooks capture facts, never infer.
- Record function entry/exit
- Capture timing
- Snapshot call stacks
- NO classification, NO importance filtering
"""

import functools
import time
import traceback
import inspect
from typing import Optional, Callable, Any, Dict
from datetime import datetime, timezone

from nakshatra.observer.observation import ObservationKind
from nakshatra.observer.watcher import get_global_watcher

import logging
logger = logging.getLogger(__name__)


def get_call_stack(skip_frames: int = 0) -> list[str]:
    """
    Capture current call stack.
    
    Args:
        skip_frames: Number of frames to skip
        
    Returns:
        List of stack frames as strings
    """
    stack = traceback.extract_stack()[:-skip_frames-1]
    return [
        f"{frame.filename}:{frame.lineno} in {frame.name}"
        for frame in stack
    ]


def serialize_value(value: Any, max_depth: int = 3) -> Any:
    """
    Serialize value for observation (lightweight).
    
    Args:
        value: Value to serialize
        max_depth: Maximum recursion depth
        
    Returns:
        Serializable representation
    """
    if max_depth <= 0:
        return f"<{type(value).__name__}>"
    
    # Primitives
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    
    # Containers
    if isinstance(value, dict):
        return {
            k: serialize_value(v, max_depth - 1)
            for k, v in list(value.items())[:10]  # Limit size
        }
    elif isinstance(value, (list, tuple)):
        return [
            serialize_value(item, max_depth - 1)
            for item in list(value)[:10]  # Limit size
        ]
    
    # Objects - capture type and repr
    try:
        return {
            "__type__": type(value).__name__,
            "__repr__": str(value)[:100],  # Truncate
        }
    except:
        return f"<{type(value).__name__}>"


def observe(
    kind: Optional[ObservationKind] = None,
    capture_inputs: bool = True,
    capture_outputs: bool = True,
    capture_call_stack: bool = False,
    tags: Optional[Dict[str, str]] = None,
):
    """
    Decorator to automatically observe function calls.
    
    Creates TWO observations:
    1. function_call (entry) - captures inputs
    2. function_return (exit) - captures outputs and duration
       OR exception - if function raises
    
    Args:
        kind: Override observation kind (default: auto-detect)
        capture_inputs: Whether to capture input parameters
        capture_outputs: Whether to capture return values
        capture_call_stack: Whether to capture call stack
        tags: Optional metadata tags
        
    Usage:
        @observe
        def my_function(x, y):
            return x + y
    
    IMPORTANT: This decorator is lightweight. It captures facts only.
    No inference, no classification, no filtering.
    """
    def decorator(func: Callable) -> Callable:
        # Get function metadata
        func_name = func.__name__
        module_name = func.__module__
        subject = f"{module_name}.{func_name}"
        
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # Get watcher
            watcher = get_global_watcher()
            if watcher is None:
                # No watcher - just call function
                return func(*args, **kwargs)
            
            # Capture call start
            start_time = time.monotonic_ns()
            
            # Capture inputs if enabled
            inputs_data = None
            if capture_inputs:
                try:
                    # Get function signature
                    sig = inspect.signature(func)
                    bound = sig.bind(*args, **kwargs)
                    bound.apply_defaults()
                    
                    # Serialize arguments
                    inputs_data = {
                        name: serialize_value(value)
                        for name, value in bound.arguments.items()
                    }
                except Exception as e:
                    logger.debug(f"Failed to capture inputs for {func_name}: {e}")
                    inputs_data = {"__capture_error__": str(e)}
            
            # Capture call stack if enabled
            call_stack_data = None
            if capture_call_stack:
                try:
                    call_stack_data = get_call_stack(skip_frames=2)
                except Exception as e:
                    logger.debug(f"Failed to capture call stack: {e}")
            
            # Record function_call observation
            call_obs = watcher.observe_event(
                kind=kind or ObservationKind.FUNCTION_CALL,
                subject=subject,
                event="call",
                inputs=inputs_data,
                call_stack=call_stack_data,
                tags=tags,
            )
            
            # Execute function
            exception_raised = None
            result = None
            
            try:
                result = func(*args, **kwargs)
            except Exception as e:
                exception_raised = e
                raise
            finally:
                # Capture duration
                end_time = time.monotonic_ns()
                duration_ns = end_time - start_time
                
                # Capture outputs if enabled
                outputs_data = None
                if capture_outputs and exception_raised is None:
                    try:
                        outputs_data = {
                            "return": serialize_value(result)
                        }
                    except Exception as e:
                        logger.debug(f"Failed to capture outputs for {func_name}: {e}")
                        outputs_data = {"__capture_error__": str(e)}
                elif exception_raised is not None:
                    # Capture exception info
                    outputs_data = {
                        "exception": type(exception_raised).__name__,
                        "message": str(exception_raised),
                    }
                
                # Record return or exception observation
                return_kind = (
                    ObservationKind.EXCEPTION if exception_raised
                    else kind or ObservationKind.FUNCTION_RETURN
                )
                
                return_obs = watcher.observe_event(
                    kind=return_kind,
                    subject=subject,
                    event="return" if not exception_raised else "exception",
                    outputs=outputs_data,
                    duration_ns=duration_ns,
                    tags=tags,
                )
            
            return result
        
        return wrapper
    
    return decorator


def observe_state_change(
    subject: str,
    state_before: Optional[Dict[str, Any]] = None,
    state_after: Optional[Dict[str, Any]] = None,
    tags: Optional[Dict[str, str]] = None,
):
    """
    Manually record a state change observation.
    
    Use this when you need to observe state changes that aren't
    tied to function calls.
    
    Args:
        subject: What is changing
        state_before: State before change
        state_after: State after change
        tags: Optional metadata tags
    """
    watcher = get_global_watcher()
    if watcher is None:
        logger.warning("No global watcher initialized")
        return
    
    watcher.observe_event(
        kind=ObservationKind.STATE_CHANGE,
        subject=subject,
        event="change",
        state_before=state_before,
        state_after=state_after,
        tags=tags,
    )


def observe_resource_usage(
    subject: str,
    metrics: Dict[str, Any],
    tags: Optional[Dict[str, str]] = None,
):
    """
    Manually record resource usage observation.
    
    Args:
        subject: What resource is being measured
        metrics: Resource metrics (CPU, memory, etc.)
        tags: Optional metadata tags
    """
    watcher = get_global_watcher()
    if watcher is None:
        logger.warning("No global watcher initialized")
        return
    
    watcher.observe_event(
        kind=ObservationKind.RESOURCE_USAGE,
        subject=subject,
        event="measure",
        outputs=metrics,
        tags=tags,
    )


def observe_custom(
    subject: str,
    event: str,
    data: Optional[Dict[str, Any]] = None,
    tags: Optional[Dict[str, str]] = None,
):
    """
    Record a custom observation.
    
    Use this for domain-specific events that don't fit standard categories.
    
    Args:
        subject: What is being observed
        event: What happened
        data: Event data
        tags: Optional metadata tags
    """
    watcher = get_global_watcher()
    if watcher is None:
        logger.warning("No global watcher initialized")
        return
    
    watcher.observe_event(
        kind=ObservationKind.CUSTOM,
        subject=subject,
        event=event,
        outputs=data,
        tags=tags,
    )
