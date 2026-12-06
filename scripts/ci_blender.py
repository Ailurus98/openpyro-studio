"""Fetch an official, checksum-verified Blender distribution into a CI cache."""

import hashlib
import os
import platform
import subprocess
import sys
import urllib.request
from pathlib import Path


def install(version, cache):
    base = (
        "https://download.blender.org/release/Blender"
        + ".".join(version.split(".")[:2])
        + "/"
    )
    system = platform.system()
    arm = platform.machine().lower() in ("arm64", "aarch64")
    suffix = {
        "Windows": "windows-" + ("arm64" if arm else "x64") + ".zip",
        "Linux": "linux-x64.tar.xz",
        "Darwin": "macos-" + ("arm64" if arm else "x64") + ".dmg",
    }[system]
    name = "blender-" + version + "-" + suffix
    dest = cache / version
    dest.mkdir(parents=True, exist_ok=True)
    file = dest / name
    checks = (
        urllib.request.urlopen(base + "blender-" + version + ".sha256", timeout=60)
        .read()
        .decode()
    )
    digest = next(
        line.split()[0] for line in checks.splitlines() if line.endswith(name)
    )
    if (
        not file.exists()
        or hashlib.file_digest(file.open("rb"), "sha256").hexdigest() != digest
    ):
        urllib.request.urlretrieve(base + name, file)
        with file.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Blender archive checksum mismatch")
    if system == "Darwin":
        mount = dest / "mount"
        mount.mkdir(exist_ok=True)
        subprocess.run(
            [
                "hdiutil",
                "attach",
                "-readonly",
                "-nobrowse",
                "-mountpoint",
                str(mount),
                str(file),
            ],
            check=True,
        )
        return next(mount.glob("*.app/Contents/MacOS/Blender"))
    exe = "blender.exe" if system == "Windows" else "blender"
    found = list(dest.glob("blender-*/" + exe))
    if not found:
        subprocess.run(["tar", "-xf", str(file), "-C", str(dest)], check=True)
    return next(dest.glob("blender-*/" + exe))


if __name__ == "__main__":
    path = install(sys.argv[1], Path(sys.argv[2]).resolve())
    if os.environ.get("GITHUB_ENV"):
        with open(os.environ["GITHUB_ENV"], "a", encoding="utf8") as f:
            print("BLENDER_EXE=" + str(path), file=f)
    print(path)
