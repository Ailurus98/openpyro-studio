"""Build the host library offline and install it next to the Blender add-on."""

from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
target = root / "native" / "target"
name = {
    "win32": "openpyro_transport.dll",
    "darwin": "libopenpyro_transport.dylib",
    "linux": "libopenpyro_transport.so",
}[sys.platform]
subprocess.run(
    ["cargo", "build", "--locked", "--release", "--offline", "--target-dir", str(target)],
    cwd=root / "native", check=True,
)
shutil.copy2(target / "release" / name, root / "openpyro" / name)
subprocess.run(
    [sys.executable, "-c", "from openpyro import native; assert all((native.solver, native.grains, native.burn))"],
    cwd=root, check=True,
)
print(f"Loaded {name}")
