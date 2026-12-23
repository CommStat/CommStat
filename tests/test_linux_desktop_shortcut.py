"""Regression-test generated desktop shortcuts without installing CommStat or using sudo."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATH_CASES = (
    "CommStat", "My CommStat Folder", "CommStat's folder", "CommStat ü",
    "CommStat $test", "CommStat %f", "CommStat %", 'CommStat "test"',
    "CommStat \\ test", "CommStat `test`", "CommStat = test",
    " leading trailing ", "tab\tpath", "new\nline", "trailing newline\n",
    "semi; & (pipe|) #", "colon:path", "carriage\rreturn",
    "literal\\n", "literal\\s", "literal\\t",
)


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux desktop entry test")
class LinuxDesktopShortcutTests(unittest.TestCase):
    def test_bash_syntax(self):
        subprocess.run(["bash", "-n", str(ROOT / "linuxinstall.sh")], check=True)

    def test_install_and_launch_matrix(self):
        for tool in ("gio", "desktop-file-validate", "bash"):
            self.assertIsNotNone(shutil.which(tool), f"Required test tool: {tool}")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            stubbin = base / "stubbin"
            stubbin.mkdir()
            # The real installer runs, but all privileged commands are intercepted.
            # Validate the icon source rather than writing to /usr/share.
            sudo = stubbin / "sudo"
            sudo.write_text(
                '#!/bin/bash\nset -eu\n'
                'case "$1" in\n'
                '  apt) exit 0 ;;\n'
                '  cp) [[ "$2" == -- && -f "$3" && "$4" == /usr/share/pixmaps/radiation-32.png ]] ;;\n'
                '  *) exit 99 ;;\n'
                'esac\n', encoding="utf-8"
            )
            sudo.chmod(0o755)
            apt = stubbin / "apt"
            apt.write_text("#!/bin/bash\nexit 99\n", encoding="utf-8")
            apt.chmod(0o755)
            for index, name in enumerate(PATH_CASES):
                with self.subTest(path=name):
                    folder = base / name
                    folder.mkdir()
                    home = base / ("home-" + str(index))
                    home.mkdir()
                    for filename in ("linuxinstall.sh", "linuxlauncher.sh"):
                        shutil.copyfile(ROOT / filename, folder / filename)
                    (folder / "radiation-32.png").touch()
                    (folder / "install.py").write_text("pass\n", encoding="utf-8")
                    (folder / "commstat.py").write_text(
                        'import os, pathlib\n'
                        'marker = pathlib.Path(os.environ["HOME"], "launch-marker")\n'
                        'pending = marker.with_suffix(".tmp")\n'
                        'pending.write_text(os.getcwd(), encoding="utf-8")\n'
                        'pending.replace(marker)\n',
                        encoding="utf-8",
                    )
                    env = dict(os.environ, HOME=str(home),
                               PATH=str(stubbin) + os.pathsep + os.environ["PATH"],
                               CDPATH=str(base))
                    # Alternate absolute and relative invocation of the installer.
                    script = str(folder / "linuxinstall.sh") if index % 2 else "./linuxinstall.sh"
                    subprocess.run(["bash", script], cwd=folder, env=env,
                                   check=True, capture_output=True, timeout=20)
                    entry = home / "Desktop" / "CommStat.desktop"
                    self.assertTrue(os.access(entry, os.X_OK))
                    result = subprocess.run(["desktop-file-validate", str(entry)],
                                            check=True, capture_output=True, timeout=10)
                    self.assertEqual(result.stdout + result.stderr, b"")
                    self.assertIn("Icon=/usr/share/pixmaps/radiation-32.png",
                                  entry.read_text(encoding="utf-8"))
                    # Launch outside the installation directory to prove Path is used.
                    subprocess.run(["gio", "launch", str(entry)], cwd=base, env=env,
                                   check=True, capture_output=True, timeout=10)
                    marker = home / "launch-marker"
                    deadline = time.monotonic() + 5
                    while not marker.exists() and time.monotonic() < deadline:
                        time.sleep(0.05)
                    self.assertTrue(marker.exists(), "Launcher did not start")
                    self.assertEqual(marker.read_bytes().decode("utf-8"), str(folder))


if __name__ == "__main__":
    unittest.main()
