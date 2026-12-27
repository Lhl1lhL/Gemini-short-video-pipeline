#!/usr/bin/env python3
"""Assemble a short video (.mp4) and SRT subtitles from a storyboard JSON and audio file.

Requires only Pillow and ffmpeg/ffprobe (no heavy video frameworks).
Supports 9:16 vertical (1080x1920) and 16:9 landscape (1920x1080) layouts.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

PALETTES = {
    "obsidian": {
        "bg_top": (13, 18, 30),
        "bg_bottom": (24, 38, 66),
        "accent": (74, 163, 255),
        "text": (246, 248, 252),
        "muted": (176, 190, 214),
        "card": (255, 255, 255, 22),
    },
    "emerald": {
        "bg_top": (11, 27, 25),
        "bg_bottom": (18, 56, 48),
        "accent": (72, 211, 164),
        "text": (244, 250, 248),
        "muted": (172, 204, 194),
        "card": (255, 255, 255, 20),
    },
    "amber": {
        "bg_top": (26, 20, 14),
        "bg_bottom": (56, 38, 22),
        "accent": (255, 186, 73),
        "text": (252, 248, 240),
        "muted": (214, 196, 170),
        "card": (255, 255, 255, 20),
    },
}


def load_font(size):
    for path in FONT_CANDIDATES:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def get_audio_duration(audio_path):
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        audio_path,
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def wrap_text(draw, text, font, max_width):
    lines = []
    for paragraph in (text or "").splitlines():
        if not paragraph.strip():
            lines.append("")
            continue
        current = ""
        for ch in paragraph:
            test = current + ch
            bbox = draw.textbbox((0, 0), test, font=font)
            if bbox[2] - bbox[0] <= max_width or not current:
                current = test
            else:
                lines.append(current)
                current = ch
        if current:
            lines.append(current)
    return lines


def make_gradient(width, height, top_rgb, bottom_rgb):
    img = Image.new("RGB", (width, height), top_rgb)
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / max(height - 1, 1)
        color = tuple(int(top_rgb[i] + (bottom_rgb[i] - top_rgb[i]) * t) for i in range(3))
        draw.line([(0, y), (width, y)], fill=color)
    return img.convert("RGBA")


def format_srt_time(seconds):
    ms = int(round(max(seconds, 0.0) * 1000))
    hrs, rem = divmod(ms, 3600000)
    mins, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def allocate_durations(scenes, total_duration):
    weights = [max(len((s.get("narration") or s.get("headline") or "").strip()), 4) for s in scenes]
    total_weight = sum(weights)
    durations = []
    elapsed = 0.0
    for idx, w in enumerate(weights):
        if idx == len(weights) - 1:
            dur = max(total_duration - elapsed, 0.5)
        else:
            dur = max(round(total_duration * (w / total_weight), 3), 0.5)
            elapsed += dur
        durations.append(dur)
    return durations


def render_scene_frame(scene, index, total_scenes, width, height, palette, tag, output_path):
    is_vertical = height > width
    img = make_gradient(width, height, palette["bg_top"], palette["bg_bottom"])
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    pad_x = int(width * 0.08)
    content_w = width - pad_x * 2

    # Decorative accent glow circle
    r = int(min(width, height) * 0.28)
    draw.ellipse(
        (width - r, -int(r * 0.4), width + int(r * 0.6), int(r * 1.2)),
        fill=(*palette["accent"], 36),
    )

    # Fonts
    tag_font = load_font(34 if is_vertical else 28)
    num_font = load_font(36 if is_vertical else 30)
    title_font = load_font(78 if is_vertical else 66)
    body_font = load_font(44 if is_vertical else 36)
    sub_font = load_font(38 if is_vertical else 32)

    # Top bar: tag + scene number
    top_y = int(height * (0.07 if is_vertical else 0.08))
    if tag:
        draw.text((pad_x, top_y), tag, font=tag_font, fill=palette["accent"])
    counter = f"{index + 1:02d} / {total_scenes:02d}"
    cb = draw.textbbox((0, 0), counter, font=num_font)
    draw.text((width - pad_x - (cb[2] - cb[0]), top_y), counter, font=num_font, fill=palette["muted"])

    # Accent bar
    bar_y = top_y + (62 if is_vertical else 52)
    draw.rounded_rectangle((pad_x, bar_y, pad_x + 96, bar_y + 10), radius=5, fill=palette["accent"])

    # Main content card
    card_top = int(height * (0.18 if is_vertical else 0.20))
    card_bottom = int(height * (0.74 if is_vertical else 0.72))
    draw.rounded_rectangle(
        (pad_x, card_top, width - pad_x, card_bottom),
        radius=36,
        fill=palette["card"],
        outline=(255, 255, 255, 42),
        width=2,
    )

    inner_x = pad_x + (56 if is_vertical else 72)
    inner_w = content_w - (112 if is_vertical else 144)
    cursor_y = card_top + (78 if is_vertical else 68)

    headline = (scene.get("headline") or "").strip()
    for line in wrap_text(draw, headline, title_font, inner_w):
        draw.text((inner_x, cursor_y), line, font=title_font, fill=palette["text"])
        cursor_y += int(title_font.size * 1.32)

    cursor_y += 38 if is_vertical else 28
    body = (scene.get("body") or "").strip()
    if body:
        for line in wrap_text(draw, body, body_font, inner_w):
            if cursor_y + body_font.size > card_bottom - 48:
                break
            draw.text((inner_x, cursor_y), line, font=body_font, fill=palette["muted"])
            cursor_y += int(body_font.size * 1.48)

    # Bottom caption box (narration preview)
    narration = (scene.get("narration") or "").strip()
    if narration:
        sub_lines = wrap_text(draw, narration, sub_font, content_w - 48)
        sub_lines = sub_lines[:3]
        sub_h = len(sub_lines) * int(sub_font.size * 1.38) + 40
        sub_y = int(height * (0.80 if is_vertical else 0.77))
        draw.rounded_rectangle(
            (pad_x, sub_y, width - pad_x, sub_y + sub_h),
            radius=22,
            fill=(0, 0, 0, 128),
        )
        sy = sub_y + 20
        for line in sub_lines:
            lb = draw.textbbox((0, 0), line, font=sub_font)
            lx = (width - (lb[2] - lb[0])) // 2
            draw.text((lx, sy), line, font=sub_font, fill=palette["text"])
            sy += int(sub_font.size * 1.38)

    # Progress bar at very bottom
    prog_y = height - int(height * 0.045)
    draw.rounded_rectangle((pad_x, prog_y, width - pad_x, prog_y + 10), radius=5, fill=(255, 255, 255, 45))
    fill_w = int(content_w * ((index + 1) / total_scenes))
    draw.rounded_rectangle((pad_x, prog_y, pad_x + fill_w, prog_y + 10), radius=5, fill=palette["accent"])

    composed = Image.alpha_composite(img, overlay).convert("RGB")
    composed.save(output_path, "PNG")


def build_video(script_path, audio_path, output_mp4, aspect="9:16", theme="obsidian"):
    with open(script_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    scenes = data.get("scenes") or []
    if not scenes:
        raise ValueError("script JSON must contain a non-empty 'scenes' array.")

    width, height = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    palette = PALETTES.get(theme, PALETTES["obsidian"])
    tag = (data.get("tag") or data.get("title") or "").strip()

    total_duration = get_audio_duration(audio_path)
    durations = allocate_durations(scenes, total_duration)

    srt_path = os.path.splitext(output_mp4)[0] + ".srt"
    srt_lines = []
    t_cursor = 0.0
    for idx, (scene, dur) in enumerate(zip(scenes, durations), start=1):
        start_s = format_srt_time(t_cursor)
        end_s = format_srt_time(t_cursor + dur)
        text = (scene.get("narration") or scene.get("headline") or "").strip()
        srt_lines.append(f"{idx}\n{start_s} --> {end_s}\n{text}\n")
        t_cursor += dur
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_lines))

    os.makedirs(os.path.dirname(os.path.abspath(output_mp4)), exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        concat_entries = []
        for idx, (scene, dur) in enumerate(zip(scenes, durations)):
            frame_path = os.path.join(tmpdir, f"scene_{idx:03d}.png")
            render_scene_frame(scene, idx, len(scenes), width, height, palette, tag, frame_path)
            concat_entries.append(f"file '{frame_path}'\nduration {dur:.3f}\n")
        # ffmpeg concat demuxer requires repeating the final image without duration
        last_frame = os.path.join(tmpdir, f"scene_{len(scenes) - 1:03d}.png")
        concat_entries.append(f"file '{last_frame}'\n")

        concat_file = os.path.join(tmpdir, "frames.txt")
        with open(concat_file, "w", encoding="utf-8") as f:
            f.writelines(concat_entries)

        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            concat_file,
            "-i",
            audio_path,
            "-vf",
            f"fps=30,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-shortest",
            "-movflags",
            "+faststart",
            output_mp4,
        ]
        subprocess.check_call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    return {
        "status": "ok",
        "output_mp4": output_mp4,
        "output_srt": srt_path,
        "duration_sec": round(total_duration, 2),
        "scene_count": len(scenes),
        "aspect": aspect,
        "theme": theme,
    }


def main():
    parser = argparse.ArgumentParser(description="Build an MP4 short video from storyboard JSON + audio.")
    parser.add_argument("--script", required=True, help="Path to storyboard JSON file")
    parser.add_argument("--audio", required=True, help="Path to narration audio (.wav/.mp3)")
    parser.add_argument("--output", required=True, help="Output MP4 path")
    parser.add_argument("--aspect", choices=("9:16", "16:9"), default="9:16", help="Video aspect ratio")
    parser.add_argument("--theme", choices=tuple(PALETTES.keys()), default="obsidian", help="Color theme")
    args = parser.parse_args()

    result = build_video(args.script, args.audio, args.output, aspect=args.aspect, theme=args.theme)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
