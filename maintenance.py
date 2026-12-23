# Copyright (c) 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
"""
maintenance.py - Maintenance Dialog

Lets support staff enter a short code given to a user who needs special
attention. The code is sent to the commsrvr maintenance endpoint, which
replies with "0" (invalid code) and otherwise one of two payload shapes:
  - One or more `;`-separated SQL statements, run against the local database
    (the original behavior — a manually-triggered variant of the same
    trusted server-push channel the heartbeat's db_update uses; see
    little_gucci.py:_handle_db_update).
  - A `CONFIG::key=value;key2=value2` payload, applied to the running
    ConfigManager (and persisted to config.ini) via `config.set_<key>()` —
    used to deliver values that shouldn't be hardcoded/committed in the repo,
    e.g. the CARTO map tile API key. Only keys with an existing `set_<key>`
    method on ConfigManager are ever applied; anything else is silently
    ignored, so the server can't push arbitrary config.
  - A `MODULE::url1;url2;...` payload: each URL is an https file on the CommStat server. All of
    them are downloaded, then staged into updates/update.zip — the same file a
    heartbeat program_update drops — so commstat.py installs them on the next
    launch, and the user is asked to close CommStat just like a program update.
    Each file lands in the install folder under its URL's file name. Nothing is
    staged unless every download succeeds.

The dialog lists no codes: the current list lives on the CommStat website.
"""

import os
import posixpath
import re
import sqlite3
import urllib.parse
import urllib.request
import zipfile

from help_center import bind_context_help, make_context_help_button
from PyQt5.QtCore import Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt5.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel

import theme
from constants import DEFAULT_COLORS, COLOR_BTN_GREEN, COLOR_BTN_CLOSE, COLOR_LINK, COMMSRVR_URL
from db_utils import db_connect
from ui_helpers import (
    apply_standard_dialog_chrome, make_button, make_input, make_title_strip, connect_single,
    show_help_dialog, open_external_url, UpperCaseLineEdit,
)
from ssl_utils import create_verified_ssl_context

# ── Constants ──────────────────────────────────────────────────────────────────

_PANEL_BG = DEFAULT_COLORS.get("module_background", "#DDDDDD")
_PANEL_FG = DEFAULT_COLORS.get("module_foreground", "#000000")

_MAINTENANCE_URL = COMMSRVR_URL + "/maintenance-808585.php"
_RFI_ENABLE_CODE = "RFI911"   # handled locally, never sent to the server

_WIN_W = 560
_WIN_H = 295
_WEBSITE_URL = "https://commstat.app/maintenance.php"

# Module updates (MODULE:: payload) — staged where commstat.py looks on launch.
_INSTALL_DIR = os.path.dirname(os.path.abspath(__file__))
_UPDATES_DIR = os.path.join(_INSTALL_DIR, "updates")
_UPDATE_ZIP = os.path.join(_UPDATES_DIR, "update.zip")
_MODULE_HOST = urllib.parse.urlsplit(COMMSRVR_URL).hostname
_SAFE_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# User data a module update must never replace (mirrors commstat.PROTECTED_FILES).
_PROTECTED_FILES = {"traffic.db3", "config.ini"}


