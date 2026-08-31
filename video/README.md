# Doorman Demo Video

Deterministic, reproducible demo video for the hackathon submission. Produced
entirely on this host with ShitVid + ffmpeg + Piper TTS. No live OBS screen
capture was used, because OBS is not configured here; the visuals are an
honest synthetic terminal animation of the **real** captured demo output.

## The one command

The final MP4 already exists. If you only want the file:

```
video\build\doorman-demo.mp4
```

h264 1920x1080, AAC audio, 48.83s, 5.1 MB.
SHA-256: `E589FFB7EC35048B13E831055972AC944A32D7CC7E358ACB57B694FE063BFB6E`

## What is in it (and what is not)

The video shows a terminal-styled animation built from the **real, captured**
output of the invoice demo (`video/transcript-demo.txt`). Piper TTS narrates
six lines over it, and ShitVid's `hackathon-clean` preset adds captions and a
side card.

It is NOT a live screen recording. OBS / `obsws-python` are
`NOT_DEMONSTRATED` on this host, so no live capture is claimed. The visuals
are generated frames that reproduce the same transcript deterministically.

## Reproduce

Requires: `py` (with Pillow), `ffmpeg`, and the ShitVid toolchain with a Piper
model.

```powershell
# 1. Regenerate the real demo transcript (already captured, but re-runnable):
py examples\invoice_agent\main.py --auto 2>&1 | Out-File -Encoding utf8 video\transcript-demo.txt

# 2. Build the animated terminal source video from that transcript:
py video\source_gen.py
#    -> video\build\source.mp4  (960x540, 20fps)

# 3. Render narration + captions with ShitVid:
shitvid render video\build\source.mp4 video\narration.txt `
  --preset hackathon-clean `
  --piper-model C:/piper/voices/en_US-lessac-medium.onnx `
  --assets-dir C:/Development/ISyCo/tools/shitvid/assets `
  --presets-dir C:/Development/ISyCo/tools/shitvid/presets `
  --out video\build\doorman-demo.mp4
```

## Pipeline artifacts

| File | Role |
|---|---|
| `transcript-demo.txt` | Real demo output captured 2026-08-31 |
| `source_gen.py` | Renders the terminal animation frames (PIL) -> `source.mp4` |
| `narration.txt` | Six-line narration script (one line per speech segment) |
| `build/source.mp4` | 960x540 animation fed into ShitVid |
| `build/doorman-demo.mp4` | Final 1080p video (gitignored) |