import subprocess
import shutil
import os
import time
import json
import logging
import tempfile
import resource
import hashlib
from typing import Optional, Tuple, Dict, Any

from nakshatra.cognition.plan import Plan, Step, ActionType
from nakshatra.runtime.result import ExecutionResult
from nakshatra.config import settings

# Setup internal audit logger
audit_logger = logging.getLogger("nakshatra_audit")
audit_logger.setLevel(logging.INFO)
os.makedirs(os.path.dirname(settings.RUNTIME_AUDIT_LOG), exist_ok=True)
_handler = logging.FileHandler(settings.RUNTIME_AUDIT_LOG)
_handler.setFormatter(logging.Formatter('%(message)s'))
audit_logger.addHandler(_handler)

class RuntimeExecutor:
    """
    Phase 2 Executor: Sandboxed Single-Shot Runner.
    Wraps commands in 'bwrap' for isolation.
    """

    @staticmethod
    def is_sandbox_available() -> bool:
        """Checks if bubblewrap is installed and executable."""
        return shutil.which(settings.BWRAP_PATH) is not None

    @staticmethod
    def _set_resource_limits():
        """
        Kernel-level resource limits applied to the child process (preexec_fn).
        """
        resource.setrlimit(resource.RLIMIT_CPU, (settings.EXECUTION_CPU_TIME_SECONDS, settings.EXECUTION_CPU_TIME_SECONDS))
        resource.setrlimit(resource.RLIMIT_AS, (settings.EXECUTION_AS_BYTES, settings.EXECUTION_AS_BYTES))
        resource.setrlimit(resource.RLIMIT_NOFILE, (settings.EXECUTION_FILE_LIMIT, settings.EXECUTION_FILE_LIMIT))
        # 10MB file write limit
        limit_fsize = 10 * 1024 * 1024 
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit_fsize, limit_fsize))

    @staticmethod
    def _audit_log(event_type: str, step_id: int, result: dict):
        """Writes a structured JSON event to the audit log."""
        entry = {
            "timestamp": time.time(),
            "event": event_type,
            "step_id": step_id,
            "data": result
        }
        audit_logger.info(json.dumps(entry))

    @staticmethod
    def _prepare_sandbox() -> str:
        """Creates a secure, ephemeral directory for this run."""
        if not os.path.exists(settings.SANDBOX_BASE_DIR):
            os.makedirs(settings.SANDBOX_BASE_DIR, mode=0o700, exist_ok=True)
        return tempfile.mkdtemp(dir=settings.SANDBOX_BASE_DIR)

    @staticmethod
    def execute_step(plan: Plan, step: Step) -> ExecutionResult:
        """
        Executes a SINGLE step inside the sandbox.
        """
        # 1. Pre-flight Checks
        if not RuntimeExecutor.is_sandbox_available():
            return ExecutionResult(
                success=False, allowed=False, 
                reason="Execution denied: sandbox (bwrap) unavailable.",
                blocked_steps=[step.step_id]
            )

        if not step.payload or not step.payload.strip():
             return ExecutionResult(success=False, allowed=True, reason="Empty payload.")

        sandbox_path = RuntimeExecutor._prepare_sandbox()
        start_time = time.time()
        
        # 2. Construct Bubblewrap Command
        cmd = [
            settings.BWRAP_PATH,
            "--die-with-parent",
            "--unshare-all",
            # "--disable-ipc",
            "--tmpfs", "/tmp",     
            "--tmpfs", "/run",
            "--ro-bind", "/usr", "/usr", 
            "--ro-bind", "/bin", "/bin",
            "--ro-bind", "/lib", "/lib",
            "--ro-bind", "/lib64", "/lib64",
            "--dev", "/dev",
            "--proc", "/proc",
            "--chdir", "/work",
            "--bind", sandbox_path, "/work", 
            "--setenv", "HOME", "/work",
            # FIX: Add PATH so the shell can find 'ls' and 'mkdir'
            "--setenv", "PATH", "/usr/bin:/bin", 
            "--",
            "/bin/sh", "-c", step.payload
        ]

        exit_code = -1
        stdout_str = ""
        stderr_str = ""
        
        try:
            # 3. Invoke Subprocess
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=settings.EXECUTION_TIMEOUT_SECONDS,
                preexec_fn=RuntimeExecutor._set_resource_limits,
                close_fds=True
            )
            
            exit_code = proc.returncode
            stdout_str = proc.stdout[:settings.STDOUT_MAX_BYTES]
            stderr_str = proc.stderr[:settings.STDERR_MAX_BYTES]

        except subprocess.TimeoutExpired:
            exit_code = 124 
            stderr_str = f"Execution timed out after {settings.EXECUTION_TIMEOUT_SECONDS}s"
        except Exception as e:
            exit_code = 255
            stderr_str = f"Internal Executor Error: {str(e)}"
        finally:
            # 4. Cleanup
            duration = (time.time() - start_time) * 1000
            if os.path.exists(sandbox_path):
                shutil.rmtree(sandbox_path, ignore_errors=True)

        success = (exit_code == 0)
        
        # 5. Telemetry & Audit
        command_hash = hashlib.sha256(step.payload.encode()).hexdigest()
        
        telemetry = {
            "exit_code": exit_code,
            "duration_ms": duration,
            "stdout_len": len(stdout_str),
            "command_hash": command_hash,
        }
        
        RuntimeExecutor._audit_log("execution_attempt", step.step_id, telemetry)

        return ExecutionResult(
            success=success,
            allowed=True,
            reason=f"Exit Code: {exit_code}",
            executed_steps=[step.step_id] if success else [],
            blocked_steps=[], 
            exit_code=exit_code,
            stdout=stdout_str,
            stderr=stderr_str,
            duration_ms=duration,
            metadata=telemetry
        )