def _module_file_name(url: str) -> str:
    """Install-folder file name for a module URL; raises ValueError if the URL is
    not an https file on the CommStat server or would replace user data."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.hostname != _MODULE_HOST:
        raise ValueError(f"refusing file from outside the CommStat server: {url}")
    name = posixpath.basename(urllib.parse.unquote(parts.path))
    if not _SAFE_FILENAME.match(name):
        raise ValueError(f"bad file name in {url}")
    lowered = name.lower()
    if lowered in _PROTECTED_FILES or lowered.startswith("traffic.db3-"):
        raise ValueError(f"{name} is user data and is never replaced")
    return name


def _stage_module_update(urls: list) -> list:
    """Download every URL, then stage them all into updates/update.zip.

    Runs on the worker thread. All downloads must succeed before anything is
    written, so a failure leaves no half-staged update. If a program update is
    already waiting in update.zip, its files are kept (the module files replace
    any of the same name) so this doesn't throw away a pending build.
    Returns the staged file names.
    """
    files = {}
    for url in urls:
        name = _module_file_name(url)
        with urllib.request.urlopen(url, timeout=30, context=create_verified_ssl_context()) as resp:
            data = resp.read()
        if not data:
            raise ValueError(f"{name} downloaded empty")
        files[name] = data

    os.makedirs(_UPDATES_DIR, exist_ok=True)
    tmp_zip = _UPDATE_ZIP + ".tmp"
    try:
        with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as out:
            if os.path.exists(_UPDATE_ZIP):
                try:
                    with zipfile.ZipFile(_UPDATE_ZIP) as pending:
                        for info in pending.infolist():
                            if info.filename not in files:
                                out.writestr(info, pending.read(info))
                except zipfile.BadZipFile:
                    pass  # unreadable leftover — commstat.py would reject it anyway
            for name, data in files.items():
                out.writestr(name, data)
        os.replace(tmp_zip, _UPDATE_ZIP)
    finally:
        if os.path.exists(tmp_zip):
            os.remove(tmp_zip)
    return list(files)


class _MaintenanceWorker(QThread):
    """Sends the code to the maintenance endpoint and applies whatever it returns.

    config_updates is always emitted (empty dict on the SQL path) so the
    slot only ever has one place to look for config values to apply — see
    MaintenanceDialog._on_worker_result.
    """
    # (status, message, config_updates) — status in {"success","invalid","error","module_update"};
    # for "module_update" the message is the comma-separated staged file names.
    result_ready = pyqtSignal(str, str, dict)

    def __init__(self, code: str, callsign: str = ""):
        super().__init__()
        self.code = code
        self.callsign = callsign

    def run(self) -> None:
        import netguard
        if not netguard.guard("Maintenance code check"):
            self.result_ready.emit("error", "Off-Grid Mode is enabled — switch back to ONLINE to run this.", {})
            return

        try:
            url = _MAINTENANCE_URL + "?" + urllib.parse.urlencode(
                {"code": self.code, "cs": self.callsign}, quote_via=urllib.parse.quote)
            with urllib.request.urlopen(url, timeout=10, context=create_verified_ssl_context()) as resp:
                content = resp.read().decode("utf-8").strip()
        except Exception as e:
            self.result_ready.emit("error", f"Could not reach the server: {e}", {})
            return

        if content == "0" or not content:
            self.result_ready.emit("invalid", "Code is invalid.", {})
            return

        if content.startswith("MODULE::"):
            urls = [u.strip() for u in content[len("MODULE::"):].split(";") if u.strip()]
            if not urls:
                self.result_ready.emit("invalid", "Code is invalid.", {})
                return
            try:
                names = _stage_module_update(urls)
            except Exception as e:
                self.result_ready.emit("error", f"Module update failed: {e}", {})
                return
            self.result_ready.emit("module_update", ", ".join(names), {})
            return

        if content.startswith("CONFIG::"):
            pairs = [p.strip() for p in content[len("CONFIG::"):].split(";") if p.strip()]
            config_updates = dict(p.split("=", 1) for p in pairs if "=" in p)
            if not config_updates:
                self.result_ready.emit("invalid", "Code is invalid.", {})
                return
            self.result_ready.emit(
                "success",
                "The update was applied successfully.",
                config_updates,
            )
            return

        statements = [s.strip() for s in content.split(";") if s.strip()]
        if not statements:
            self.result_ready.emit("invalid", "Code is invalid.", {})
            return

        try:
            with db_connect() as conn:
                cursor = conn.cursor()
                for sql in statements:
                    cursor.execute(sql)
                conn.commit()
        except sqlite3.Error as e:
            self.result_ready.emit("error", f"Update failed: {e}", {})
            return

        self.result_ready.emit("success", "The update was applied successfully.", {})


class MaintenanceDialog(QDialog):
    """Small dialog: enter a code, click Run, apply whatever the server returns."""

    def __init__(self, parent=None, callsign: str = ""):
        super().__init__(parent)
        self._callsign = callsign
        apply_standard_dialog_chrome(self, "Maintenance", _WIN_W, _WIN_H)
        self.setStyleSheet(f"QDialog {{ background-color: {_PANEL_BG}; }}")

        self._worker = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(12)

        bind_context_help(self, "tools.maintenance")
        layout.addWidget(make_title_strip("Maintenance"))

        input_row = QHBoxLayout()
        input_row.setSpacing(8)
        lbl_code = QLabel("Code:")
        lbl_code.setStyleSheet(
            f"QLabel {{ font-family:Roboto; font-size:13px; font-weight:bold; color:{_PANEL_FG}; }}"
        )
        input_row.addWidget(lbl_code)

        self.code_edit = make_input(max_len=6, widget=UpperCaseLineEdit())
        self.code_edit.setFixedWidth(100)
        self.code_edit.returnPressed.connect(self._on_run)
        input_row.addWidget(self.code_edit)

        self.btn_run = make_button("Run", COLOR_BTN_GREEN, 80)
        connect_single(self.btn_run, self._on_run)
        input_row.addWidget(self.btn_run)

        # Status ("Checking…", "Enter a code.") sits beside Run, not on a row of its own.
        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet(
            f"QLabel {{ font-family:Roboto; font-size:13px; color:{_PANEL_FG}; }}"
        )
        input_row.addWidget(self.lbl_status)
        input_row.addStretch()
        layout.addLayout(input_row)

        link_color = theme.readable_on(COLOR_LINK, _PANEL_BG, theme.MIN_TEXT_CONTRAST)
        lbl_about = QLabel(
            "Maintenance codes allow you to perform maintenance operations,<br>"
            "refresh data, and apply updates to CommStat.<br><br>"
            "For a complete and up-to-date list of available maintenance codes,<br>"
            "including instructions and descriptions,<br>"
            "visit the "
            f"<a href='{_WEBSITE_URL}' style='color:{link_color};'>CommStat website</a>."
        )
        lbl_about.setTextFormat(Qt.RichText)
        lbl_about.setWordWrap(True)
        lbl_about.setAlignment(Qt.AlignCenter)
        lbl_about.setTextInteractionFlags(Qt.TextBrowserInteraction)
        lbl_about.linkActivated.connect(
            lambda url: open_external_url(self, QUrl(url), panel_bg=_PANEL_BG)
        )
        lbl_about.setStyleSheet(
            f"QLabel {{ font-family:Roboto; font-size:13px; color:{_PANEL_FG}; }}"
        )
        # Hold the wrapped text at the height it needs in this fixed-size dialog.
        lbl_about.ensurePolished()
        lbl_about.setMinimumHeight(lbl_about.heightForWidth(_WIN_W - 30))
        layout.addWidget(lbl_about)

        layout.addStretch()

        close_row = QHBoxLayout()
        self.btn_help = make_context_help_button(self, "tools.maintenance", "Maintenance")
        close_row.addWidget(self.btn_help)
        close_row.addStretch()
        btn_close = make_button("Close", COLOR_BTN_CLOSE, 80)
        btn_close.clicked.connect(self.close)
        close_row.addWidget(btn_close)
        layout.addLayout(close_row)

    def _on_run(self) -> None:
        code = self.code_edit.text().strip()
        if not code:
            self.lbl_status.setText("Enter a code.")
            return

        # Local-only code: turns on the RFI tools without contacting the server.
        if code.upper() == _RFI_ENABLE_CODE:
            self._enable_rfi_module()
            return

        self.code_edit.setEnabled(False)
        self.btn_run.setEnabled(False)
        self.lbl_status.setText("Checking…")

        self._worker = _MaintenanceWorker(code, self._callsign)
        self._worker.result_ready.connect(self._on_worker_result)
        self._worker.start()

    def _enable_rfi_module(self) -> None:
        """Set controls.RFIModule = 1 (handles the local RFI911 code)."""
        try:
            with db_connect() as conn:
                conn.execute("UPDATE controls SET RFIModule = 1 WHERE id = 1")
                conn.commit()
        except sqlite3.Error as e:
            show_help_dialog(self, "Maintenance", f"Update failed: {e}", width=360, height=220)
            return
        show_help_dialog(
            self, "Maintenance",
            "The RFI tools have been enabled.<br><br>"
            "<b>RFI Watch Floor</b> is now in the Tools menu.",
            width=360, height=220,
        )
        self.accept()

    def release(self) -> None:
        """Free this dialog after exec_() returns (call instead of deleteLater()).

        The worker thread belongs to the dialog, and destroying a QThread that is
        still running aborts the program. If a request is still in flight, the
        dialog stays alive (hidden) until the worker finishes, so the result can
        still be applied."""
        worker = self._worker
        if worker is not None and worker.isRunning():
            worker.finished.connect(self.deleteLater)
        else:
            self.deleteLater()

    def _prompt_module_restart(self, file_names: str) -> None:
        """Mirror of MainWindow._show_program_update_notification for a module update.

        Runs even if the user closed Maintenance while the download was in
        flight — the files are already staged, so they still need to hear about it.
        """
        from ui_helpers import confirm
        main_window = self.parent()
        visible = self.isVisible()
        if confirm(
            self if visible else main_window,
            "Module Updated",
            f"A CommStat module has been updated ({file_names}).\n\n"
            f"Please restart the application to finish installing the update.\n\n"
            f"Close CommStat now?",
            default_yes=True,
            on_top=True,
        ):
            if visible:
                self.accept()
            # Deferred so exec_() in MainWindow._on_maintenance unwinds first; close()
            # runs closeEvent() (saves state, disconnects), and commstat.py
            # installs updates/update.zip on the next launch.
            if main_window is not None:
                QTimer.singleShot(0, main_window.close)
        elif visible:
            self.accept()

    def _on_worker_result(self, status: str, message: str, config_updates: dict) -> None:
        self.code_edit.setEnabled(True)
        self.btn_run.setEnabled(True)
        self.lbl_status.setText("")

        if config_updates:
            config = getattr(self.parent(), "config", None)
            for key, value in config_updates.items():
                setter = getattr(config, f"set_{key}", None) if config else None
                if setter:
                    setter(value)

        if status == "module_update":
            self._prompt_module_restart(message)
            return

        if self.isVisible():
            show_help_dialog(self, "Maintenance", message, width=360, height=220)
            # A successful code is done; closing the popup closes Maintenance too.
            # Invalid/error results keep it open so the user can try again.
            if status == "success":
                self.accept()
