"""Tests for the Linux service and the sound player choice. They run anywhere: no command is really started."""

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pixoocat import __main__ as cli
from pixoocat import sound, systemd


class Players(unittest.TestCase):
    def pick(self, path, *installed):
        with mock.patch.object(sound.shutil, "which", lambda name: name if name in installed else None):
            return sound.player_command(path)

    def test_mac(self):
        self.assertEqual(self.pick("a.mp3", "afplay", "ffplay"), ["afplay", "a.mp3"])

    def test_linux(self):
        self.assertEqual(self.pick("a.wav", "aplay", "paplay"), ["paplay", "a.wav"])
        self.assertEqual(self.pick("a.WAV", "aplay"), ["aplay", "-q", "a.WAV"])

    def test_aplay_never_gets_an_mp3(self):
        self.assertIsNone(self.pick("a.mp3", "aplay"))

    def test_no_player(self):
        self.assertIsNone(self.pick("a.wav"))


class Unit(unittest.TestCase):
    def test_special_characters_are_escaped(self):
        text = systemd.unit_text("/opt/my py/python3", "/home/a b/100%", "/home/a b/100%/x.log", ["--mock", '$a"'])
        self.assertIn('ExecStart="/opt/my py/python3" "-m" "pixoocat" "run" "--mock" "$$a\\""\n', text)
        self.assertIn("WorkingDirectory=/home/a b/100%%\n", text)
        self.assertIn("StandardOutput=append:/home/a b/100%%/x.log\n", text)


class Service(unittest.TestCase):
    """`pixoocat service ...` as if on Linux, with systemctl and loginctl replaced."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.unit = Path(folder.name) / "user" / systemd.NAME
        self.calls, self.failing, self.linger = [], None, "no"
        for target, name, value in ((systemd, "UNIT", self.unit), (systemd, "available", lambda: True),
                                    (systemd.subprocess, "run", self.fake_run)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def fake_run(self, command, **_):
        self.calls.append(" ".join(command))
        failed = self.failing is not None and self.failing in command
        return subprocess.CompletedProcess(command, int(failed), f"Linger={self.linger}\n", "no bus" if failed else "")

    def service(self, *args):
        out = io.StringIO()
        with mock.patch("sys.argv", ["pixoocat", "service", *args]), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def test_install(self):
        out = self.service("install")
        self.assertIn('"-m" "pixoocat" "run"\n', self.unit.read_text())
        self.assertEqual(self.calls[:3], ["systemctl --user daemon-reload", "systemctl --user enable pixoocat.service",
                                          "systemctl --user restart pixoocat.service"])
        self.assertIn("enable-linger", out)

    def test_no_linger_hint_when_it_is_on(self):
        self.linger = "yes"
        self.assertNotIn("enable-linger", self.service("install"))

    def test_failures_are_reported(self):
        self.failing = "enable"
        with self.assertRaisesRegex(SystemExit, "enable failed: no bus"):
            self.service("install")

    def test_uninstall_removes_the_unit(self):
        self.service("install")
        self.service("uninstall")
        self.assertFalse(self.unit.exists())
        self.assertIn("systemctl --user disable --now pixoocat.service", self.calls)

    def test_before_install(self):
        self.assertEqual(self.service("status"), "Not installed.\n")
        with self.assertRaisesRegex(SystemExit, "not installed"):
            self.service("restart")
        self.assertEqual(self.calls, [])

    def test_other_systems_get_a_clear_message(self):
        with mock.patch.object(systemd, "available", lambda: False), mock.patch.object(cli.sys, "platform", "win32"):
            with self.assertRaisesRegex(SystemExit, "needs macOS, or Linux"):
                self.service("install")


if __name__ == "__main__":
    unittest.main()
