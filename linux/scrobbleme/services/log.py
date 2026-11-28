# Простий журнал у ~/.local/share/scrobbleme/log.txt: що грало, що заскроблено, помилки.
# Викликається звідусіль; безпечний для кількох потоків. Файл обрізається, коли переростає 1 МБ.
from __future__ import annotations

import os
import sys
import threading
import traceback
from datetime import datetime

from . import paths

MAX_SIZE = 1024 * 1024
_lock = threading.Lock()


def write(message: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}\n"
    with _lock:
        try:
            os.makedirs(paths.DATA_DIR, exist_ok=True)
            if os.path.exists(paths.LOG) and os.path.getsize(paths.LOG) > MAX_SIZE:
                os.replace(paths.LOG, paths.LOG + ".old")
            with open(paths.LOG, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass  # журнал не має ламати застосунок
    if sys.stderr and sys.stderr.isatty():
        sys.stderr.write(line)


def error(context: str, exc: BaseException) -> None:
    detail = "".join(traceback.format_exception_only(type(exc), exc)).strip()
    write(f"ПОМИЛКА ({context}): {detail}")
