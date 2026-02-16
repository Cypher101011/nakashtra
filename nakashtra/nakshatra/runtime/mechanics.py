# kali_purush/runtime/mechanics.py
import os
import subprocess
from typing import Tuple

class Mechanics:
    """
    The actual implementation of effects.
    This is where the rubber meets the road.
    """

    @staticmethod
    def execute_shell(command: str) -> Tuple[bool, str]:
        """
        Actually runs a shell command.
        """
        try:
            # SAFETY NOTE: In production, use list-based args (shlex.split) 
            # and strictly limit environment variables.
            # For this v1 skeleton, we execute purely.
            result = subprocess.run(
                command, 
                shell=True, 
                capture_output=True, 
                text=True,
                check=True
            )
            return True, result.stdout or "Command executed successfully."
        except subprocess.CalledProcessError as e:
            return False, f"Error: {e.stderr}"
        except Exception as e:
            return False, f"System Error: {str(e)}"

    @staticmethod
    def echo(message: str) -> Tuple[bool, str]:
        """
        Simulates talking to the user.
        """
        print(f"[SYSTEM]: {message}")
        return True, "Message delivered."
