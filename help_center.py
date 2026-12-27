"""Contextual, offline Help. Importing this module does not load application data."""
from html import escape
from pathlib import Path
import sys
import weakref

from PyQt5 import QtCore, QtGui, QtWidgets

from help_content import HelpCatalog, HelpContentError


def _application_version():
    module = sys.modules.get("constants")
    return getattr(module, "VERSION", None)


def _colors():
    module = sys.modules.get("constants")
    colors = getattr(module, "DEFAULT_COLORS", {})
    return {
        "panel": colors.get("module_background", "#E4E4E4"),
        "text": colors.get("module_foreground", "#242424"),
        "input": colors.get("input_background", "#FFFFFF"),
        "input_text": colors.get("input_foreground", "#242424"),
        "border": colors.get("input_border", "#888888"),
        "link": colors.get("link_foreground", "#3050CC"),
        "selection": colors.get("selection_background", "#3050CC"),
        "selection_text": colors.get("selection_foreground", "#FFFFFF"),
    }


def _readable(foreground, background):
    def light(color):
        c = QtGui.QColor(color)
        values = [c.redF(), c.greenF(), c.blueF()]
        values = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
        return sum(a * b for a, b in zip(values, (.2126, .7152, .0722)))

    bg = light(background)
    fg = light(foreground)
    if (max(fg, bg) + .05) / (min(fg, bg) + .05) >= 4.5:
        return foreground
    return "#000000" if bg > .179 else "#FFFFFF"


class _HelpKeys(QtCore.QObject):
    """Use KeyPress after existing Qt shortcuts have had their chance to run."""
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = weakref.ref(owner)
        self._dispatching = False
        app = QtWidgets.QApplication.instance()
        app.installEventFilter(self)
        # Left installed, Qt still calls this filter while Python shuts down and
        # CommStat crashes on exit when a window with Help is still open.
        app.aboutToQuit.connect(self._stop)

    def _stop(self):
        QtWidgets.QApplication.instance().removeEventFilter(self)

    def eventFilter(self, watched, event):
        owner = self.owner()
        if self._dispatching or owner is None or event.type() != QtCore.QEvent.KeyPress:
            return False
        if event.key() != QtCore.Qt.Key_F1 or event.modifiers() != QtCore.Qt.NoModifier:
            return False
        if not isinstance(watched, QtWidgets.QWidget) or watched.window() is not owner:
            return False
        # Existing QShortcuts run before KeyPress; custom widget key handlers
        # get first refusal too. Deliver exactly one copy, then use Help only
        # when the normal widget/parent chain leaves F1 unhandled.
        forwarded = QtGui.QKeyEvent(event)
        forwarded.ignore()
        self._dispatching = True
        try:
            QtWidgets.QApplication.sendEvent(watched, forwarded)
        finally:
            self._dispatching = False
        if forwarded.isAccepted():
            return True
        current = QtWidgets.QApplication.focusWidget() or watched
        topic = owner.property("helpTopic")
        while current is not None:
            if current.property("helpTopic"):
                topic = current.property("helpTopic")
                break
            if current is owner:
                break
            current = current.parentWidget()
        show_context_help(owner, topic)
        return True


def bind_context_help(owner, topic_id=None):
    owner.setProperty("helpTopic", topic_id)
    if getattr(owner, "_commstat_help_keys", None) is None:
        owner._commstat_help_keys = _HelpKeys(owner)


def with_context_help(owner, title_widget, topic_id, add_button=True):
    """Legacy compatibility helper; application Help controls belong in footers."""
    bind_context_help(owner, topic_id)
    wrapper = QtWidgets.QWidget(owner)
    # A title row keeps its natural height even beside a Preferred-size table.
    # Extra window space belongs to the working area, not above its heading.
    wrapper.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
    row = QtWidgets.QHBoxLayout(wrapper)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(title_widget, 1)
    if add_button:
        button = make_context_help_button(owner, topic_id, title_widget.text())
        row.addWidget(button)
    return wrapper


