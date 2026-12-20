"""Assemble actual Playwright screenshots into the README demo."""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
frames = []
for path in sorted((ROOT / ".local" / "demo-frames").glob("*.png")):
    with Image.open(path) as source:
        frame = source.convert("RGB")
        frame.thumbnail((960, 634), Image.Resampling.LANCZOS)
        frames.append(frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=150))
if not frames:
    raise SystemExit("Capture UI frames using frontend/scripts/capture-media.mjs first.")
frames[0].save(ROOT / "screenshots" / "demo.gif", save_all=True, append_images=frames[1:],
               loop=0, duration=[3000] * len(frames), optimize=True)
