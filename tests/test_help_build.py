"""Build-time regression checks; lxml is a development-only dependency."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
HAS_LXML = importlib.util.find_spec("lxml") is not None


@unittest.skipUnless(HAS_LXML, "Run build checks with the documented lxml development dependency")
class HelpBuildTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("build_help_topics", ROOT / "tools/build_help_topics.py")
        self.builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.builder)

    def test_windows_and_unix_checkouts_generate_identical_utf8_bundle(self):
        source = self.builder.SOURCE.read_bytes()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "manual.html"
            with patch.object(self.builder, "SOURCE", path):
                path.write_bytes(source.replace(b"\r\n", b"\n"))
                unix = self.builder.build()
                path.write_bytes(source.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
                windows = self.builder.build()
            self.assertEqual(unix, windows)
            self.assertNotIn("David Kane", windows)
            self.assertNotIn("Claude", windows)
            self.assertIn("General Public License v3.0", windows)

    def test_source_and_manifest_reads_do_not_depend_on_platform_encoding(self):
        original = Path.read_text

        def explicit_encoding(path, *args, **kwargs):
            self.assertEqual(kwargs.get("encoding"), "utf-8")
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", explicit_encoding):
            self.builder.build()


if __name__ == "__main__":
    unittest.main()
