"""Helper for Phase 2: move a file's themed colors to theme.color() names.

    from docs.theming.convert import convert   (or run with python3 -I and sys.path)
    convert("groups.py", [(old_text, new_text), ...])

It always:
  * turns  DEFAULT_COLORS.get("key", "#fallback")  into  _c("key")
    (every key exists in DEFAULT_COLORS, so the fallback was never used)
  * applies the exact (old, new) replacements given; each old text must be found
  * removes DEFAULT_COLORS / COLOR_INPUT_* / COLOR_DISABLED_* from the constants
    import when the file no longer uses them
  * adds "from theme import color as _c" after the constants import
  * checks that the file still compiles
"""
import py_compile
import re
from pathlib import Path

GET = re.compile(r"""DEFAULT_COLORS\.get\(\s*["']([a-z_]+)["']\s*,\s*["']#[0-9A-Fa-f]{3,6}["']\s*\)""")
DROPPABLE = ("DEFAULT_COLORS", "COLOR_INPUT_TEXT", "COLOR_INPUT_BORDER",
             "COLOR_DISABLED_BG", "COLOR_DISABLED_TEXT")
IMPORT = re.compile(r"^from constants import (\([^)]*\)|[^\n]*)\n", re.M)


def _drop_from_import(src: str, name: str) -> str:
    m = IMPORT.search(src)
    if not m:
        return src
    stmt = m.group(0)
    body = stmt[len("from constants import "):].strip()
    paren = body.startswith("(")
    inner = body.strip("()")
    names = [n.strip() for n in inner.replace("\n", " ").split(",") if n.strip()]
    if name not in names:
        return src
    names.remove(name)
    if not names:
        return src.replace(stmt, "", 1)
    if paren:
        # keep the original layout, just take the name out
        new_inner = re.sub(r"\b" + name + r",\s*", "", inner, count=1)
        if new_inner == inner:
            new_inner = re.sub(r",\s*" + name + r"\b", "", inner, count=1)
        new_stmt = "from constants import (" + new_inner + ")\n"
    else:
        new_stmt = "from constants import " + ", ".join(names) + "\n"
    return src.replace(stmt, new_stmt, 1)


def convert(path, replacements=()):
    p = Path(path)
    src = p.read_text()
    original = src
    src, n_get = GET.subn(lambda m: f'_c("{m.group(1)}")', src)
    for old, new in replacements:
        count = src.count(old)
        if count == 0:
            raise ValueError(f"{p.name}: text not found: {old[:80]!r}")
        src = src.replace(old, new)
    for name in DROPPABLE:
        uses = len(re.findall(r"\b" + name + r"\b", src))
        m = IMPORT.search(src)
        in_import = m and re.search(r"\b" + name + r"\b", m.group(0))
        if in_import and uses == 1:
            src = _drop_from_import(src, name)
    if "from theme import color as _c" not in src and "_c(" in src:
        m = IMPORT.search(src)
        if m:
            src = src[:m.end()] + "from theme import color as _c\n" + src[m.end():]
        else:
            # no constants import left: put it before the first "from ui_helpers"
            # or "from PyQt5" import
            m2 = (re.search(r"^from ui_helpers[^\n]*\n", src, re.M)
                  or re.search(r"^from PyQt5[^\n]*\n", src, re.M))
            src = src[:m2.start()] + "from theme import color as _c\n" + src[m2.start():]
    if src == original:
        print(f"{p.name}: nothing to change")
        return
    p.write_text(src)
    py_compile.compile(str(p), doraise=True)
    print(f"{p.name}: {n_get} DEFAULT_COLORS lookups, {len(replacements)} replacements")
