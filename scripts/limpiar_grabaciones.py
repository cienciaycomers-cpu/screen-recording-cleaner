#!/usr/bin/env python3
"""Inspect, trim and crop local screen recordings without touching originals."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def fail(message: str) -> None:
    raise SystemExit(f"Error: {message}")


def command(binary: str, args: list[str], *, capture: bool = True) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run([binary, *args], text=True, capture_output=capture, check=True)
    except FileNotFoundError:
        fail(f"no se encontró {binary!r}; instalalo o usá su ruta explícita")
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "sin detalle").strip()
        fail(f"{binary} falló: {detail}")


def media_info(path: Path, ffprobe: str) -> dict:
    result = command(ffprobe, ["-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    return json.loads(result.stdout)


def video_stream(info: dict) -> dict:
    streams = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    if not streams:
        fail("el archivo no contiene una pista de video")
    return streams[0]


def duration(info: dict) -> float:
    value = info.get("format", {}).get("duration")
    if value is None:
        fail("ffprobe no devolvió duración")
    return float(value)


def fps(stream: dict) -> str:
    return stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "desconocido"


def input_paths(values: list[str]) -> list[Path]:
    found: list[Path] = []
    for raw in values:
        path = Path(raw).expanduser().resolve()
        if path.is_file():
            if path.suffix.lower() in VIDEO_EXTENSIONS:
                found.append(path)
        elif path.is_dir():
            found.extend(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS)
        else:
            fail(f"ruta inexistente: {raw}")
    unique = list(dict.fromkeys(found))
    if not unique:
        fail("no se encontraron videos compatibles")
    return unique


def revision_dir(path: Path, output_dir: Path | None = None) -> Path:
    base = output_dir or path.parent / "editados"
    parent = base / "revision"
    parent.mkdir(parents=True, exist_ok=True)
    index = 1
    while True:
        out = parent / (path.stem if index == 1 else f"{path.stem}-{index}")
        try:
            out.mkdir()
            return out
        except FileExistsError:
            index += 1


def inspect(path: Path, ffmpeg: str, ffprobe: str, output_dir: Path | None) -> dict:
    info = media_info(path, ffprobe)
    stream = video_stream(info)
    length = duration(info)
    out = revision_dir(path, output_dir)
    points = sorted({0.0, length * .10, length * .25, length * .50, length * .75, length * .90, max(0, length - .5)})
    frames = []
    for index, point in enumerate(points):
        target = out / f"frame-{index:02d}-{point:.2f}s.png"
        command(ffmpeg, ["-y", "-ss", f"{point:.3f}", "-i", str(path), "-frames:v", "1", "-vf", "scale=1600:-2", str(target)])
        frames.append({"time": round(point, 3), "file": str(target)})
    report = {
        "input": str(path), "duration_seconds": length,
        "width": stream.get("width"), "height": stream.get("height"), "fps": fps(stream),
        "video_codec": stream.get("codec_name"),
        "has_audio": any(s.get("codec_type") == "audio" for s in info.get("streams", [])),
        "frames": frames,
    }
    (out / "metadata.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def parse_crop(value: str, width: int, height: int) -> tuple[int, int, int, int]:
    try:
        x, y, w, h = (int(part) for part in value.split(":"))
    except ValueError:
        fail("--crop debe tener formato x:y:w:h con enteros")
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
        fail(f"--crop queda fuera de {width}x{height}")
    return x, y, w, h


def parse_segment(value: str, length: float) -> tuple[float, float]:
    try:
        start, end = (float(part) for part in value.split(":", 1))
    except ValueError:
        fail("los segmentos deben tener formato inicio:fin en segundos")
    if start < 0 or end <= start or end > length + .01:
        fail(f"segmento inválido {value!r} para duración {length:.3f}s")
    return start, min(end, length)


def safe_output(path: Path) -> Path:
    candidate = path
    index = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}-{index}{path.suffix}")
        index += 1
    return candidate


def process(path: Path, args: argparse.Namespace) -> dict:
    info = media_info(path, args.ffprobe)
    stream = video_stream(info)
    length = duration(info)
    crop = parse_crop(args.crop, int(stream["width"]), int(stream["height"])) if args.crop else None
    if args.keep and (args.start is not None or args.end is not None):
        fail("usá --keep o --start/--end, no ambos")
    if args.keep:
        segments = [parse_segment(value, length) for value in args.keep]
    elif args.start is not None or args.end is not None:
        start, end = args.start or 0.0, args.end if args.end is not None else length
        if start < 0 or end <= start:
            fail("los tiempos deben cumplir 0 <= inicio < fin")
        segments = [parse_segment(f"{start}:{end}", length)]
    else:
        segments = [(0.0, length)]
    has_audio = any(s.get("codec_type") == "audio" for s in info.get("streams", []))
    filters: list[str] = []
    for i, (start, end) in enumerate(segments):
        video = f"[0:v]trim=start={start}:end={end},setpts=PTS-STARTPTS"
        if crop:
            x, y, w, h = crop
            video += f",crop={w}:{h}:{x}:{y}"
        filters.append(video + f"[v{i}]")
        if has_audio:
            filters.append(f"[0:a]atrim=start={start}:end={end},asetpts=PTS-STARTPTS[a{i}]")
    if len(segments) == 1:
        concat_video, concat_audio = "[v0]", "[a0]" if has_audio else None
    elif has_audio:
        filters.append("".join(f"[v{i}][a{i}]" for i in range(len(segments))) + f"concat=n={len(segments)}:v=1:a=1[v][a]")
        concat_video, concat_audio = "[v]", "[a]"
    else:
        filters.append("".join(f"[v{i}]" for i in range(len(segments))) + f"concat=n={len(segments)}:v=1:a=0[v]")
        concat_video, concat_audio = "[v]", None
    out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else path.parent / "editados"
    out_dir.mkdir(parents=True, exist_ok=True)
    output = safe_output(out_dir / f"{path.stem}-limpio.mp4")
    ff_args = ["-n", "-i", str(path), "-filter_complex", ";".join(filters), "-map", concat_video, "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if has_audio:
        ff_args += ["-map", concat_audio, "-c:a", "aac", "-b:a", args.audio_bitrate]
    else:
        ff_args += ["-an"]
    ff_args.append(str(output))
    command(args.ffmpeg, ff_args, capture=False)
    verified = media_info(output, args.ffprobe)
    out_stream = video_stream(verified)
    if not out_stream.get("width") or not out_stream.get("height") or (has_audio and not any(s.get("codec_type") == "audio" for s in verified.get("streams", []))):
        fail(f"la salida no pasó la verificación: {output}")
    report = inspect(output, args.ffmpeg, args.ffprobe, out_dir)
    report.update({"output": str(output), "crop": args.crop, "segments": segments, "audio_preserved": has_audio})
    safe_output(out_dir / f"{output.stem}-resumen.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspecciona y limpia grabaciones locales con FFmpeg")
    sub = parser.add_subparsers(dest="mode", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--input", action="append", required=True, help="archivo o carpeta; puede repetirse")
    common.add_argument("--output-dir")
    common.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    common.add_argument("--ffprobe", default=shutil.which("ffprobe") or "ffprobe")
    inspect_parser = sub.add_parser("inspect", parents=[common])
    inspect_parser.set_defaults(action="inspect")
    process_parser = sub.add_parser("process", parents=[common])
    process_parser.add_argument("--crop")
    process_parser.add_argument("--start", type=float)
    process_parser.add_argument("--end", type=float)
    process_parser.add_argument("--keep", action="append", help="segmento inicio:fin; puede repetirse")
    process_parser.add_argument("--preset", default="medium")
    process_parser.add_argument("--crf", type=int, default=18)
    process_parser.add_argument("--audio-bitrate", default="192k")
    process_parser.set_defaults(action="process")
    args = parser.parse_args()
    paths = input_paths(args.input)
    for path in paths:
        report = inspect(path, args.ffmpeg, args.ffprobe, Path(args.output_dir).resolve() if args.output_dir else None) if args.action == "inspect" else process(path, args)
        print(json.dumps({"input": str(path), "output": report.get("output"), "duration": report.get("duration_seconds"), "dimensions": f"{report.get('width')}x{report.get('height')}", "audio": report.get("has_audio", report.get("audio_preserved"))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        fail("interrumpido")
