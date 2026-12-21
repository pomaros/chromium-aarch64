# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
from pathlib import Path
import runpy
import unittest


PORT = Path(__file__).resolve().parents[1] / "ports/156"
media_args = runpy.run_path(PORT / "prepare.py")["media_args"]


class MediaProfile(unittest.TestCase):
    def test_only_decoder_settings_change(self):
        default = (PORT / "chrome.args.gn.in").read_text()
        profile = media_args(default)
        baseline = default.splitlines()
        baseline.remove("media_use_ffmpeg = false")
        extra = [
            "media_use_ffmpeg = true",
            "proprietary_codecs = true",
            'ffmpeg_branding = "Chrome"',
            "media_use_openh264 = false",
        ]
        lines = profile.splitlines()
        for setting in extra:
            self.assertEqual(lines.count(setting), 1)
            lines.remove(setting)
        self.assertEqual(lines, baseline)

    def test_unexpected_or_duplicate_setting_is_rejected(self):
        for config in ("", "media_use_ffmpeg = false\n" * 2):
            with self.assertRaises(SystemExit):
                media_args(config)
