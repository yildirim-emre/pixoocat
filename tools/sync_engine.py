"""Copy the parts of pixoocat/ that the Home Assistant integration uses into its folder.

Home Assistant installs only custom_components/pixoocat, so the code has to be in there too.
Edit the files in pixoocat/, never the copies, then run: python3 tools/sync_engine.py
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "pixoocat"
ENGINE = ROOT / "custom_components" / "pixoocat" / "engine"
FILES = ("app.py", "art.py", "config.py", "face.py", "flags.py", "gfx.py", "pixoo.py", "revenuecat.py", "sound.py")
INIT = '"""Copied from pixoocat/ by tools/sync_engine.py. Do not edit these files here."""\n'


def expected():
    """{file name: text} of what the engine folder should hold."""
    return {"__init__.py": INIT, **{name: (SOURCE / name).read_text(encoding="utf-8") for name in FILES}}


if __name__ == "__main__":
    ENGINE.mkdir(parents=True, exist_ok=True)
    for name, text in expected().items():
        (ENGINE / name).write_text(text, encoding="utf-8")
    print(f"Copied {len(FILES)} files to {ENGINE.relative_to(ROOT)}")
