"""Fetch an official, checksum-verified Blender distribution into a CI cache."""

import hashlib
import os
import platform
import subprocess
import sys
import shutil
import time
import urllib.request
from http.client import HTTPException
from pathlib import Path


# From download.blender.org, recorded in Actions run 52498326224.
# Ubuntu hosted runners intermittently receive 403 on the checksum endpoint.
PUBLISHER_HASHES = {
    "blender-4.5.17-linux-x64.tar.xz": "b7d09d1aa7c346fed1e56390e815dbf1589d47324734fbad9e2007fe75ca0b8d",
    "blender-5.2.5-linux-x64.tar.xz": "6a93f1316ea794dec3027129fbc05f48b368184be25a8f993dd0301a6020a204",
}

SOURCES = (
    "https://download.blender.org/release/",
    "https://mirrors.dotsrc.org/blender/release/",
    "https://ftp.halifax.rwth-aachen.de/blender/release/",
)


def fetch(version, name, target=None, digest=None, archive=None):
    directory = "Blender" + ".".join(version.split(".")[:2]) + "/"
    # Only the publisher can supply checksums. Mirrors serve archives only.
    sources = SOURCES[:1] if target is None else SOURCES
    for attempt in range(3):
        if attempt:
            time.sleep(4 ** attempt)
        for source in sources:
            url = source + directory + name
            request = urllib.request.Request(url, headers={"User-Agent": "OpenPyro-CI/1.0"})
            try:
                with urllib.request.urlopen(request, timeout=90) as response:
                    if target is None:
                        data = response.read().decode()
                        for line in data.splitlines():
                            parts = line.split()
                            if len(parts) == 2 and parts[1].lstrip("*") == archive:
                                if len(bytes.fromhex(parts[0])) == 32:
                                    return parts[0].lower()
                        raise ValueError(f"No valid checksum for {archive}")
                    partial = target.with_name(name + ".part")
                    try:
                        with partial.open("wb") as out:
                            shutil.copyfileobj(response, out)
                        if checksum(partial) != digest:
                            raise ValueError("Blender archive checksum mismatch")
                        partial.replace(target)
                        return
                    finally:
                        partial.unlink(missing_ok=True)
            except (OSError, HTTPException, ValueError) as error:
                print(f"Attempt {attempt + 1}: {url}: {error}", flush=True)
                last_error = error
    raise RuntimeError(f"Could not download {name}") from last_error


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def install(version, cache):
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
    digest = PUBLISHER_HASHES.get(name) or fetch(
        version, "blender-" + version + ".sha256", archive=name
    )
    if not file.exists() or checksum(file) != digest:
        fetch(version, name, file, digest)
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
