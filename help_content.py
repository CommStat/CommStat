"""Local Help catalog. No app imports, station data, settings, or network access."""
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
import json
import re


BUNDLE_PATH = Path(__file__).resolve().parent / "docs" / "help" / "topics.json"


class HelpContentError(ValueError):
    """A missing or incompatible Help bundle; never an application startup error."""


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain_text(body):
    parser = _Text()
    parser.feed(body)
    return " ".join(" ".join(parser.parts).split())


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []
        self.anchors = set()
        self.fragments = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        anchor = attrs.get("id") or (attrs.get("name") if tag == "a" else None)
        if anchor:
            self.anchors.add(anchor)
        # Only passive text is accepted, including in corrupt/modified bundles.
        allowed = {"p", "br", "div", "span", "b", "strong", "i", "em", "u",
                   "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li",
                   "table", "thead", "tbody", "tr", "th", "td", "code", "pre",
                   "a", "hr", "blockquote", "dl", "dt", "dd", "sup", "sub"}
        if tag not in allowed:
            raise HelpContentError("Unsupported active or image content in Help.")
        for name, value in attrs.items():
            if name.startswith("on") or name in {"src", "style", "background"}:
                raise HelpContentError("Help must contain passive text only.")
            if name == "href":
                if value and value.startswith("help:"):
                    target, separator, fragment = value[5:].partition("#")
                    self.targets.append(target)
                    if separator:
                        self.fragments.append((target, fragment))
                elif value and value.startswith("#"):
                    self.fragments.append((None, value[1:]))
                elif not value or not value.startswith(("https://", "http://", "#")):
                    raise HelpContentError("Unsupported Help link.")

    handle_startendtag = handle_starttag


@dataclass(frozen=True)
class HelpTopic:
    id: str
    title: str
    html: str
    keywords: tuple
    prerequisites: tuple
    related: tuple

    @property
    def text(self):
        return plain_text(self.html)

    @property
    def additional_related(self):
        """Related metadata not already linked within the topic body."""
        links = _Links()
        links.feed(self.html)
        return tuple(key for key in self.related if key not in links.targets)

    def as_dict(self):
        return {"id": self.id, "title": self.title, "html": self.html,
                "keywords": list(self.keywords), "prerequisites": list(self.prerequisites),
                "related": list(self.related)}


@dataclass(frozen=True)
class HelpMatch:
    topic: HelpTopic
    excerpt: str


class HelpCatalog:
    def __init__(self, data, expected_app_version=None):
        try:
            if not isinstance(data, dict) or data.get("schema_version") != 1:
                raise HelpContentError("Unsupported Help bundle format.")
            self.app_version = self._string(data["app_version"])
            self.help_revision = self._string(data["help_revision"])
            self.attribution = self._string(data["attribution"])
            if expected_app_version and self.app_version != expected_app_version:
                raise HelpContentError("This Help bundle is for a different application version.")
            rows = data["topics"]
            if not isinstance(rows, list) or not rows or len(rows) > 500:
                raise HelpContentError("Help topics are missing or invalid.")
            self.topics = []
            self.by_id = {}
            link_targets = []
            parsers = {}
            for row in rows:
                topic_id = self._string(row["id"])
                if not re.fullmatch(r"[a-z][a-z0-9.-]*", topic_id) or topic_id in self.by_id:
                    raise HelpContentError("Duplicate or invalid Help topic identifier.")
                sequences = []
                for field in ("keywords", "prerequisites", "related"):
                    values = row.get(field, [])
                    if not isinstance(values, list):
                        raise HelpContentError("Invalid Help topic metadata.")
                    sequences.append(tuple(self._string(value) for value in values))
                body = self._string(row["html"])
                parser = _Links()
                parser.feed(body)
                parsers[topic_id] = parser
                topic = HelpTopic(topic_id, self._string(row["title"]), body, *sequences)
                self.topics.append(topic)
                self.by_id[topic.id] = topic
                link_targets.extend(parser.targets)
            for topic in self.topics:
                link_targets.extend(topic.prerequisites + topic.related)
            if any(target not in self.by_id for target in link_targets):
                raise HelpContentError("A Help topic references missing content.")
            for topic_id, parser in parsers.items():
                for target, fragment in parser.fragments:
                    if fragment not in parsers[target or topic_id].anchors:
                        raise HelpContentError("A Help subsection link references missing content.")
            self.topics = tuple(self.topics)
        except HelpContentError:
            raise
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError) as error:
            raise HelpContentError("The Help bundle is incomplete or invalid.") from error

    @staticmethod
    def _string(value):
        if not isinstance(value, str) or not value.strip():
            raise HelpContentError("Missing Help text.")
        return value

    @classmethod
    def load(cls, path=BUNDLE_PATH, expected_app_version=None):
        try:
            path = Path(path)
            if path.stat().st_size > 4_000_000:
                raise HelpContentError("The Help bundle is too large.")
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError, RecursionError) as error:
            raise HelpContentError("Local Help is unavailable. Reinstall the matching Help bundle, or use About's local PDF manual.") from error
        return cls(data, expected_app_version)

    def search(self, query):
        terms = re.findall(r"\w+", query.casefold())
        if not terms:
            return [HelpMatch(topic, topic.text[:180]) for topic in self.topics]
        results = []
        for order, topic in enumerate(self.topics):
            title = topic.title.casefold()
            keywords = " ".join(topic.keywords).casefold()
            body = topic.text
            haystack = " ".join((title, keywords, body.casefold()))
            if not all(term in haystack for term in terms):
                continue
            score = sum(10 * (term in title) + 5 * (term in keywords) for term in terms)
            first = min((body.casefold().find(term) for term in terms if term in body.casefold()), default=0)
            start = max(0, first - 45)
            excerpt = ("…" if start else "") + body[start:start + 190]
            results.append((-score, order, HelpMatch(topic, excerpt)))
        return [item[2] for item in sorted(results, key=lambda item: item[:2])]

    def export_topics(self, topic_id, all_topics=False, include_prerequisites=False):
        if all_topics:
            return list(self.topics)
        if topic_id not in self.by_id:
            raise HelpContentError("Choose a topic before exporting it.")
        chosen = set()

        def include(key):
            if key in chosen:
                return
            chosen.add(key)
            if include_prerequisites:
                for prerequisite in self.by_id[key].prerequisites:
                    include(prerequisite)

        include(topic_id)
        return [topic for topic in self.topics if topic.id in chosen]
