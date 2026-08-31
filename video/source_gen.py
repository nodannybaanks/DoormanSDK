import os
import shutil
import subprocess
import sys
import time

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = r"C:\Windows\Fonts\Consola.ttf"
FONT_BOLD = r"C:\Windows\Fonts\Consolab.ttf"
TRANSCRIPT = os.path.join(HERE, "transcript-demo.txt")
FRAMES_DIR = os.path.join(HERE, "build", "frames")
OUT_MP4 = os.path.join(HERE, "build", "source.mp4")
WIDTH, HEIGHT = 960, 540
FPS = 20
SECONDS_PER_LINE = 0.8
VIEWPORT_LINES = 14
TITLE = "Doorman  -  Strands Agent Gate"

GRAY = (170, 170, 176)
GREEN = (88, 205, 118)
CYAN = (96, 195, 230)
YELLOW = (230, 200, 90)
WHITE = (240, 240, 242)


def classify(line):
    if line.strip().startswith(("->", "  Invoice", "  Vendor", "  Date", "  -")):
        return CYAN
    if "OK" in line or "PASS" in line or "Autonomously" in line or "Consistent" in line:
        return GREEN
    if any(k in line for k in ("MISMATCH", "HUMAN_REQUIRED", "NEEDS_EVIDENCE", "DENIED", "MISSING", "rejected")):
        return YELLOW
    if "DOORMAN" in line or "SUMMARY" in line:
        return WHITE
    return GRAY


def main():
    with open(TRANSCRIPT, "r", encoding="utf-8") as fh:
        lines = [ln.rstrip("\n") for ln in fh if ln.strip() != ""]

    font_size = 24
    font = ImageFont.truetype(FONT, font_size)
    font_bold = ImageFont.truetype(FONT_BOLD, font_size)
    line_h = font_size + 8
    pad_x = 24
    chrome = 36
    term_top = chrome + 12

    frames_per_line = max(1, int(round(FPS * SECONDS_PER_LINE)))

    if os.path.isdir(FRAMES_DIR):
        shutil.rmtree(FRAMES_DIR)
    os.makedirs(FRAMES_DIR, exist_ok=True)

    frame_no = 0
    t0 = time.time()
    for visible in range(1, len(lines) + 2):
        start = max(0, visible - VIEWPORT_LINES)
        shown = lines[start:visible]

        img = Image.new("RGB", (WIDTH, HEIGHT), (28, 28, 34))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, WIDTH, chrome], fill=(40, 40, 48))
        d.text((12, 9), TITLE, font=font_bold, fill=WHITE)
        d.line([0, chrome, WIDTH, chrome], fill=(70, 70, 82), width=2)

        for i, ln in enumerate(shown):
            y = term_top + i * line_h
            col = classify(ln)
            f = font_bold if ("SUMMARY" in ln or "DOORMAN" in ln) else font
            d.text((pad_x, y), ln, font=f, fill=col)

        for _ in range(frames_per_line):
            img.save(os.path.join(FRAMES_DIR, f"frame_{frame_no:05d}.png"))
            frame_no += 1

    total = frame_no
    duration = total / FPS
    print(f"rendered frames={total} duration={duration:.1f}s "
          f"in {time.time()-t0:.1f}s", flush=True)

    cmd = ["ffmpeg", "-y", "-framerate", str(FPS), "-i",
           os.path.join(FRAMES_DIR, "frame_%05d.png"),
           "-preset", "fast", "-crf", "22",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", OUT_MP4]
    t1 = time.time()
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=90)
    if r.returncode != 0:
        sys.exit(f"ffmpeg failed rc={r.returncode}")
    print(f"encoded in {time.time()-t1:.1f}s -> {OUT_MP4}", flush=True)
    print(f"total {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()