"""Run the memtoad tool from the plugin, with nothing installed: python3 -I <plugin>/memtoad/run.py <command> ...

-I keeps the project it runs in off the import path, so a project's own json.py or memtoad/ can't take its place.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from memtoad.cli import main  # noqa: E402

raise SystemExit(main())
