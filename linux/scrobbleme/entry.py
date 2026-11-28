# Спільна точка входу для `python3 -m scrobbleme` і лаунчера /usr/bin/scrobbleme.
# Режим --wait-for-player обходиться без Qt: фоновому процесу, що висить увесь сеанс,
# не треба тягнути PySide6 у пам'ять.
from __future__ import annotations


def main(argv: list[str]) -> int:
    if "--wait-for-player" in argv:
        from .services import player_watch

        return player_watch.run()
    from .ui.app import main as app_main

    return app_main(argv)
