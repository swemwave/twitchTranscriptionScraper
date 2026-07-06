from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

from transcript_engine import (
    download_twitch_audio,
    safe_filename,
    transcribe_media,
    validate_twitch_url,
)


st.set_page_config(
    page_title="Twitch Transcript",
    page_icon="📝",
    layout="wide",
)

st.title("Twitch Transcript")
st.caption(
    "Paste a Twitch VOD or clip link, or upload a recording. "
    "The transcription runs locally with Whisper."
)

with st.sidebar:
    st.header("Transcription settings")

    model_labels = {
        "Tiny English — fastest": "tiny.en",
        "Base English — fast": "base.en",
        "Small English — recommended": "small.en",
        "Medium English — more accurate, slower": "medium.en",
        "Distil Large v3 — strongest practical option": "distil-large-v3",
    }
    selected_model_label = st.selectbox(
        "Whisper model",
        options=list(model_labels),
        index=2,
        help="The model downloads automatically the first time it is used.",
    )
    model_name = model_labels[selected_model_label]

    device_labels = {
        "Automatic": "auto",
        "CPU — most reliable": "cpu",
        "NVIDIA GPU — CUDA required": "cuda",
    }
    selected_device_label = st.selectbox(
        "Processing device",
        options=list(device_labels),
        index=0,
    )
    device = device_labels[selected_device_label]

    language_label = st.selectbox(
        "Language",
        options=["English", "Auto-detect"],
        index=0,
    )
    language = "en" if language_label == "English" else None

    timestamped_preview = st.checkbox(
        "Show timestamps in transcript",
        value=True,
    )

    st.info(
        "For an RTX 3050 Laptop GPU with 4 GB VRAM, start with Small English. "
        "Automatic mode falls back to CPU when CUDA is unavailable."
    )

source_type = st.radio(
    "Source",
    options=["Twitch VOD or clip", "Upload audio or video"],
    horizontal=True,
)

twitch_url = ""
uploaded_file = None

if source_type == "Twitch VOD or clip":
    twitch_url = st.text_input(
        "Twitch URL",
        placeholder="https://www.twitch.tv/videos/1234567890",
    )
    st.caption(
        "Use a completed VOD or clip. A channel that is currently live must first be "
        "recorded or allowed to become a VOD."
    )
else:
    uploaded_file = st.file_uploader(
        "Recording",
        type=[
            "mp3", "wav", "m4a", "aac", "flac", "ogg", "opus",
            "mp4", "mkv", "mov", "webm", "avi",
        ],
    )

start = st.button(
    "Generate transcript",
    type="primary",
    use_container_width=True,
)

if start:
    progress_bar = st.progress(0.0)
    status_text = st.empty()

    try:
        with tempfile.TemporaryDirectory(prefix="twitch-transcript-") as temp_dir_name:
            temp_dir = Path(temp_dir_name)
            media_path: Path
            title: str
            source_url: str | None

            if source_type == "Twitch VOD or clip":
                validated_url = validate_twitch_url(twitch_url)
                source_url = validated_url

                status_text.write("Reading Twitch VOD information…")

                def download_hook(data: dict) -> None:
                    if data.get("status") == "downloading":
                        downloaded = data.get("downloaded_bytes") or 0
                        total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                        if total:
                            ratio = min(0.30, (downloaded / total) * 0.30)
                            progress_bar.progress(ratio)
                        status_text.write("Downloading the audio track…")
                    elif data.get("status") == "finished":
                        progress_bar.progress(0.30)
                        status_text.write("Audio downloaded. Loading Whisper…")

                media_path, media_info = download_twitch_audio(
                    validated_url,
                    temp_dir,
                    progress_hook=download_hook,
                )
                title = (
                    media_info.get("title")
                    or media_info.get("fulltitle")
                    or f"Twitch_{media_info.get('id', 'transcript')}"
                )

            else:
                if uploaded_file is None:
                    raise ValueError("Choose an audio or video file first.")

                suffix = Path(uploaded_file.name).suffix
                media_path = temp_dir / f"uploaded_media{suffix}"
                media_path.write_bytes(uploaded_file.getbuffer())
                title = Path(uploaded_file.name).stem
                source_url = None
                progress_bar.progress(0.30)
                status_text.write("Recording loaded. Loading Whisper…")

            def transcription_progress(progress: float, message: str) -> None:
                overall = 0.30 + progress * 0.70
                progress_bar.progress(min(1.0, overall))
                status_text.write(message)

            result = transcribe_media(
                media_path,
                model_name=model_name,
                device=device,
                language=language,
                title=title,
                source_url=source_url,
                progress_callback=transcription_progress,
            )

            if not result.segments:
                raise RuntimeError(
                    "No speech was detected. Try another model or check the recording."
                )

            st.session_state["transcript_result"] = result
            st.session_state["timestamped_preview"] = timestamped_preview

            progress_bar.progress(1.0)
            status_text.success("Transcript complete.")

    except Exception as error:
        progress_bar.empty()
        status_text.empty()
        st.error(f"Could not generate the transcript: {error}")

result = st.session_state.get("transcript_result")

if result:
    st.divider()
    st.subheader(result.title)

    duration_minutes = (
        f"{result.duration_seconds / 60:.1f} min"
        if result.duration_seconds is not None
        else "Unknown"
    )
    probability = (
        f"{result.language_probability:.0%}"
        if result.language_probability is not None
        else "Unknown"
    )

    metric_columns = st.columns(4)
    metric_columns[0].metric("Duration", duration_minutes)
    metric_columns[1].metric("Language", result.language.upper())
    metric_columns[2].metric("Language confidence", probability)
    metric_columns[3].metric("Processed on", result.device.upper())

    preview_with_timestamps = st.session_state.get("timestamped_preview", True)
    preview = result.timestamped_text if preview_with_timestamps else result.plain_text

    st.text_area(
        "Transcript",
        value=preview,
        height=500,
    )

    base_name = safe_filename(result.title)
    download_columns = st.columns(4)

    download_columns[0].download_button(
        "Download TXT",
        data=result.timestamped_text,
        file_name=f"{base_name}.txt",
        mime="text/plain",
        use_container_width=True,
        on_click="ignore",
    )
    download_columns[1].download_button(
        "Download SRT",
        data=result.srt,
        file_name=f"{base_name}.srt",
        mime="application/x-subrip",
        use_container_width=True,
        on_click="ignore",
    )
    download_columns[2].download_button(
        "Download VTT",
        data=result.vtt,
        file_name=f"{base_name}.vtt",
        mime="text/vtt",
        use_container_width=True,
        on_click="ignore",
    )
    download_columns[3].download_button(
        "Download JSON",
        data=result.json_text,
        file_name=f"{base_name}.json",
        mime="application/json",
        use_container_width=True,
        on_click="ignore",
    )

st.divider()
st.caption(
    "Only download or transcribe streams you have permission to use. "
    "Subscriber-only, deleted, age-restricted, or region-restricted VODs may require "
    "authorized browser cookies, which this first version does not import."
)
