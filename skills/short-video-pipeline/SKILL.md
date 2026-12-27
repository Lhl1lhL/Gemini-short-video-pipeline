---
name: short-video-pipeline
description: Build short videos from a topic, article, or reference link using a 3-step pipeline (script rewriting, voiceover generation, and automated MP4 assembly with cards, captions, progress bar, and SRT subtitles). Use when the user asks to turn an article or idea into a short video, set up a copywriting-to-TTS-to-video workflow, or batch-render vertical 9:16 or landscape 16:9 videos.
allowed-tools: execute_bash
---
# short-video-pipeline

Turn a topic, article, or source text into a finished MP4 short video and SRT subtitle file using a clean 3-step pipeline: **original storyboard script -> voiceover audio -> automated video assembly**.

## When to Use

- The user wants to turn an article, note, or topic into a vertical (9:16) or landscape (16:9) short video.
- The user wants a lightweight, reproducible "文案改写 -> 配音 -> 自动剪辑" workflow without heavy video editors.

## Steps

1. **Draft an original storyboard JSON (`script.json`)**
   - Rewrite source material into an original, punchy 3 to 8 scene script (never copy verbatim to avoid duplicate-content flags on social platforms).
   - Format:

   ```json
   {
     "tag": "AI 效率笔记",
     "title": "三步搭建短视频流水线",
     "scenes": [
       {
         "headline": "钩子标题（简短有力）",
         "body": "屏幕要点说明，支持换行",
         "narration": "这一镜对应的自然口播文案。"
       }
     ]
   }
   ```

2. **Generate voiceover audio**
   - Use Gemini speech synthesis (when available via `system:speech-generate`) on the joined `narration` text to produce a natural `.wav` narration file, or use an audio file (`.wav`/`.mp3`) supplied by the user.

3. **Assemble the MP4 and SRT subtitles**
   - Run the bundled script `scripts/build_short_video.py`:

   ```bash
   python3 scripts/build_short_video.py \
     --script "/path/to/script.json" \
     --audio "/path/to/voiceover.wav" \
     --output "/path/to/output.mp4" \
     --aspect "9:16" \
     --theme "obsidian"
   ```

   - Available options:
     - `--aspect`: `9:16` (vertical 1080x1920, default) or `16:9` (landscape 1920x1080)
     - `--theme`: `obsidian` (blue-slate), `emerald` (teal-green), or `amber` (warm gold)

4. **Verify and deliver**
   - Confirm the JSON output reports `"status": "ok"` along with `duration_sec`, `output_mp4`, and `output_srt`.
   - Present the finished `.mp4` (and `.srt` if requested) to the user.

## Gotchas

- Always verify the rendered duration matches the narration audio and keep each scene's `headline` concise (under 18 Chinese characters) so text stays bold and readable on mobile screens.
- Avoid verbatim reposting of third-party scripts; rewrite with your own structure, examples, and commentary.
- Scene durations are allocated proportionally to each scene's `narration` character count, so natural punctuation keeps pacing balanced.
