import os
from pathlib import Path


LOCK_FILE = Path(__file__).resolve().parent.parent / ".bot.lock"


def process_is_running(pid: int) -> bool:
    try:
        import ctypes
        process = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if process:
            ctypes.windll.kernel32.CloseHandle(process)
            return True
        return False
    except Exception:
        return False


def acquire_bot_lock() -> None:
    if LOCK_FILE.exists():
        try:
            old_pid = int(LOCK_FILE.read_text(encoding="utf-8").strip())
        except (ValueError, OSError):
            old_pid = 0

        if old_pid and process_is_running(old_pid):
            raise RuntimeError(
                f"ربات قبلاً در حال اجرا است (PID: {old_pid})."
                " فقط یک نمونه از bot/main.py را اجرا کنید."
            )

        if LOCK_FILE.exists():
            LOCK_FILE.unlink(missing_ok=True)

    LOCK_FILE.write_text(str(os.getpid()), encoding="utf-8")


def release_bot_lock() -> None:
    try:
        current_pid = int(LOCK_FILE.read_text(encoding="utf-8").strip())
        if current_pid == os.getpid():
            LOCK_FILE.unlink(missing_ok=True)
    except (ValueError, OSError):
        pass
