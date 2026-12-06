"""Background Blender does not run its UI loop. Pump the production timer on its main thread."""

import importlib
import os
import sys
import time
from pathlib import Path
import bpy

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
if os.environ.get("OPENPYRO_PACKAGE"):
    import addon_utils

    bpy.ops.extensions.package_install_files(
        filepath=os.environ["OPENPYRO_PACKAGE"],
        repo="user_default",
        enable_on_install=True,
    )
    names = [
        m.__name__
        for m in addon_utils.modules()
        if m.__name__.endswith(".openpyro_studio")
    ]
    assert names and addon_utils.check(names[0])[1], names
    module = importlib.import_module(names[0])
else:
    import openpyro as module

    module.register()
bridge = importlib.import_module(module.__name__ + ".bridge")
folder = bridge.start()
path = Path(os.environ["OPENPYRO_EXCHANGE"])
(path / "session.txt").write_text(folder, encoding="utf8")
try:
    end = time.monotonic() + 180
    while time.monotonic() < end and not (path / "finished").exists():
        bridge.tick()
        time.sleep(0.01)
finally:
    bridge.stop()
