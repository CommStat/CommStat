"""Checks for theme.py. Run from the CommStat folder:

    python3 -m unittest docs/theming/test_theme.py -v

Needs no display, no config.ini and no network.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import constants  # noqa: E402
import theme      # noqa: E402


def fresh():
    """Forget the decided mode so each test decides again."""
    theme._state["setting"] = None
    theme._state["mode"] = None
    theme._active.clear()
    theme._custom.clear()


class LightIsToday(unittest.TestCase):
    """The light theme must reproduce today's colors exactly."""

    def setUp(self):
        fresh()
        self.env = mock.patch.dict(os.environ, {theme.ENV_OVERRIDE: "light"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        fresh()

    def test_every_default_color_unchanged(self):
        active = theme.colors()
        for key, value in constants.DEFAULT_COLORS.items():
            self.assertEqual(active[key], value, key)

    def test_input_and_button_constants_unchanged(self):
        self.assertEqual(theme.color("input_foreground"), constants.COLOR_INPUT_TEXT)
        self.assertEqual(theme.color("input_border"), constants.COLOR_INPUT_BORDER)
        self.assertEqual(theme.color("input_disabled_background"), constants.COLOR_DISABLED_BG)
        self.assertEqual(theme.color("input_disabled_foreground"), constants.COLOR_DISABLED_TEXT)
        self.assertEqual(theme.color("button_red"), constants.COLOR_BTN_RED)
        self.assertEqual(theme.color("button_help"), constants.COLOR_BTN_HELP)

    def test_fixed_and_themed_do_not_overlap(self):
        self.assertFalse(set(theme.FIXED_COLORS) & set(theme.LIGHT_COLORS))

    def test_colors_returns_a_copy(self):
        theme.colors()["program_background"] = "#123456"
        self.assertEqual(theme.color("program_background"),
                         constants.DEFAULT_COLORS["program_background"])

    def test_unknown_name_gives_fallback(self):
        self.assertEqual(theme.color("no_such_color", "#ABCDEF"), "#ABCDEF")


class RecolorHtml(unittest.TestCase):

    HTML = ('<div style="color: #333333;"><h3 style="color:#555555;">Mode</h3>'
            '<span style="color:#CC0000">Note:</span>'
            '<td bgcolor="#28a745"><b style="color:#FFFFFF;">Green</b></td></div>')

    def tearDown(self):
        fresh()

    def test_light_returns_text_unchanged(self):
        fresh()
        with mock.patch.dict(os.environ, {theme.ENV_OVERRIDE: "light"}):
            self.assertIs(theme.recolor_html(self.HTML), self.HTML)

    def test_dark_swaps_only_help_colors_once(self):
        fresh()
        # a dark heading color equal to a light value must not be replaced again
        fake_dark = {"help_foreground": "#555555", "help_heading": "#A0A0A0",
                     "note_foreground": "#FF6B6B", "program_background": "#1E1E1E"}
        with mock.patch.dict(os.environ, {theme.ENV_OVERRIDE: "dark"}), \
                mock.patch.dict(theme.DARK_COLORS, fake_dark), \
                mock.patch.dict(theme._SETS, {"dark": fake_dark}):
            out = theme.recolor_html(self.HTML)
        self.assertIn('color: #555555;', out)          # was #333333
        self.assertIn('color:#A0A0A0;', out)           # was #555555, not chained
        self.assertIn('color:#FF6B6B', out)
        self.assertIn('bgcolor="#28a745"', out)         # status example untouched
        self.assertIn('color:#FFFFFF;', out)


class ChoosingTheMode(unittest.TestCase):

    def setUp(self):
        fresh()

    def tearDown(self):
        fresh()

    def _with_config(self, text):
        folder = tempfile.mkdtemp()
        (Path(folder) / constants.CONFIG_FILE).write_text(text)
        return mock.patch.object(theme, "_HERE", Path(folder))

    def _no_env(self):
        env = dict(os.environ)
        env.pop(theme.ENV_OVERRIDE, None)
        return mock.patch.dict(os.environ, env, clear=True)

    def test_default_is_light_without_config(self):
        with self._no_env(), mock.patch.object(theme, "_HERE", Path(tempfile.mkdtemp())):
            self.assertEqual(theme.setting(), "light")
            self.assertEqual(theme.mode(), "light")

    def test_reads_config_setting(self):
        with self._no_env(), self._with_config("[DIRECTEDCONFIG]\ntheme = Auto\n"):
            self.assertEqual(theme.setting(), "auto")

    def test_bad_config_value_gives_light(self):
        with self._no_env(), self._with_config("[DIRECTEDCONFIG]\ntheme = purple\n"):
            self.assertEqual(theme.setting(), "light")

    def test_damaged_config_gives_light(self):
        with self._no_env(), self._with_config("this is not an ini file [[["):
            self.assertEqual(theme.setting(), "light")

    def test_environment_wins_over_config(self):
        with mock.patch.dict(os.environ, {theme.ENV_OVERRIDE: "dark"}), \
                self._with_config("[DIRECTEDCONFIG]\ntheme = light\n"):
            self.assertEqual(theme.setting(), "dark")

    def test_light_setting_never_asks_the_os(self):
        with mock.patch.dict(os.environ, {theme.ENV_OVERRIDE: "light"}), \
                mock.patch.object(theme, "os_is_dark") as asked:
            theme.mode()
            asked.assert_not_called()

    def test_auto_follows_the_os(self):
        for os_dark, expected in ((False, "light"), (True, "dark")):
            fresh()
            with mock.patch.dict(os.environ, {theme.ENV_OVERRIDE: "auto"}), \
                    mock.patch.object(theme, "os_is_dark", return_value=os_dark), \
                    mock.patch.dict(theme.DARK_COLORS, {"program_background": "#1E1E1E"}):
                self.assertEqual(theme.mode(), expected)

    def test_every_light_name_has_a_dark_value(self):
        self.assertEqual(sorted(theme.LIGHT_COLORS), sorted(theme.DARK_COLORS))

    def test_dark_setting_gives_dark_colors(self):
        with mock.patch.dict(os.environ, {theme.ENV_OVERRIDE: "dark"}):
            self.assertEqual(theme.mode(), "dark")
            self.assertEqual(theme.color("program_background"), theme.DARK_COLORS["program_background"])
            for key in theme.FIXED_COLORS:      # meaning colors identical in dark
                self.assertEqual(theme.color(key), theme.FIXED_COLORS[key], key)

    def test_dark_values_are_valid_colors(self):
        import re
        ok = re.compile(r"^(#[0-9A-Fa-f]{6}|rgba\(\d+,\d+,\d+,[0-9.]+\))$")
        for key, value in theme.DARK_COLORS.items():
            self.assertRegex(value, ok, key)

    def test_fixed_colors_win_in_dark(self):
        fake_dark = {"program_background": "#1E1E1E", "condition_red": "#000000"}
        with mock.patch.dict(os.environ, {theme.ENV_OVERRIDE: "dark"}), \
                mock.patch.dict(theme.DARK_COLORS, fake_dark), \
                mock.patch.dict(theme._SETS, {"dark": fake_dark}):
            self.assertEqual(theme.color("program_background"), "#1E1E1E")
            self.assertEqual(theme.color("condition_red"),
                             constants.DEFAULT_COLORS["condition_red"])


class CustomColors(unittest.TestCase):
    """Settings > Theme > Custom colors..."""

    def setUp(self):
        fresh()
        self.folder = Path(tempfile.mkdtemp())
        self.here = mock.patch.object(theme, "_HERE", self.folder)
        self.here.start()
        env = dict(os.environ)
        env.pop(theme.ENV_OVERRIDE, None)
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.here.stop()
        fresh()

    def _config(self, text):
        (self.folder / constants.CONFIG_FILE).write_text(text)

    def test_picker_lists_every_themed_color_once_and_no_fixed_color(self):
        names = [n for _group, rows in theme.PICKER_GROUPS for n, _label in rows]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(sorted(names), sorted(theme.LIGHT_COLORS))
        self.assertFalse(set(names) & set(theme.FIXED_COLORS))

    def test_custom_on_light_with_one_change(self):
        self._config("[DIRECTEDCONFIG]\ntheme = custom\n"
                     "[THEMECOLORS]\nbase = light\nmenu_background = #112233\n")
        self.assertEqual(theme.mode(), "light")
        self.assertTrue(theme.is_custom())
        self.assertEqual(theme.color("menu_background"), "#112233")
        self.assertEqual(theme.color("data_background"), theme.LIGHT_COLORS["data_background"])

    def test_custom_on_dark(self):
        self._config("[DIRECTEDCONFIG]\ntheme = custom\n[THEMECOLORS]\nbase = dark\n")
        self.assertEqual(theme.mode(), "dark")
        self.assertEqual(theme.color("data_background"), theme.DARK_COLORS["data_background"])

    def test_custom_can_not_change_fixed_colors_or_take_bad_values(self):
        self._config("[DIRECTEDCONFIG]\ntheme = custom\n[THEMECOLORS]\nbase = light\n"
                     "condition_red = #000000\nmenu_background = purple\n"
                     "data_background = #12345\n")
        self.assertEqual(theme.color("condition_red"), constants.DEFAULT_COLORS["condition_red"])
        self.assertEqual(theme.color("menu_background"), theme.LIGHT_COLORS["menu_background"])
        self.assertEqual(theme.color("data_background"), theme.LIGHT_COLORS["data_background"])

    def test_custom_without_saved_colors_is_light(self):
        self._config("[DIRECTEDCONFIG]\ntheme = custom\n")
        self.assertEqual(theme.colors(), {**theme.LIGHT_COLORS, **theme.FIXED_COLORS})

    def test_custom_colors_ignored_unless_theme_is_custom(self):
        self._config("[DIRECTEDCONFIG]\ntheme = light\n"
                     "[THEMECOLORS]\nbase = light\nmenu_background = #112233\n")
        self.assertEqual(theme.color("menu_background"), theme.LIGHT_COLORS["menu_background"])

    def test_save_keeps_other_settings_and_writes_only_changes(self):
        self._config("[DIRECTEDCONFIG]\ntheme = light\ncallsign = W6MZT\n")
        chosen = theme.base_colors("dark")
        chosen["link"] = "#ABCDEF"
        chosen["filter_input_border"] = "rgba(10,20,30,0.5)"
        self.assertTrue(theme.save_custom("dark", chosen))
        cfg = __import__("config_utils").read_config(self.folder / constants.CONFIG_FILE)
        self.assertEqual(cfg.get("DIRECTEDCONFIG", "callsign"), "W6MZT")
        self.assertEqual(dict(cfg["THEMECOLORS"]),
                         {"base": "dark", "link": "#ABCDEF",
                          "filter_input_border": "rgba(10,20,30,0.5)"})
        self.assertEqual(theme.saved_custom(), ("dark", {"link": "#ABCDEF",
                         "filter_input_border": "rgba(10,20,30,0.5)"}))

    def test_valid_colors(self):
        for good in ("#00ff00", "#ABCDEF", "rgba(0,0,0,0.25)", "rgba(255, 255, 255, 1)"):
            self.assertTrue(theme.is_valid_color(good), good)
        for bad in ("", "red", "#abc", "#GGGGGG", "rgba(256,0,0,0.5)", "rgba(0,0,0,2)"):
            self.assertFalse(theme.is_valid_color(bad), bad)

    def test_contrast_and_warning(self):
        self.assertAlmostEqual(theme.contrast_ratio("#000000", "#FFFFFF"), 21.0, places=1)
        self.assertAlmostEqual(theme.contrast_ratio("#777777", "#777777"), 1.0)
        for base in ("light", "dark"):          # the built-in sets never warn
            self.assertEqual(theme.hard_to_read(theme.base_colors(base)), [], base)
        chosen = theme.base_colors("light")
        chosen["menu_foreground"] = chosen["menu_background"]
        self.assertEqual([p[:2] for p in theme.hard_to_read(chosen)],
                         [("menu_foreground", "menu_background")])

    def test_help_pages_recolored_only_when_their_colors_change(self):
        html = '<span style="color:#CC0000">Note:</span>'
        self._config("[DIRECTEDCONFIG]\ntheme = custom\n"
                     "[THEMECOLORS]\nbase = light\nmenu_background = #112233\n")
        self.assertIs(theme.recolor_html(html), html)
        fresh()
        self._config("[DIRECTEDCONFIG]\ntheme = custom\n"
                     "[THEMECOLORS]\nbase = light\nnote_foreground = #0000FF\n")
        self.assertEqual(theme.recolor_html(html), '<span style="color:#0000FF">Note:</span>')


class Detection(unittest.TestCase):

    def setUp(self):
        # an empty home folder and a plain desktop, so this computer's own
        # settings files and desktop don't leak into the answers
        self.home = Path(tempfile.mkdtemp())
        self.patches = [mock.patch.object(theme, "_home", return_value=self.home),
                        mock.patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "X-Cinnamon"})]
        for patch in self.patches:
            patch.start()
        os.environ.pop("GTK_THEME", None)

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()

    def _file(self, relative, text):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def test_raspberry_pi_x11_pixnoir(self):
        self._file(".config/lxsession/LXDE-pi/desktop.conf",
                   "[GTK]\nsNet/ThemeName=x\nsGtk/ThemeName=PiXnoir\n")
        os.environ["XDG_CURRENT_DESKTOP"] = "LXDE-pi"
        with mock.patch.object(theme, "_run", return_value="Adwaita"):   # unused gsettings default
            self.assertTrue(theme._linux_is_dark())
        self._file(".config/lxsession/LXDE-pi/desktop.conf", "sGtk/ThemeName=PiXflat\n")
        with mock.patch.object(theme, "_run", return_value="Adwaita-dark"):
            self.assertFalse(theme._linux_is_dark())

    def test_xfce_theme_name_wins_over_gsettings(self):
        os.environ["XDG_CURRENT_DESKTOP"] = "XFCE"
        def run(cmd):
            return "Greybird-dark" if cmd[0] == "xfconf-query" else "Adwaita"
        with mock.patch.object(theme, "_run", side_effect=run):
            self.assertTrue(theme._linux_is_dark())

    def test_gtk3_settings_file_when_nothing_else_answers(self):
        self._file(".config/gtk-3.0/settings.ini",
                   "[Settings]\ngtk-theme-name=Arc\ngtk-application-prefer-dark-theme=1\n")
        with mock.patch.object(theme, "_run", return_value=None):
            self.assertTrue(theme._linux_is_dark())
        self._file(".config/gtk-3.0/settings.ini", "[Settings]\ngtk-theme-name=Arc\n")
        with mock.patch.object(theme, "_run", return_value=None):
            self.assertFalse(theme._linux_is_dark())

    def test_gtk_theme_variable_comes_first(self):
        with mock.patch.dict(os.environ, {"GTK_THEME": "Adwaita:dark"}), \
                mock.patch.object(theme, "_run", return_value="prefer-light"):
            self.assertTrue(theme._linux_is_dark())

    def test_kde(self):
        self._file(".config/kdeglobals", "[General]\nColorScheme=BreezeDark\n")
        os.environ["XDG_CURRENT_DESKTOP"] = "KDE"
        with mock.patch.object(theme, "_run", return_value="Adwaita"):
            self.assertTrue(theme._linux_is_dark())

    def test_name_hints(self):
        for name in ("Mint-Y-Dark-Aqua", "Midnight-Night", "PiXnoir", "Adwaita-dark", "Yaru-black"):
            self.assertTrue(theme._name_looks_dark(name), name)
        for name in ("Mint-Y-Aqua", "Adwaita", "PiXflat", "", None):
            self.assertFalse(theme._name_looks_dark(name), name)

    def test_linux_prefer_dark(self):
        with mock.patch.object(theme, "_run", return_value="prefer-dark"):
            self.assertTrue(theme._linux_is_dark())

    def test_linux_cinnamon_theme_name(self):
        answers = {
            ("org.gnome.desktop.interface", "color-scheme"): "default",
            ("org.cinnamon.desktop.interface", "gtk-theme"): "Mint-Y-Dark",
        }
        with mock.patch.object(theme, "_run", side_effect=lambda cmd: answers.get((cmd[2], cmd[3]))):
            self.assertTrue(theme._linux_is_dark())

    def test_linux_light_theme(self):
        answers = {
            ("org.gnome.desktop.interface", "color-scheme"): "default",
            ("org.cinnamon.desktop.interface", "gtk-theme"): "Mint-Y-Aqua",
        }
        with mock.patch.object(theme, "_run", side_effect=lambda cmd: answers.get((cmd[2], cmd[3]))):
            self.assertFalse(theme._linux_is_dark())

    def test_linux_nothing_answers(self):
        with mock.patch.object(theme, "_run", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(theme._linux_is_dark())

    def test_macos(self):
        with mock.patch.object(theme, "_run", return_value="Dark"):
            self.assertTrue(theme._macos_is_dark())
        with mock.patch.object(theme, "_run", return_value=None):   # light: key not set
            self.assertFalse(theme._macos_is_dark())

    def test_windows_registry(self):
        for value, expected in ((0, True), (1, False)):
            fake = mock.MagicMock()
            fake.QueryValueEx.return_value = (value, 4)
            with mock.patch.dict(sys.modules, {"winreg": fake}):
                self.assertEqual(theme._windows_is_dark(), expected)

    def test_windows_registry_missing(self):
        fake = mock.MagicMock()
        fake.OpenKey.side_effect = OSError("no key")
        with mock.patch.dict(sys.modules, {"winreg": fake}):
            self.assertIsNone(theme._windows_is_dark())

    def test_os_is_dark_never_raises(self):
        with mock.patch.object(theme, "_linux_is_dark", side_effect=RuntimeError("boom")), \
                mock.patch.object(theme, "_macos_is_dark", side_effect=RuntimeError("boom")), \
                mock.patch.object(theme, "_windows_is_dark", side_effect=RuntimeError("boom")):
            self.assertFalse(theme.os_is_dark())

    def test_run_handles_missing_program(self):
        self.assertIsNone(theme._run(["no-such-program-commstat-test"]))


class WindowsTitleBars(unittest.TestCase):

    def tearDown(self):
        fresh()

    def test_dark_title_bar_only_for_dark_windows(self):
        for mode_, expected in (("light", False), ("dark", True)):
            fresh()
            with mock.patch.dict(os.environ, {theme.ENV_OVERRIDE: mode_}):
                self.assertEqual(theme.wants_dark_title_bar(), expected, mode_)

    def test_asks_windows_and_falls_back_to_older_attribute(self):
        import ctypes
        calls = []
        def dwm(hwnd, attribute, value, size):
            calls.append(attribute.value)
            return 0 if attribute.value == 19 else -2147024809   # 20 refused: older Windows 10
        fake = mock.MagicMock()
        fake.dwmapi.DwmSetWindowAttribute.side_effect = dwm
        with mock.patch.object(ctypes, "windll", fake, create=True):
            self.assertTrue(theme._set_windows_title_bar_dark(1234))
        self.assertEqual(calls, [20, 19])

    def test_never_raises(self):
        import ctypes
        fake = mock.MagicMock()
        fake.dwmapi.DwmSetWindowAttribute.side_effect = OSError("no dwmapi")
        with mock.patch.object(ctypes, "windll", fake, create=True):
            self.assertFalse(theme._set_windows_title_bar_dark(1234))


class OlderPythonSafe(unittest.TestCase):
    """CommStat must start on the Python versions older Pis and PCs still have.

    Before Python 3.12, a string inside an f-string's {...} may not reuse the
    f-string's own quote character: f"{_c("x")}" is a SyntaxError there, while
    f"{_c('x')}" works everywhere. Python 3.12's tokenizer shows those inner
    strings, so this test finds them in every CommStat file."""

    @unittest.skipIf(sys.version_info < (3, 12), "needs the Python 3.12 tokenizer")
    def test_no_same_quote_inside_fstrings(self):
        import io
        import tokenize
        root = Path(__file__).resolve().parents[2]
        problems = []
        for path in sorted(root.glob("*.py")):
            stack = []   # quote character of each open f-string
            tokens = tokenize.generate_tokens(io.StringIO(path.read_text()).readline)
            for tok in tokens:
                if tok.type == tokenize.FSTRING_START:
                    quote = tok.string.lstrip("rRfFbBuU")[:3]
                    quote = quote if quote in ('"""', "'''") else quote[0]
                    if stack and quote[0] == stack[-1][0]:
                        problems.append(f"{path.name}:{tok.start[0]}")
                    stack.append(quote)
                elif tok.type == tokenize.FSTRING_END:
                    stack.pop()
                elif tok.type == tokenize.STRING and stack:
                    body = tok.string.lstrip("rRbBuU")
                    if body[:1] == stack[-1][0] and len(stack[-1]) == 1:
                        problems.append(f"{path.name}:{tok.start[0]}")
        self.assertEqual(problems, [], "f-strings that only work on Python 3.12+")


if __name__ == "__main__":
    unittest.main()
