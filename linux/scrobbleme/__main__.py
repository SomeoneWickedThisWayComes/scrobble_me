# Точка входу: `python3 -m scrobbleme [--minimized | --wait-for-player]`.
# Встановлений пакет запускає те саме через /usr/bin/scrobbleme.
import sys

from .entry import main

sys.exit(main(sys.argv))
