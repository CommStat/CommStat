# Copyright (c) 2026 Rich Whittington
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
# AI Assistance: Claude (Anthropic)
"""
rfi_status.py - Which RFI a reply answers, and the status that gives the RFI.

The status is stored on the original RFI, in messages.rfi:

    RFI_NEW         no replies yet
    RFI_IN_PROCESS  only claim replies ("I got this", "checking", ...)
    RFI_ANSWERED    at least one real reply
    RFI_CLOSED      a reply says the RFI is closed / complete

update_rfi_statuses() runs at startup and whenever an RFI or a reply is saved. No Qt
here: it is called from the receive threads.
"""

import re
import sqlite3
from typing import Dict, List, Optional, Tuple

from constants import (
    RFI_ANSWERED, RFI_CLOSED, RFI_IN_PROCESS, RFI_NEW, RFI_REPLY, RFI_REQUESTS,
)

# Only a reply's OWN text is ever checked: the text after the "RFI <id> Reply - "
# label and before the "----------" that starts the quoted RFI.

# A claim is a reply that STARTS with one of these (whole words) and is short.
CLAIM_PHRASES = [
    "i got this", "got this", "i got it", "got it", "i have this", "i have it",
    "checking", "i will respond", "i will reply", "will reply", "on it",
]
CLAIM_MAX_LEN = 80
_CLAIM_RE = re.compile(
    r"^(?:" + "|".join(re.escape(p) for p in sorted(CLAIM_PHRASES, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

# A close is a reply that IS one of these, ignoring case and punctuation
# ("Closed*", "Closed.", "RFI complete", "Has been answered, thank you").
_CLOSE_RE = re.compile(
    r"^(?:rfi )?(?:closed|complete|completed|is closed|is complete|has been answered"
    r"|answered thank you|answered thanks)(?: thank you| thanks)?$"
)

# "RFI 3810 Reply - ", "RFI Y24 Reply - ", or "RFI Reply - "
_REPLY_PREFIX_RE = re.compile(r"^\s*RFI(?:\s+[A-Z0-9]+)?\s+Reply\s*[-:]?\s*", re.IGNORECASE)
# The Global ID in a reply's label, else anywhere (e.g. in the quoted RFI).
_GID_LABEL_RE = re.compile(r"^\s*RFI\s+(\d+)\s+Reply\b", re.IGNORECASE)
_GID_ANY_RE = re.compile(r"\bRFI\s+(\d+)\b", re.IGNORECASE)
QUOTE_SEPARATOR = "----------"
REPORT_TRIGGER = "RFI Watcher Report*"
_OLD_REPORT_TRIGGER = "RFI Watch Floor Report*"


def own_text(message: str) -> str:
    """A reply's own words: the text before the quoted RFI ("----------"), with
    stored newlines ("||") as spaces and the "RFI <id> Reply - " label removed."""
    text = (message or "").split(QUOTE_SEPARATOR, 1)[0]
    text = text.replace("||", " ")
    text = _REPLY_PREFIX_RE.sub("", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" -—|")


def _plain(text: str) -> str:
    """Lowercase with punctuation removed: "Closed*" -> "closed"."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", text.lower())).strip()


def is_close(message: str) -> bool:
    """True when the reply's own text is only a close ("Closed", "Closed*", "RFI complete")."""
    return bool(_CLOSE_RE.match(_plain(own_text(message))))


def is_claim(message: str) -> bool:
    """True when the reply only claims the RFI: it starts with a claim phrase
    and is short. An empty reply counts as a claim."""
    text = own_text(message)
    if not _plain(text):
        return True
    return len(text) <= CLAIM_MAX_LEN and bool(_CLAIM_RE.match(text))


def has_report_trigger(text: str) -> bool:
    """True when text contains a Watcher Report trigger (current or older form)."""
    upper = (text or "").upper()
    return REPORT_TRIGGER.upper() in upper or _OLD_REPORT_TRIGGER.upper() in upper


def is_report(message: str) -> bool:
    """True when the message's OWN text is a Watcher Report (the trigger may sit
    after the "RFI <id> Reply - " label). A message that only quotes a report
    is not one."""
    return has_report_trigger(own_text(message))


def is_answer(message: str) -> bool:
    return not is_report(message) and not is_claim(message) and not is_close(message)


def reply_status(messages: List[str]) -> int:
    """The messages.rfi status an RFI gets from the text of its replies."""
    # A report is neither a claim, an answer nor a close: it never moves a status.
    replies = [m for m in messages if not is_report(m)]
    if not replies:
        return RFI_NEW
    if any(is_close(m) for m in replies):
        return RFI_CLOSED
    if any(is_answer(m) for m in replies):
        return RFI_ANSWERED
    return RFI_IN_PROCESS


def build_rfi_maps(rows: List[dict]):
    """(rfis, gid_to_key) for the RFI rows (rfi in RFI_REQUESTS).

    Every RFI is keyed by its database row id, never by its message ID: message
    IDs come from the time of day and repeat, so two RFIs can share one.
    rfis: {row id: {"mid", "day", "target", "message"}}; gid_to_key: {global id: row id}."""
    rfis: Dict[int, dict] = {}
    gid_to_key: Dict[str, int] = {}
    for r in rows:
        if r["rfi"] not in RFI_REQUESTS:
            continue
        rfis[r["id"]] = {
            "mid": (r["msg_id"] or "").upper(),
            "day": (r["datetime"] or "")[:10],
            "target": (r["target"] or "").upper(),
            "message": r["message"] or "",
        }
        if r["global_id"]:
            gid_to_key[str(r["global_id"])] = r["id"]
    return rfis, gid_to_key


def match_reply_to_rfi(reply: dict, rfis, gid_to_key) -> Tuple[Optional[int], bool]:
    """Return (RFI row id, forced) for a reply, or (None, False) when unmatched.

    forced is True for a match made only from the quoted RFI text."""
    full = reply["message"] or ""
    reply_day = (reply["datetime"] or "")[:10]
    reply_target = (reply["target"] or "").upper()

    def same_group(key: int) -> bool:
        return rfis[key]["target"] == reply_target

    # 1. Global ID: from the "RFI <gid> Reply" label, else any "RFI <gid>" (the quote).
    label = _GID_LABEL_RE.match(full)
    gids = [label.group(1)] if label else []
    gids += [g for g in _GID_ANY_RE.findall(full) if g not in gids]
    for gid in gids:
        key = gid_to_key.get(gid)
        if key is not None and same_group(key):
            return key, False

    # 2. Older "RFI <message ID>" label (IDs repeat, so same day and group only,
    #    and only when exactly one RFI fits).
    fits = [key for key, info in rfis.items()
            if info["mid"] and info["day"] == reply_day and same_group(key)
            and re.search(rf"\bRFI\s+{re.escape(info['mid'])}\b", full, re.IGNORECASE)]
    if len(fits) == 1:
        return fits[0], False

    # 3. The quoted RFI text, when it fits exactly one RFI.
    if QUOTE_SEPARATOR in full:
        quoted = full.split(QUOTE_SEPARATOR, 1)[1].strip(" |")[:60].upper()
        if quoted:
            fits = [key for key, info in rfis.items()
                    if quoted in info["message"].upper() and same_group(key)]
            if len(fits) == 1:
                return fits[0], True

    return None, False


def match_all(rows: List[dict]) -> Dict[int, Tuple[Optional[int], bool]]:
    """{row id: (RFI row id, forced)} for every row. An RFI maps to itself;
    rows that are not RFI traffic (stand-alone reports, rfi = 0) match nothing."""
    maps = build_rfi_maps(rows)
    result = {}
    for r in rows:
        if r["rfi"] in RFI_REQUESTS:
            result[r["id"]] = (r["id"], False)
        elif r["rfi"] == RFI_REPLY:
            result[r["id"]] = match_reply_to_rfi(r, *maps)
        else:
            result[r["id"]] = (None, False)
    return result


def update_rfi_statuses(conn: sqlite3.Connection) -> int:
    """Bring the stored status of every RFI up to date with its replies. Returns
    how many changed. The caller commits.

    Every RFI is checked, not just the newest reply's, because a reply can arrive
    before its RFI. A status only moves forward (the values are in order), so a late
    "got it" or a deleted reply never reopens an RFI."""
    cur = conn.execute(
        "SELECT id, global_id, msg_id, datetime, target, message, rfi FROM messages "
        f"WHERE rfi IN ({','.join('?' * (len(RFI_REQUESTS) + 1))})",
        (*RFI_REQUESTS, RFI_REPLY),
    )
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    matches = match_all(rows)

    replies: Dict[int, List[str]] = {}
    for r in rows:
        key = matches[r["id"]][0]
        if r["rfi"] == RFI_REPLY and key is not None:
            replies.setdefault(key, []).append(r["message"] or "")

    changed = 0
    for r in rows:
        if r["id"] in replies:
            status = reply_status(replies[r["id"]])
            if status > r["rfi"]:
                conn.execute("UPDATE messages SET rfi = ? WHERE id = ?", (status, r["id"]))
                changed += 1
    return changed
