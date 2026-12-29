"""Starts Brian."""
import fcntl
import os
import pathlib
import signal
import sys

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"


def main():
    DATA.mkdir(exist_ok=True)
    lock = open(DATA / "running.lock", "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        already_running(lock)
    lock.truncate(0)
    lock.write(str(os.getpid()))
    lock.flush()
    from .window import run
    run()


def already_running(lock):
    """Brings back the window of the Brian who is already here."""
    lock.seek(0)
    pid = lock.read().strip()
    if pid.isdigit():
        os.kill(int(pid), signal.SIGUSR1)
        sys.exit("Brian was already running, so I've brought his window back.\n"
                 "If you wanted to restart him, press Quit in that window, then run this again.")
    sys.exit("Brian is already running. Quit him first, then try again.")


if __name__ == "__main__":
    main()
