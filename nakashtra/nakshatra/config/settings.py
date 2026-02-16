import os

# ----------------------------
# System Identity
# ----------------------------
SYSTEM_NAME = "Nakshatra"
SYSTEM_VERSION = "0.2.0"

# ----------------------------
# Paths (System-owned)
# ----------------------------
# We use /tmp for development to avoid Permission Errors
BASE_WORK_DIR = "/tmp/nakshatra"
TEMP_DIR = f"{BASE_WORK_DIR}/tmp"
CACHE_DIR = f"{BASE_WORK_DIR}/cache"

# ----------------------------
# Logging & Artifacts
# ----------------------------
# FIX: Moved logs to /tmp so you don't need 'sudo'
LOG_BASE_DIR = f"{BASE_WORK_DIR}/logs"

# Ensure log directories exist
os.makedirs(LOG_BASE_DIR, exist_ok=True)

SYSTEM_LOG_DIR = f"{LOG_BASE_DIR}/system"
GOVERNANCE_LOG_DIR = f"{LOG_BASE_DIR}/governance"
RUNTIME_LOG_DIR = f"{LOG_BASE_DIR}/runtime"
MEMORY_LOG_DIR = f"{LOG_BASE_DIR}/memory"

# This was the missing line causing errors earlier
RUNTIME_AUDIT_LOG = f"{RUNTIME_LOG_DIR}/audit.jsonl"

# Structured logs
JSON_LOG_ENABLED = True
JSON_LOG_EXTENSION = ".jsonl"

# ----------------------------
# Execution / Runtime / Sandbox
# ----------------------------
# Master Switch
EXECUTION_ENABLED = True             # Enabled for Level 2 testing

# Resource Limits
EXECUTION_TIMEOUT_SECONDS = 10        # Wallclock timeout
EXECUTION_CPU_TIME_SECONDS = 5        # RLIMIT_CPU
EXECUTION_AS_BYTES = 200 * 1024 * 1024  # RLIMIT_AS = 200MB (Virtual Memory)
EXECUTION_FILE_LIMIT = 16             # RLIMIT_NOFILE (Max open files)

# Output Limits
STDOUT_MAX_BYTES = 8192               # Truncate logs
STDERR_MAX_BYTES = 8192

# Bubblewrap Configuration
BWRAP_PATH = "/usr/bin/bwrap"         # Verify this exists with `which bwrap`
SANDBOX_BASE_DIR = f"{BASE_WORK_DIR}/sandbox"
