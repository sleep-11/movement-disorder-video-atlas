"""Prepare the 神经基础 catalog and web copies from the original ZIP."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from prepare_videos import LIMIT, ROOT, SOURCE, has_faststart, probe, video_stream


def validate_video(original, output):
    source = probe(original)
    encoded = probe(output)
    before, after = video_stream(source), video_stream(encoded)
    for key in ("width", "height", "nb_frames"):
        if before[key] != after[key]:
            raise ValueError(f"{output.name}: video {key} changed")
    # MP4 can round the last frame's duration differently when re-encoding.
    for original_info, output_info in ((source["format"], encoded["format"]), (before, after)):
        if abs(float(original_info["duration"]) - float(output_info["duration"])) > 0.05:
            raise ValueError(f"{output.name}: duration changed")
    if after["codec_name"] != "h264" or not has_faststart(output) or output.stat().st_size >= LIMIT:
        raise ValueError(f"{output.name}: incompatible web copy")
    return encoded


def prepare_video(job):
    original, output, entry = job
    pending = output.with_suffix(".partial.mp4")
    try:
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(original), "-map", "0:v:0", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-maxrate", "1400k", "-bufsize", "2800k", "-pix_fmt", "yuv420p",
            "-threads", "4", "-g", "60", "-fps_mode", "passthrough",
            "-enc_time_base", "demux", "-c:a", "copy",
            "-movflags", "+faststart", str(pending),
        ], check=True)
        metadata = validate_video(original, pending)
        pending.replace(output)
    finally:
        pending.unlink(missing_ok=True)
    entry["duration"] = float(metadata["format"]["duration"])
    print(f"Prepared {output.name} ({output.stat().st_size:,} bytes)", flush=True)
    return entry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path, default=SOURCE / "教学神经病学图片录像.zip")
    args = parser.parse_args()
    videos, images = [], []
    for folder in ("neuro-videos", "neuro-images"):
        (ROOT / folder).mkdir(exist_ok=True)

    scratch = ROOT / ".qa"
    scratch.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=scratch) as temporary, ZipFile(args.archive) as archive:
        jobs = []
        names = set()
        for member in sorted(archive.infolist(), key=lambda item: Path(item.filename).name):
            if member.is_dir():
                continue
            original_name = Path(member.filename).name
            extension = Path(original_name).suffix.lower()
            if extension not in {".mp4", ".png"}:
                continue
            match = re.fullmatch(r"(屏幕录制|屏幕截图) (\d{4}-\d{2}-\d{2}) (\d{6})", Path(original_name).stem)
            if not match:
                raise ValueError(f"Unrecognized recording name: {original_name}")
            _, date, time = match.groups()
            name = f"{date}-{time}{extension}"
            if name in names:
                raise ValueError(f"Duplicate media filename: {name}")
            names.add(name)
            is_video = extension == ".mp4"
            folder = "neuro-videos" if is_video else "neuro-images"
            entries = videos if is_video else images
            number = f"{len(entries) + 1:02}"
            kind = "视频" if is_video else "图片"
            clock = f"{time[:2]}:{time[2:4]}:{time[4:]}"
            entry = {
                "number": number, "title": f"{kind} {number} · {clock}",
                "src": f"{folder}/{name}", "originalName": original_name,
            }
            entries.append(entry)
            extracted = Path(temporary) / name
            with archive.open(member) as source, extracted.open("wb") as destination:
                shutil.copyfileobj(source, destination)
            if is_video:
                entry["id"] = f"neuro-{date}-{time}"
                jobs.append((extracted, ROOT / entry["src"], entry))
            else:
                stream = probe(extracted)["streams"][0]
                entry.update(width=stream["width"], height=stream["height"])
                extracted.replace(ROOT / entry["src"])

        if not videos or not images:
            raise ValueError("Expected MP4 videos and PNG images in the archive.")
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(prepare_video, sorted(jobs, key=lambda job: job[0].stat().st_size, reverse=True)))

    catalog = {
        "directoryMode": "flat", "totalVideos": len(videos),
        "totalDuration": sum(video["duration"] for video in videos),
        "chapters": [{"id": "neuro", "title": "神经基础", "videos": videos}],
        "images": images,
    }
    (ROOT / "neuro-library.js").write_text(
        "window.VIDEO_LIBRARY = " + json.dumps(catalog, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8", newline="\n",
    )


if __name__ == "__main__":
    main()