def make_context_help_button(owner, topic_id, label):
    """Create a standard footer Help control; preserve the owner's F1 context."""
    if getattr(owner, "_commstat_help_keys", None) is None:
        bind_context_help(owner)
    helper = sys.modules.get("ui_helpers")
    constants = sys.modules.get("constants")
    color = getattr(constants, "COLOR_BTN_HELP", "#C2185B")
    if helper is not None:
        button = helper.make_button("Help", color, 80)
        button.setParent(owner)
    else:
        button = QtWidgets.QPushButton("Help", owner)
        button.setMinimumWidth(80)
        button.setStyleSheet(f"QPushButton {{ color: white; background: {color}; padding: 6px 14px; border-radius: 4px; }}")
    button.setAutoDefault(False)
    name = "Help with " + label
    button.setToolTip(name + " (F1)")
    button.setAccessibleName(name)
    button.setProperty("helpTopic", topic_id)
    button.clicked.connect(lambda: show_context_help(owner, topic_id))
    return button


def reuse_help_button(owner, button, detailed_callback=None):
    """Wire one existing Help button; retain its richer legacy guidance explicitly."""
    topic = owner.property("helpTopic")
    button.setProperty("helpTopic", topic)
    button.setToolTip("Help (F1)")
    button.setAccessibleName("Help")
    if detailed_callback is not None:
        register_detailed_help(owner, topic, detailed_callback)
    button.clicked.connect(lambda: show_context_help(owner, owner.property("helpTopic")))


def register_detailed_help(owner, topic_id, callback):
    """Retain legacy instructions only for the topic they actually describe."""
    callbacks = getattr(owner, "_commstat_detailed_help", None)
    if callbacks is None:
        callbacks = {}
        owner._commstat_detailed_help = callbacks
    callbacks[topic_id] = callback


