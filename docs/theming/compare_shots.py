"""Compare a new set of screenshots (from snap_dialogs.py) against baseline-light/.

    python3 -I docs/theming/compare_shots.py <new_dir> [baseline_dir]

Prints SAME / DIFFERENT for every picture. For a DIFFERENT one it gives how many
pixels changed and saves a "<name>.diff.png" (changed pixels in red) next to the
new picture. Pictures whose content is live data (clock, news, message counts,
downloaded band-condition images) are expected to differ and are marked LIVE.
"""
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

NEW = Path(sys.argv[1])
BASE = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent / "baseline-light"

# Areas blacked out in the baseline (private data), applied to the new picture too.
MASKS = {"014-Settings-QRZ-Settings.png": [(202, 96, 400, 122)]}

# Live content: differences here are not caused by colour changes.
LIVE = {"00-main-window.png", "029-Tools-Band-Conditions.png", "030-Tools-Solar-Flux.png",
        "031-Tools-World-Map.png", "034-Tools-Data-Manager.png"}

same = different = 0
for base_file in sorted(BASE.glob("*.png")):
    new_file = NEW / base_file.name
    if not new_file.exists():
        print(f"MISSING    {base_file.name}")
        different += 1
        continue
    a = Image.open(base_file).convert("RGB")
    b = Image.open(new_file).convert("RGB")
    for box in MASKS.get(base_file.name, []):
        ImageDraw.Draw(b).rectangle(box, fill="black")
    tag = "LIVE " if base_file.name in LIVE else ""
    if a.size != b.size:
        print(f"{tag}DIFFERENT  {base_file.name}  size {a.size} -> {b.size}")
        different += 1
        continue
    diff = ImageChops.difference(a, b)
    if diff.getbbox() is None:
        print(f"SAME       {base_file.name}")
        same += 1
        continue
    left, top, right, bottom = diff.getbbox()
    if right - left <= 2 and bottom - top <= 24:
        print(f"SAME       {base_file.name}  (only the blinking text cursor differs)")
        same += 1
        continue
    changed = sum(1 for px in diff.getdata() if px != (0, 0, 0))
    marked = b.copy()
    mask = diff.convert("L").point(lambda v: 255 if v else 0)
    marked.paste((255, 0, 0), mask=mask)
    marked.save(new_file.with_suffix(".diff.png"))
    print(f"{tag}DIFFERENT  {base_file.name}  {changed} pixels in {diff.getbbox()}")
    if not tag:
        different += 1

print(f"\n{same} same, {different} different (not counting LIVE pictures)")
sys.exit(1 if different else 0)
