"""Local and CI checks for reference selection. No network or FFmpeg required."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import ffmpeg_reference as ref


class ReferenceTests(unittest.TestCase):
    def test_archive_must_match_before_extraction(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ref, "PREFIX", Path(tmp) / "ref"):
            def fetch(cmd, **kwargs):
                self.assertEqual(cmd[-1], ref.SOURCE)
                self.assertIn(f"ffmpeg-{ref.VERSION}.tar.xz", cmd[-1])
                Path(cmd[cmd.index("-o") + 1]).write_bytes(b"wrong archive")

            with patch.object(subprocess, "run", side_effect=fetch) as command:
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    ref.build(1)
                command.assert_called_once()
            self.assertFalse(ref.PREFIX.exists())

    def test_check_never_fetches_or_upgrades(self):
        with patch.object(shutil, "which", return_value=None), patch.object(subprocess, "run") as command:
            with self.assertRaisesRegex(SystemExit, "missing"):
                ref.pair()
            command.assert_not_called()

    def test_wrong_tool_old_new_and_nightly_are_refused(self):
        for banner in ["", "ffprobe version " + ref.VERSION, "ffmpeg version 6.1.1",
                       "ffmpeg version 99.1", "ffmpeg version " + ref.VERSION + "-git"]:
            with self.subTest(banner=banner), patch.object(subprocess, "check_output", return_value=banner):
                with self.assertRaisesRegex(ValueError, "expected ffmpeg"):
                    ref.verify("ffmpeg", sys.executable)

    def test_mixed_versions_are_rejected_before_creating_a_report(self):
        root = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as temp:
            report = Path(temp) / "result"
            with patch.object(subprocess, "check_output",
                              side_effect=[f"ffmpeg version {ref.VERSION} Copyright", "ffprobe version 6.1.1"]):
                import everyday_report
                args = [str(root / "everyday_report.py"), sys.executable, temp, str(report),
                        "--ffmpeg", sys.executable, "--ffprobe", sys.executable]
                with patch.object(sys, "argv", args), self.assertRaisesRegex(SystemExit, "expected ffprobe"):
                    everyday_report.main()
            self.assertFalse(report.exists())

    @unittest.skipUnless(os.name == "posix", "uses executable shell fixtures")
    def test_subprocesses_and_environment_use_the_same_tools(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(ref, "PREFIX", Path(temp) / "local"):
            folder = ref.PREFIX / "bin"
            folder.mkdir(parents=True)
            for name in ref.TOOLS:
                exe = folder / name
                exe.write_text(f"#!/bin/sh\necho '{name} version {ref.VERSION}'\n")
                exe.chmod(0o755)
            with patch.dict(os.environ, {"PATH": "", "FFMPEG": "", "FFPROBE": ""}), \
                    patch.object(sys, "argv", ["ffmpeg_reference.py", "run", "test", "--option"]), \
                    patch.object(os, "execvpe") as execute:
                ref.main()
            program, args, env = execute.call_args.args
            self.assertEqual((program, args), ("test", ["test", "--option"]))
            for name in ref.TOOLS:
                self.assertEqual(env[name.upper()], str(folder / name))
                self.assertEqual(shutil.which(name, path=env["PATH"]), env[name.upper()])


if __name__ == "__main__":
    unittest.main()
