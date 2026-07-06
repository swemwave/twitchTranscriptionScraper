from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import yt_dlp
from faster_whisper import WhisperModel


TWITCH_HOSTS = {"twitch.tv", "www.twitch.tv", "m.twitch.tv", "clips.twitch.tv"}


@dataclass
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass
class TranscriptResult:
    title: str
    source_url: str | None
    language: str
    language_probability: float | None
    duration_seconds: float | None
    model: str
    device: str
    segments: list[TranscriptSegment]

    @property
    def plain_text(self) -> str:
        return " ".join(segment.text.strip() for segment in self.segments).strip()

    @property
    def timestamped_text(self) -> str:
        return "\n".join(
            f"[{format_timestamp(segment.start, srt=False)}] {segment.text.strip()}"
            for segment in self.segments
        )

    @property
    def srt(self) -> str:
        blocks: list[str] = []
        for index, segment in enumerate(self.segments, start=1):
            blocks.append(
                f"{index}\n"
                f"{format_timestamp(segment.start, srt=True)} --> "
                f"{format_timestamp(segment.end, srt=True)}\n"
                f"{segment.text.strip()}"
            )
        return "\n\n".join(blocks) + ("\n" if blocks else "")

    @property
    def vtt(self) -> str:
        blocks = ["WEBVTT", ""]
        for segment in self.segments:
            start = format_timestamp(segment.start, srt=False, include_hours=True)
            end = format_timestamp(segment.end, srt=False, include_hours=True)
            blocks.extend([f"{start} --> {end}", segment.text.strip(), ""])
        return "\n".join(blocks)

    @property
    def json_text(self) -> str:
        payload = asdict(self)
        payload["plain_text"] = self.plain_text
        return json.dumps(payload, indent=2, ensure_ascii=False)


def format_timestamp(
    seconds: float,
    *,
    srt: bool,
    include_hours: bool = True,
) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1_000)

    separator = "," if srt else "."
    if include_hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}{separator}{millis:03d}"
    total_minutes = hours * 60 + minutes
    return f"{total_minutes:02d}:{secs:02d}{separator}{millis:03d}"


def safe_filename(value: str, fallback: str = "twitch_transcript") -> str:
    cleaned = re.sub(r"[^\w\- ]+", "", value, flags=re.UNICODE).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned[:100] or fallback


def validate_twitch_url(url: str) -> str:
    normalized = url.strip()
    if not normalized:
        raise ValueError("Paste a Twitch VOD or clip URL.")

    parsed = urlparse(normalized)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in TWITCH_HOSTS:
        raise ValueError("Only Twitch VOD and clip URLs are accepted.")

    path = parsed.path.strip("/")
    if not path:
        raise ValueError("Paste a specific Twitch VOD or clip URL, not the Twitch homepage.")

    return normalized


def download_twitch_audio(
    url: str,
    output_dir: Path,
    progress_hook: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[Path, dict[str, Any]]:
    validated_url = validate_twitch_url(url)
    output_dir.mkdir(parents=True, exist_ok=True)

    hooks = [progress_hook] if progress_hook else []
    options: dict[str, Any] = {
        "format": "bestaudio/best",
        "outtmpl": str(output_dir / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
        "progress_hooks": hooks,
    }

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(validated_url, download=False)

        if info.get("is_live"):
            raise ValueError(
                "This URL is currently live. Use the finished Twitch VOD, "
                "or record the stream and upload the recording."
            )

        if info.get("_type") == "playlist":
            raise ValueError("Paste one specific Twitch VOD or clip URL.")

        info = ydl.extract_info(validated_url, download=True)

    requested = info.get("requested_downloads") or []
    candidates: list[Path] = []

    for item in requested:
        filepath = item.get("filepath")
        if filepath:
            candidates.append(Path(filepath))

    filename = info.get("_filename")
    if filename:
        candidates.append(Path(filename))

    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate, info

    downloaded_files = sorted(
        (path for path in output_dir.iterdir() if path.is_file()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not downloaded_files:
        raise RuntimeError("The Twitch audio download completed, but no media file was found.")

    return downloaded_files[0], info


def _load_model(model_name: str, device: str) -> tuple[WhisperModel, str, str]:
    if device == "cpu":
        return WhisperModel(model_name, device="cpu", compute_type="int8"), "cpu", "int8"

    if device == "cuda":
        return (
            WhisperModel(model_name, device="cuda", compute_type="int8_float16"),
            "cuda",
            "int8_float16",
        )

    # Automatic: try NVIDIA GPU first, then use the reliable CPU path.
    try:
        model = WhisperModel(model_name, device="cuda", compute_type="int8_float16")
        return model, "cuda", "int8_float16"
    except Exception:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
        return model, "cpu", "int8"


def transcribe_media(
    media_path: Path,
    *,
    model_name: str,
    device: str,
    language: str | None,
    title: str,
    source_url: str | None,
    progress_callback: Callable[[float, str], None] | None = None,
) -> TranscriptResult:
    if not media_path.exists():
        raise FileNotFoundError(f"Media file not found: {media_path}")

    model, actual_device, _compute_type = _load_model(model_name, device)

    transcription_options: dict[str, Any] = {
        "beam_size": 5,
        "vad_filter": True,
        "condition_on_previous_text": True,
    }
    if language:
        transcription_options["language"] = language

    try:
        segment_generator, info = model.transcribe(str(media_path), **transcription_options)
        duration = getattr(info, "duration", None)
        segments: list[TranscriptSegment] = []

        for segment in segment_generator:
            item = TranscriptSegment(
                start=float(segment.start),
                end=float(segment.end),
                text=segment.text.strip(),
            )
            if item.text:
                segments.append(item)

            if progress_callback and duration:
                progress = min(1.0, item.end / float(duration))
                progress_callback(progress, f"Transcribing {progress:.0%}")

    except Exception:
        # Automatic GPU detection can succeed before a missing CUDA runtime library
        # is encountered during inference. Retry on CPU in that situation.
        if device == "auto" and actual_device == "cuda":
            model = WhisperModel(model_name, device="cpu", compute_type="int8")
            actual_device = "cpu"
            segment_generator, info = model.transcribe(str(media_path), **transcription_options)
            duration = getattr(info, "duration", None)
            segments = []
            for segment in segment_generator:
                item = TranscriptSegment(
                    start=float(segment.start),
                    end=float(segment.end),
                    text=segment.text.strip(),
                )
                if item.text:
                    segments.append(item)
                if progress_callback and duration:
                    progress = min(1.0, item.end / float(duration))
                    progress_callback(progress, f"Transcribing {progress:.0%}")
        else:
            raise

    detected_language = getattr(info, "language", None) or language or "unknown"
    probability = getattr(info, "language_probability", None)
    duration = getattr(info, "duration", None)

    return TranscriptResult(
        title=title,
        source_url=source_url,
        language=detected_language,
        language_probability=float(probability) if probability is not None else None,
        duration_seconds=float(duration) if duration is not None else None,
        model=model_name,
        device=actual_device,
        segments=segments,
    )
