# Робочий потік для мережевих запитів: last.fm і завантаження обкладинок не повинні блокувати вікно.
# run(fn, done) виконує fn у фоновому потоці, а done(result, exc) — знову в головному потоці Qt
# (через сигнал із чергою), тож done може спокійно чіпати віджети.
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from PySide6.QtCore import QObject, Qt, Signal


class Worker(QObject):
    _finished = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        # Кілька потоків: черга скроблів може чекати таймаут, а «зараз грає» й обкладинки — ні.
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="scrobbleme")
        self._finished.connect(lambda cb: cb(), Qt.QueuedConnection)

    def run(self, fn: Callable, done: Callable | None = None) -> None:
        def task():
            try:
                result, exc = fn(), None
            except Exception as e:  # noqa: BLE001 — помилку віддаємо в done
                result, exc = None, e
            if done is not None:
                self._finished.emit(lambda: done(result, exc))

        self._pool.submit(task)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
