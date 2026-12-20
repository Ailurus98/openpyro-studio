"""Run with BLENDER_EXE pointing at a Blender 4.5 executable."""

import asyncio
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parents[1]


def click_track(path):
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, 11025, 0, "NONE", ""))
        for i in range(8 * 11025):
            t = i / 11025 % 0.5
            w.writeframesraw(
                struct.pack(
                    "<h",
                    round(16000 * math.exp(-45 * t) * math.sin(2 * math.pi * 210 * t)),
                )
            )


@unittest.skipUnless(
    os.environ.get("BLENDER_EXE"), "Set BLENDER_EXE for real Blender integration"
)
class ProtocolTests(unittest.TestCase):
    def test_live_studio(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            click_track(folder / "Pulse.wav")
            env = dict(
                os.environ,
                OPENPYRO_EXCHANGE=tmp,
                BLENDER_USER_RESOURCES=str(folder / "user"),
            )
            with (folder / "blender.log").open("w") as log:
                with subprocess.Popen(
                    [
                        os.environ["BLENDER_EXE"],
                        "-b",
                        "--factory-startup",
                        "--python-exit-code",
                        "1",
                        "--python",
                        str(ROOT / "tests/host.py"),
                    ],
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                ) as proc:
                    try:
                        for _ in range(300):
                            if (folder / "session.txt").exists():
                                break
                            if proc.poll() is not None:
                                self.fail(
                                    (folder / "blender.log").read_text(errors="replace")
                                )
                            time.sleep(0.1)
                        session = (folder / "session.txt").read_text()
                        asyncio.run(self.exercise(session))
                    finally:
                        (folder / "finished").touch()
                        try:
                            proc.wait(timeout=15)
                        except subprocess.TimeoutExpired:
                            proc.kill()

    async def exercise(self, folder):
        args = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server.server"],
            cwd=ROOT,
            env={"OPENPYRO_SESSION": folder, "PYTHONIOENCODING": "utf8"},
        )
        async with Client(args) as s:
            self.assertGreaterEqual(len((await s.list_tools()).tools), 20)
            self.assertEqual(len((await s.list_resources()).resources), 8)
            self.assertEqual(len((await s.list_prompts()).prompts), 3)

            async def invoke(tool_name, **kwargs):
                res = await s.call_tool(tool_name, kwargs)
                self.assertFalse(res.is_error, res.content)
                return res.structured_content or json.loads(res.content[0].text)

            await invoke("create_project", name="Protocol rehearsal")
            env = await invoke(
                "configure_environment",
                environment="Night",
                view_mode="Photographic",
                ember_density=0.68,
                irregularity=0.94,
                turbulence=0.88,
                afterglow=5,
                iso=250,
                highlight_color=0.72,
            )
            self.assertEqual(env["view_mode"], "Photographic")
            self.assertEqual(env["iso"], 250)
            self.assertEqual(env["ember_density"], 0.68)
            view = await invoke("configure_camera", camera="Stage View")
            self.assertEqual(view["camera"], "Stage View")
            p = await invoke("add_visual_effect", kind="Ring", start=12, track=2)
            uid = p["cues"][0]["id"]
            p = await invoke(
                "modify_visual_effect",
                cue_id=uid,
                changes={"kind": "Willow", "start": 20},
            )
            self.assertEqual(p["cues"][0]["kind"], "Willow")
            invalid = await s.call_tool(
                "add_visual_effect", {"kind": "Palm", "start": 21, "track": 2}
            )
            self.assertTrue(invalid.is_error)
            blocked = await s.call_tool(
                "remove_visual_effect", {"cue_id": uid, "confirm": True}
            )
            self.assertTrue(blocked.is_error)
            self.assertEqual((await invoke("inspect_timeline"))["cues"], p["cues"])
            self.assertEqual((await invoke("validate_project"))["cue_count"], 1)
            await invoke("import_audio", filename="Pulse.wav")
            p = await invoke("analyze_music")
            self.assertTrue(110 <= p["analysis"]["bpm"] <= 130, p["analysis"])
            p = await invoke("generate_virtual_choreography", every=4)
            self.assertGreater(len(p["cues"]), 1)
            sheet = Path((await invoke("export_cue_sheet"))["path"]).read_text("utf8")
            self.assertEqual(sheet.count('class="cue"'), len(p["cues"]))
            self.assertIn("Beat 1", sheet)
            archive = Path((await invoke("save_project"))["path"])
            restored = await invoke("load_project", filename=archive.name)
            self.assertEqual(restored["cues"], p["cues"])
            self.assertEqual(restored["camera"], "Stage View")
            for prop in (
                "view_mode",
                "iso",
                "ember_density",
                "irregularity",
                "afterglow",
                "highlight_color",
            ):
                self.assertEqual(restored[prop], env[prop])
            self.assertIn(
                "Protocol rehearsal",
                (await s.read_resource("openpyro://studio/project")).contents[0].text,
            )