class HelpWindow(QtWidgets.QDialog):
    def __init__(self, owner=None, catalog=None, content_path=None):
        super().__init__(owner, QtCore.Qt.Window)
        self.setWindowTitle("CommStat Help")
        self.setWindowModality(QtCore.Qt.NonModal)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.resize(930, 650)
        self.setMinimumSize(680, 450)
        self.catalog = None
        self.current_topic = None
        self._history = []
        self._history_index = -1
        self._scroll_positions = {}
        self._text_size = 11
        self._origin_focus = None
        self._build_ui()
        try:
            self.catalog = catalog or HelpCatalog.load(**({"path": content_path} if content_path else {}), expected_app_version=_application_version())
        except HelpContentError as error:
            self.status.setText("Help content unavailable")
            self.browser.setHtml("<h2>Local Help is unavailable</h2><p>" + escape(str(error)) + "</p><p>The application can still be used. About includes a link to the installed PDF manual.</p>")
            self.export_button.setEnabled(False)
            self.search.setEnabled(False)
        else:
            self.status.setText("CommStat " + self.catalog.app_version + " · Help " + self.catalog.help_revision + " · Offline Help")
            self._populate()
            self.navigate(None)

    def _build_ui(self):
        self._palette = _colors()
        p = self._palette
        p["text"] = _readable(p["text"], p["panel"])
        p["input_text"] = _readable(p["input_text"], p["input"])
        p["link"] = _readable(p["link"], p["input"])
        p["selection_text"] = _readable(p["selection_text"], p["selection"])
        self.setStyleSheet(f"QDialog {{ background: {p['panel']}; color: {p['text']}; }} QLabel, QCheckBox {{ color: {p['text']}; }} QLineEdit, QListWidget, QTextBrowser, QComboBox {{ background: {p['input']}; color: {p['input_text']}; border: 1px solid {p['border']}; }} QListWidget::item:selected {{ background: {p['selection']}; color: {p['selection_text']}; }} QPushButton {{ padding: 5px 9px; color: {p['input_text']}; background: {p['input']}; border: 1px solid {p['border']}; }} QPushButton:disabled {{ color: {p['border']}; }} QPushButton:focus, QToolButton:focus, QLineEdit:focus, QListWidget:focus, QComboBox:focus {{ border: 2px solid {p['link']}; }}")
        layout = QtWidgets.QVBoxLayout(self)
        toolbar = QtWidgets.QHBoxLayout()
        self.back_button = QtWidgets.QPushButton("Back")
        self.forward_button = QtWidgets.QPushButton("Forward")
        self.back_button.clicked.connect(lambda: self._move_history(-1))
        self.forward_button.clicked.connect(lambda: self._move_history(1))
        contents = QtWidgets.QPushButton("Contents")
        contents.clicked.connect(self._go_contents)
        for button in (self.back_button, self.forward_button, contents):
            toolbar.addWidget(button)
        toolbar.addStretch()
        smaller = QtWidgets.QPushButton("A−")
        larger = QtWidgets.QPushButton("A+")
        smaller.setAccessibleName("Decrease Help text size")
        larger.setAccessibleName("Increase Help text size")
        smaller.clicked.connect(lambda: self._resize_text(-1))
        larger.clicked.connect(lambda: self._resize_text(1))
        toolbar.addWidget(smaller)
        toolbar.addWidget(larger)
        self.export_button = QtWidgets.QPushButton("Export to PDF…")
        self.export_button.clicked.connect(self._choose_export)
        toolbar.addWidget(self.export_button)
        layout.addLayout(toolbar)
        self.status = QtWidgets.QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        splitter = QtWidgets.QSplitter()
        sidebar = QtWidgets.QWidget()
        side = QtWidgets.QVBoxLayout(sidebar)
        side.setContentsMargins(0, 0, 0, 0)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search Help…")
        self.search.setAccessibleName("Search all bundled Help topics")
        self.search.textChanged.connect(self._populate)
        side.addWidget(self.search)
        self.index = QtWidgets.QComboBox()
        self.index.addItems(["Contents order", "Alphabetical index"])
        self.index.setAccessibleName("Help topic order")
        self.index.currentIndexChanged.connect(self._populate)
        side.addWidget(self.index)
        self.topics = QtWidgets.QListWidget()
        self.topics.setWordWrap(True)
        self.topics.setTextElideMode(QtCore.Qt.ElideNone)
        self.topics.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.topics.setAccessibleName("Help topics and search results")
        self.topics.itemActivated.connect(self._activate_item)
        self.topics.itemClicked.connect(self._activate_item)
        side.addWidget(self.topics, 1)
        splitter.addWidget(sidebar)
        self.browser = QtWidgets.QTextBrowser()
        self.browser.setAccessibleName("Help topic instructions")
        self.browser.setOpenLinks(False)
        self.browser.setOpenExternalLinks(False)
        self.browser.anchorClicked.connect(self._follow_link)
        splitter.addWidget(self.browser)
        splitter.setSizes([240, 650])
        layout.addWidget(splitter, 1)
        close_row = QtWidgets.QHBoxLayout()
        self.detailed_help_button = QtWidgets.QPushButton("Detailed Help")
        self.detailed_help_button.setVisible(False)
        self.detailed_help_button.clicked.connect(self._show_detailed_help)
        close_row.addWidget(self.detailed_help_button)
        close_row.addStretch()
        close = QtWidgets.QPushButton("Close")
        close.clicked.connect(self.close)
        close_row.addWidget(close)
        layout.addLayout(close_row)
        # QDialog makes one pushbutton default on Enter unless explicitly disabled.
        for button in self.findChildren(QtWidgets.QPushButton):
            button.setAutoDefault(False)
        self._update_history_buttons()

    def _show_detailed_help(self):
        callbacks = getattr(self.parentWidget(), "_commstat_detailed_help", {})
        callback = callbacks.get(self.current_topic)
        if callback is not None:
            callback()

    def _populate(self, *_args):
        if not self.catalog:
            return
        self.topics.clear()
        matches = self.catalog.search(self.search.text())
        if self.index.currentIndex() == 1:
            matches.sort(key=lambda match: match.topic.title.casefold())
        for match in matches:
            label = match.topic.title
            if self.search.text().strip():
                label += "\n" + match.excerpt
            item = QtWidgets.QListWidgetItem(label)
            item.setData(QtCore.Qt.UserRole, match.topic.id)
            item.setToolTip(match.excerpt)
            self.topics.addItem(item)
            if match.topic.id == self.current_topic:
                self.topics.setCurrentItem(item)
        if not matches:
            item = QtWidgets.QListWidgetItem("No matching topics. Try another term.")
            item.setFlags(QtCore.Qt.NoItemFlags)
            self.topics.addItem(item)

    def _activate_item(self, item):
        topic_id = item.data(QtCore.Qt.UserRole)
        if topic_id:
            self.navigate(topic_id)

    def _go_contents(self):
        self.search.clear()
        self.navigate(None)

    def _remember_scroll(self):
        self._scroll_positions[self.current_topic] = self.browser.verticalScrollBar().value()

    def navigate(self, topic_id, add_history=True):
        if not self.catalog:
            return
        unknown = bool(topic_id and topic_id not in self.catalog.by_id)
        if unknown:
            topic_id = None
        self._remember_scroll()
        if add_history:
            if self._history_index < 0 or self._history[self._history_index] != topic_id:
                del self._history[self._history_index + 1:]
                self._history.append(topic_id)
                self._history_index = len(self._history) - 1
        self.current_topic = topic_id
        callbacks = getattr(self.parentWidget(), "_commstat_detailed_help", {})
        self.detailed_help_button.setVisible(topic_id in callbacks)
        self._render(unknown)
        self._update_history_buttons()
        for i in range(self.topics.count()):
            item = self.topics.item(i)
            if item.data(QtCore.Qt.UserRole) == topic_id:
                self.topics.setCurrentItem(item)
                break

    def _render(self, unknown=False):
        p = self._palette
        self.browser.document().setDefaultStyleSheet(f"body {{ font-family: Roboto; font-size: {self._text_size}pt; color: {p['input_text']}; }} a {{ color: {p['link']}; }} h1 {{ font-size: 19pt; }} h2 {{ font-size: 15pt; }} h3 {{ font-size: 13pt; }} table {{ border-collapse: collapse; }} td, th {{ border: 1px solid {p['border']}; padding: 5px; }}")
        if self.current_topic is None:
            notice = "<p>The requested topic is unavailable. Choose a topic below.</p>" if unknown else ""
            body = "<h1>CommStat Help</h1>" + notice + "<p>Choose a topic below or search for the window, setting or task you need. Use About for the full illustrated manual.</p><ul>"
            body += "".join('<li><a href="help:' + escape(topic.id) + '">' + escape(topic.title) + "</a></li>" for topic in self.catalog.topics)
            body += "</ul>"
        else:
            topic = self.catalog.by_id[self.current_topic]
            body = "<h1>" + escape(topic.title) + "</h1>"
            if topic.prerequisites:
                body += self._topic_links("Before you begin", topic.prerequisites)
            body += topic.html
            if topic.additional_related:
                body += self._topic_links("Related help", topic.additional_related)
        body += "<hr><p><small>" + escape(self.catalog.attribution) + "</small></p>"
        self.browser.setHtml("<html><body>" + body + "</body></html>")
        position = self._scroll_positions.get(self.current_topic, 0)
        self.browser.verticalScrollBar().setValue(position)

    def _topic_links(self, title, ids):
        return "<h3>" + escape(title) + "</h3><ul>" + "".join('<li><a href="help:' + escape(key) + '">' + escape(self.catalog.by_id[key].title) + "</a></li>" for key in ids) + "</ul>"

    def _follow_link(self, url):
        if url.scheme() == "help":
            self.navigate(url.path())
            if url.fragment():
                self.browser.scrollToAnchor(url.fragment())
        elif not url.scheme() and url.fragment():
            self.browser.scrollToAnchor(url.fragment())
        elif url.scheme() in {"https", "http"}:
            # The app already owns this helper. Never import it just to read Help:
            # it imports application configuration and station database modules.
            helper = sys.modules.get("ui_helpers")
            if helper is not None:
                helper.open_external_url(self, url)
            else:
                QtWidgets.QMessageBox.information(self, "External link", "External links are available when Help is opened from CommStat. Local Help remains available offline.")

    def _move_history(self, direction):
        index = self._history_index + direction
        if 0 <= index < len(self._history):
            self._history_index = index
            self.navigate(self._history[index], add_history=False)

    def _update_history_buttons(self):
        self.back_button.setEnabled(self._history_index > 0)
        self.forward_button.setEnabled(self._history_index < len(self._history) - 1)

    def _resize_text(self, step):
        self._text_size = max(9, min(24, self._text_size + step))
        self._remember_scroll()
        if self.catalog:
            self._render()

    def export_to(self, destination, all_topics=False, include_prerequisites=False, paper_size="Letter", overwrite=False):
        """Same operation used by Save UI and isolated tests; no station state."""
        if not self.catalog:
            raise HelpContentError("Help content is unavailable.")
        topics = self.catalog.export_topics(self.current_topic, all_topics, include_prerequisites)
        # Export the same metadata/cross-references shown in the topic viewer.
        rows = []
        for topic in topics:
            row = topic.as_dict()
            row["html"] = (self._topic_links("Before you begin", topic.prerequisites) if topic.prerequisites else "") + row["html"] + (self._topic_links("Related help", topic.additional_related) if topic.additional_related else "")
            rows.append(row)
        from help_export import export_help_pdf
        scope = "All Help topics" if all_topics else "Current topic" + (" with prerequisites" if include_prerequisites else "")
        return export_help_pdf(rows, destination, {"app_version": self.catalog.app_version, "help_revision": self.catalog.help_revision, "attribution": self.catalog.attribution, "scope": scope}, paper_size=paper_size, overwrite=overwrite)

    def _choose_export(self):
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Export Help to PDF")
        layout = QtWidgets.QFormLayout(dialog)
        scope = QtWidgets.QComboBox()
        scope.addItems(["Current topic", "All Help topics"])
        if self.current_topic is None:
            scope.setCurrentIndex(1)
            scope.model().item(0).setEnabled(False)
        layout.addRow("Export", scope)
        prerequisites = QtWidgets.QCheckBox("Include prerequisite topics")
        prerequisites.setEnabled(scope.currentIndex() == 0)
        scope.currentIndexChanged.connect(lambda i: prerequisites.setEnabled(i == 0))
        layout.addRow(prerequisites)
        paper = QtWidgets.QComboBox()
        paper.addItems(["Letter", "A4"])
        layout.addRow("Paper size", paper)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec_() != QtWidgets.QDialog.Accepted:
            dialog.deleteLater()
            return
        all_topics = scope.currentIndex() == 1
        include = prerequisites.isChecked() and not all_topics
        paper_size = paper.currentText()
        dialog.deleteLater()
        name = "CommStat-Help-" + ("All" if all_topics else self.current_topic) + ".pdf"
        target, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export Help to PDF", name, "PDF files (*.pdf)", options=QtWidgets.QFileDialog.DontConfirmOverwrite)
        if not target:
            return
        if not target.lower().endswith(".pdf"):
            target += ".pdf"
        overwrite = False
        if Path(target).exists() or Path(target).is_symlink():
            answer = QtWidgets.QMessageBox.question(self, "Replace PDF?", "Replace the existing file?", QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
            if answer != QtWidgets.QMessageBox.Yes:
                return
            overwrite = True
        try:
            self.export_to(target, all_topics, include, paper_size, overwrite)
        except (OSError, ValueError, RuntimeError) as error:
            QtWidgets.QMessageBox.warning(self, "PDF export failed", "The PDF was not saved. Existing files were preserved.\n\n" + str(error))
        else:
            QtWidgets.QMessageBox.information(self, "PDF saved", "Help PDF saved to:\n" + str(target))


def show_context_help(owner, topic_id=None):
    """Owned modeless Help stays usable while its existing modal form is open."""
    owner = owner.window() if owner is not None else QtWidgets.QApplication.activeWindow()
    if owner is None:
        raise ValueError("A Help owner window is required.")
    window = getattr(owner, "_commstat_help_window", None)
    if window is None:
        window = HelpWindow(owner)
        owner._commstat_help_window = window
        owner_ref = weakref.ref(owner)
        window_ref = weakref.ref(window)
        focus = QtWidgets.QApplication.focusWidget()
        focus_ref = weakref.ref(focus) if focus is not None and focus.window() is owner else None

        def clear_window(*_args):
            current = owner_ref()
            # finished is synchronous; destroyed may arrive after a new Help
            # instance was opened and must not clear that newer cached window.
            is_current = current is not None and getattr(current, "_commstat_help_window", None) is window_ref()
            if is_current:
                current._commstat_help_window = None
            if is_current and focus_ref:
                field = focus_ref()
                try:
                    if field is not None and field.isVisible():
                        field.setFocus(QtCore.Qt.OtherFocusReason)
                except RuntimeError:
                    pass  # Owner/field was destroyed together with its Help.

        window.finished.connect(clear_window)
        window.destroyed.connect(clear_window)
        if isinstance(owner, QtWidgets.QDialog):
            owner.finished.connect(window.close)
    window.navigate(topic_id)
    window.show()
    window.raise_()
    window.activateWindow()
    return window
