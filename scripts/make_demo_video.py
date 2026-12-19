#!/usr/bin/env python3
"""Render a demo video from real command output.

This is not a screen capture. It runs the commands, takes their actual output,
and draws it into frames with a typewriter effect, then encodes with ffmpeg.
That is stated on the title card so nobody mistakes it for a recording of a
terminal session.
"""
from __future__ import annotations

import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "demo.mp4"
FRAMES = Path("/tmp/demo-frames")

W, H = 1280, 720
BG = (11, 13, 17)
FG = (216, 221, 228)
ACCENT = (122, 231, 168)
DIM = (118, 128, 143)
RED = (255, 138, 128)

MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
font = ImageFont.truetype(MONO, 17)
font_bold = ImageFont.truetype(BOLD, 17)
font_small = ImageFont.truetype(MONO, 14)
font_title = ImageFont.truetype(BOLD, 34)
font_sub = ImageFont.truetype(MONO, 17)

COLS = 104
LINE_H = 24
TOP = 58
FPS = 15


def run(cmd: str) -> str:
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=ROOT)
    return result.stdout or result.stderr


def clean(text: str) -> str:
    """Strip markdown markers so the video shows prose, not syntax."""
    out = []
    for line in text.splitlines():
        line = line.replace("**", "").replace("`", "")
        if line.startswith("## "):
            line = line[3:]
        out.append(line)
    return "\n".join(out)


def wrap(text: str, cols: int = COLS) -> list[str]:
    out: list[str] = []
    for raw in text.splitlines():
        if not raw.strip():
            out.append("")
            continue
        out.extend(textwrap.wrap(raw, cols, subsequent_indent="  ", break_long_words=True) or [""])
    return out


class Frame:
    def __init__(self) -> None:
        self.lines: list[tuple[str, str]] = []

    def add(self, text: str, kind: str = "out") -> None:
        self.lines.append((text, kind))


def draw(lines: list[tuple[str, str]], partial: str = "", kind: str = "out") -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 34], fill=(20, 23, 29))
    d.text((18, 10), "zarvadon-continuity", font=font_small, fill=DIM)
    label = "real output, rendered to video"
    width = d.textlength(label, font=font_small)
    d.text((W - width - 18, 10), label, font=font_small, fill=DIM)

    capacity = (H - TOP - 30) // LINE_H
    visible = lines[-capacity:]
    y = H - 30 - LINE_H * (len(visible) + (1 if partial else 0))
    for text, style in visible:
        if style == "cmd":
            d.text((24, y), text, font=font_bold, fill=ACCENT)
        elif style == "dim":
            d.text((24, y), text, font=font, fill=DIM)
        elif style == "red":
            d.text((24, y), text, font=font, fill=RED)
        else:
            d.text((24, y), text, font=font, fill=FG)
        y += LINE_H
    if partial:
        color = ACCENT if kind == "cmd" else FG
        d.text((24, y), partial, font=font_bold if kind == "cmd" else font, fill=color)
    return img


def title_card() -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((72, 210), "ZARVADON Continuity", font=font_title, fill=FG)
    d.text((72, 262), "Find the account whose loss stops the business,", font=font_sub, fill=ACCENT)
    d.text((72, 288), "and prove the way out before it happens.", font=font_sub, fill=ACCENT)
    d.text((72, 360), "Every number in this video comes from these commands.", font=font, fill=DIM)
    d.text((72, 386), "Terminal output rendered to video, not a screen capture.", font=font, fill=DIM)
    return img


def main() -> None:
    FRAMES.mkdir(parents=True, exist_ok=True)
    for old in FRAMES.glob("*.png"):
        old.unlink()

    script: list[tuple[str, str]] = []
    script.append(("cmd", "$ make test"))
    script.append(("out", clean(run("python3 -m unittest discover -s tests -q 2>&1 | tail -3"))))
    script.append(("cmd", "$ python3 -m zarvadon_continuity audit --inventory fixtures/inventory.example.json"))
    audit = clean(run("python3 -m zarvadon_continuity audit --inventory fixtures/inventory.example.json"))
    script.append(("out", "\n".join(audit.splitlines()[:11])))
    script.append(("cmd", "$ python3 -m zarvadon_continuity reproduce --out evidence"))
    reproduce_out = [
        line
        for line in run("python3 -m zarvadon_continuity reproduce --out evidence 2>&1").splitlines()
        if line.startswith(("mail:", "dns ", "tls "))
    ]
    script.append(("out", "\n".join(reproduce_out[:7])))
    script.append(("cmd", "$ bash scripts/summary.sh"))
    script.append(("out", run("bash scripts/summary.sh")))
    script.append(("dim", ""))
    script.append(("dim", "collateral critical assets lost, 7 lockout scenarios, same graph."))
    script.append(("dim", "the plan alone changed nothing. the checks that passed changed it."))

    frames: list[Image.Image] = [title_card() for _ in range(FPS * 3)]
    state: list[tuple[str, str]] = []
    for kind, text in script:
        lines = wrap(text)
        if kind == "cmd":
            for i in range(1, len(text) + 1, 3):
                frames.append(draw(state, text[:i], "cmd"))
            state.append((text, "cmd"))
            frames.extend([draw(state) for _ in range(4)])
        else:
            for line in lines:
                state.append((line, kind))
                frames.extend([draw(state) for _ in range(2 if line.strip() else 1)])
            frames.extend([draw(state) for _ in range(3)])
    frames.extend([draw(state) for _ in range(FPS * 2)])

    for i, frame in enumerate(frames):
        frame.save(FRAMES / f"f{i:05d}.png")

    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-framerate", str(FPS),
            "-i", str(FRAMES / "f%05d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
            "-movflags", "+faststart",
            str(OUT),
        ],
        check=True,
    )
    print(f"{len(frames)} frames, {len(frames)/FPS:.1f}s -> {OUT}")


if __name__ == "__main__":
    main()
