# Twitch Transcript

A simple local application that creates transcripts from:

- Completed Twitch VOD links
- Twitch clips
- Uploaded audio or video recordings

It uses `yt-dlp` to retrieve the audio and `faster-whisper` to transcribe it locally.

## Windows setup

1. Install Python 3.10, 3.11, or 3.12 from Python.org.
2. Extract this project.
3. Double-click `setup_windows.bat`.
4. After setup finishes, double-click `run_windows.bat`.
5. Your browser will open the app.

The first transcription with a particular model downloads that model. Later runs reuse the downloaded model.

## Recommended settings for Talha's laptop

Laptop:

- Ryzen 7 6800H
- 16 GB RAM
- NVIDIA RTX 3050 Laptop GPU with 4 GB VRAM

Start with:

- Model: **Small English**
- Device: **Automatic**
- Language: **English**

If CUDA is not configured, Automatic mode will use the CPU.

## Output formats

- TXT: readable transcript with timestamps
- SRT: subtitle file
- VTT: web subtitle file
- JSON: metadata and timestamped segments

## Model guide

| Model | Typical use |
|---|---|
| Tiny English | Quick rough transcript |
| Base English | Faster transcript with acceptable accuracy |
| Small English | Best starting balance |
| Medium English | Better accuracy but slower and heavier |
| Distil Large v3 | Strong accuracy, but usually better on a stronger GPU or CPU with patience |

## Important limitations

- This version supports completed VODs and clips, not an indefinitely running live channel.
- For a currently live stream, record it and upload the recording, or use the completed VOD afterward.
- Deleted, subscriber-only, age-restricted, or region-restricted content may not download.
- The first model load requires an internet connection.
- Speaker identification is not included in this version.
- Use only content you are authorized to download or transcribe.

## Updating Twitch download support

Twitch may change its site. Update `yt-dlp` inside the project environment:

```powershell
.venv\Scripts\activate
python -m pip install --upgrade --pre yt-dlp
```

## GPU note

Current `faster-whisper` GPU execution requires compatible CUDA 12 and cuDNN 9 libraries. CPU mode does not require them. The app's Automatic mode attempts GPU processing and falls back to CPU when needed.
