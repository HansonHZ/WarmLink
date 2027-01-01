"""Linux/Windows portability tests: fonts, XDG paths and desktop opening."""

from __future__ import annotations

import os
import shutil
import sys
import unittest
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from warmlink.core import platform_support
from warmlink.core.config import Config, app_data_dir
from warmlink.ui import theme
from warmlink.ui.theme import select_mono_family, select_ui_family


class FontSelectionTests(unittest.TestCase):
    def test_prefers_installed_cjk_font(self) -> None:
        available = {"Segoe UI", "Noto Sans CJK SC", "Microsoft YaHei UI"}
        self.assertEqual(
            select_ui_family(available, lambda family: family == "Noto Sans CJK SC"),
            "Noto Sans CJK SC",
        )

    def test_falls_back_when_only_latin_fonts_exist(self) -> None:
        available = {"DejaVu Sans", "Liberation Sans"}
        self.assertEqual(select_ui_family(available, lambda _family: False), "DejaVu Sans")

    def test_linux_monospace_candidates(self) -> None:
        self.assertEqual(select_mono_family({"Ubuntu Mono", "DejaVu Sans Mono"}), "Ubuntu Mono")
        self.assertEqual(select_mono_family({"DejaVu Sans Mono"}), "DejaVu Sans Mono")

    def test_linux_resolution_uses_fontconfig_not_qt_database(self) -> None:
        def fake_fontconfig(lang=None):
            if lang is None:
                return {"Noto Sans CJK SC", "DejaVu Sans", "Ubuntu Mono"}
            if lang == "zh":
                return {"Noto Sans CJK SC"}
            return set()

        with (
            patch.object(theme, "is_linux", return_value=True),
            patch.object(theme, "fontconfig_families", side_effect=fake_fontconfig),
            patch.object(theme, "QFontDatabase") as database,
        ):
            ui_family, mono_family = theme.resolve_font_families()
        self.assertEqual(ui_family, "Noto Sans CJK SC")
        self.assertEqual(mono_family, "Ubuntu Mono")
        database.assert_not_called()


class FontconfigTests(unittest.TestCase):
    def test_fontconfig_output_is_parsed_and_language_filtered(self) -> None:
        completed = MagicMock(
            returncode=0,
            stdout="Noto Sans CJK SC,Noto Sans CJK SC Light\nDejaVu Sans\n",
        )
        with (
            patch.object(platform_support, "is_linux", return_value=True),
            patch.object(
                platform_support.shutil, "which", return_value="/usr/bin/fc-list"
            ),
            patch.object(
                platform_support.subprocess, "run", return_value=completed
            ) as run,
        ):
            families = platform_support.fontconfig_families("zh")
        self.assertEqual(
            families,
            {"Noto Sans CJK SC", "Noto Sans CJK SC Light", "DejaVu Sans"},
        )
        command = run.call_args.args[0]
        self.assertEqual(command[0], "/usr/bin/fc-list")
        self.assertIn(":lang=zh", command)
        self.assertIn("--format=%{family}\\n", command)

    def test_missing_fc_list_returns_none(self) -> None:
        with (
            patch.object(platform_support, "is_linux", return_value=True),
            patch.object(platform_support.shutil, "which", return_value=None),
        ):
            self.assertIsNone(platform_support.fontconfig_families())


class PathTests(unittest.TestCase):
    def setUp(self) -> None:
        base = ROOT / ".tmp" / "platform-tests"
        base.mkdir(parents=True, exist_ok=True)
        self.root = base / uuid.uuid4().hex
        self.root.mkdir()
        self.home = self.root / "home"
        self.home.mkdir()

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_linux_xdg_config_home(self) -> None:
        xdg = self.root / "xdg-config"
        with (
            patch.object(platform_support.sys, "platform", "linux"),
            patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg)}, clear=False),
        ):
            self.assertEqual(platform_support.config_home(), xdg)

    def test_linux_app_data_uses_xdg_config_by_default(self) -> None:
        xdg = self.root / "xdg-config"
        with (
            patch.object(sys, "platform", "linux"),
            patch.object(Path, "home", return_value=self.home),
            patch.dict(
                os.environ,
                {"XDG_CONFIG_HOME": str(xdg), "WARMLINK_DATA_DIR": ""},
                clear=False,
            ),
        ):
            self.assertEqual(app_data_dir(), xdg / "WarmLink")
        self.assertTrue((xdg / "WarmLink").is_dir())

    def test_linux_download_folder_from_xdg_user_dirs(self) -> None:
        xdg = self.root / "xdg-config"
        download = self.home / "下载"
        download.mkdir()
        xdg.mkdir()
        (xdg / "user-dirs.dirs").write_text(
            'XDG_DOWNLOAD_DIR="$HOME/下载"\n', encoding="utf-8"
        )
        with (
            patch.object(sys, "platform", "linux"),
            patch.object(Path, "home", return_value=self.home),
            patch.dict(os.environ, {"XDG_CONFIG_HOME": str(xdg)}, clear=False),
        ):
            self.assertEqual(platform_support.xdg_download_dir(), download)

    def test_windows_keeps_appdata_location(self) -> None:
        appdata = self.root / "AppData" / "Roaming"
        with (
            patch.object(sys, "platform", "win32"),
            patch.dict(os.environ, {"APPDATA": str(appdata)}, clear=False),
        ):
            self.assertEqual(platform_support.config_home(), appdata)

    def test_windows_receive_path_is_replaced_on_linux(self) -> None:
        config_file = self.root / "config.json"
        config_file.write_text(
            '{"receive_dir": "C:\\\\Users\\\\demo\\\\Downloads\\\\WarmLink"}',
            encoding="utf-8",
        )
        fallback = self.root / "downloads" / "WarmLink"
        with (
            patch("warmlink.core.config.is_linux", return_value=True),
            patch("warmlink.core.config.default_download_dir", return_value=fallback),
        ):
            config = Config(config_file)
        self.assertEqual(config.get("receive_dir"), str(fallback))


class OpenPathTests(unittest.TestCase):
    def setUp(self) -> None:
        base = ROOT / ".tmp" / "platform-tests"
        base.mkdir(parents=True, exist_ok=True)
        self.root = base / uuid.uuid4().hex
        self.root.mkdir()
        self.target = self.root / "demo.txt"
        self.target.write_text("demo", encoding="utf-8")

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_linux_falls_back_to_xdg_open(self) -> None:
        with (
            patch.object(platform_support, "is_linux", return_value=True),
            patch.object(platform_support, "is_windows", return_value=False),
            patch.object(platform_support, "is_macos", return_value=False),
            patch.object(platform_support.shutil, "which", return_value="/usr/bin/xdg-open"),
            patch.object(platform_support.subprocess, "Popen") as popen,
        ):
            self.assertTrue(platform_support.open_external_path(self.target))
        self.assertEqual(popen.call_args.args[0], ["/usr/bin/xdg-open", str(self.target)])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])

    def test_missing_path_returns_false(self) -> None:
        self.assertFalse(platform_support.open_external_path(self.root / "missing.txt"))

    def test_ui_open_path_uses_os_fallback_when_qt_fails(self) -> None:
        from warmlink.ui import desktop

        with (
            patch.object(desktop.QDesktopServices, "openUrl", return_value=False),
            patch.object(desktop, "open_external_path", return_value=True) as fallback,
        ):
            self.assertTrue(desktop.open_path(self.target))
        fallback.assert_called_once()


if __name__ == "__main__":
    unittest.main()
