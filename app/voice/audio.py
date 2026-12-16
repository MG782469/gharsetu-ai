"""Voice in/out: any voice note -> 16 kHz mono WAV -> Prisma STT; reply text -> Timbre TTS."""
from __future__ import annotations

import io
import shutil
import subprocess
import wave

from app.voice import prisma, timbre

MAX_SECONDS = 30.0
MIN_SECONDS = 0.3
TARGET_RATE = 16000


class AudioError(Exception):
    """reason: unsupported | too_long | too_short | silent | mock | service"""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _ffmpeg() -> str | None:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _wav_info(data: bytes) -> tuple[int, int, int, bytes] | None:
    try:
        with wave.open(io.BytesIO(data)) as w:
            return w.getnchannels(), w.getsampwidth(), w.getframerate(), w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        return None


def to_wav16k(data: bytes, mime: str) -> tuple[bytes, float]:
    info = _wav_info(data)
    if info and info[0] == 1 and info[1] == 2 and info[2] == TARGET_RATE:
        out = data  # the web chat already records 16 kHz mono WAV
    else:
        exe = _ffmpeg()
        if not exe:
            raise AudioError("unsupported")
        try:
            proc = subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
                                   "-t", str(MAX_SECONDS + 1), "-ac", "1", "-ar", str(TARGET_RATE),
                                   "-sample_fmt", "s16", "-f", "wav", "pipe:1"],
                                  input=data, capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            raise AudioError("unsupported")
        if proc.returncode != 0 or not proc.stdout:
            raise AudioError("unsupported")
        out = _fix_header(proc.stdout)
    info = _wav_info(out)
    if not info:
        raise AudioError("unsupported")
    seconds = len(info[3]) / float(2 * info[2])
    if seconds > MAX_SECONDS:
        raise AudioError("too_long")
    if seconds < MIN_SECONDS:
        raise AudioError("too_short")
    if not any(info[3]):
        raise AudioError("silent")
    return out, seconds


def _fix_header(raw: bytes) -> bytes:
    """ffmpeg writing to a pipe cannot seek back to fill in sizes; rewrite a clean WAV."""
    i = raw.find(b"data")
    if i < 0:
        return raw
    pcm = raw[i + 8:]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TARGET_RATE)
        w.writeframes(pcm[: len(pcm) - len(pcm) % 2])
    return buf.getvalue()


def voice_mode(settings) -> str:
    """Which ear listens: Gnani Prisma when its key is live, else Gemini when a key exists, else none."""
    if settings.GNANI_MODE == "live" and settings.GNANI_API_KEY:
        return "gnani"
    if any(getattr(settings, k, "") for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3")):
        return "gemini"
    return "mock"


def transcribe_audio(data: bytes, mime: str, settings, transport=None, llm=None, *, profile=None, denoise=False, timeout=35) -> str:
    gnani = settings.GNANI_MODE == "live" and settings.GNANI_API_KEY and profile != "gemini"
    if not gnani and (llm is None or not hasattr(llm, "transcribe")):
        raise AudioError("mock")
    wav, _ = to_wav16k(data, mime)  # length checks run before any service hears it
    if denoise:
        wav = reduce_background(wav)
    if not gnani:
        got = llm.transcribe(wav, "audio/wav")
        if got is None:
            raise AudioError("service")
        if got[0] != "ok" or not got[1].strip():
            raise AudioError("silent")
        return got[1].strip()
    try:
        return prisma.transcribe(wav, "voice.wav", "audio/wav", settings.GNANI_API_KEY, max_chars=500,
                                 transport=transport, profile=profile, timeout=timeout)
    except prisma.NothingHeard:
        raise AudioError("silent")
    except prisma.PrismaError:
        raise AudioError("too_long")
    except Exception:
        raise AudioError("service")


def speak(text: str, settings, transport=None) -> bytes | None:
    if settings.GNANI_MODE != "live" or not settings.GNANI_API_KEY or not text.strip():
        return None
    return timbre.synthesize(text[:900], settings.GNANI_API_KEY, transport=transport)


def to_mp3(wav: bytes) -> bytes | None:
    """WhatsApp cannot play WAV; MP3 plays on WhatsApp and in every browser."""
    exe = _ffmpeg()
    if not exe:
        return None
    try:
        proc = subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-ac", "1",
                               "-b:a", "48k", "-f", "mp3", "pipe:1"], input=wav, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 and proc.stdout else None


def reduce_background(wav: bytes) -> bytes:
    """Optional noise suppression for a validated mono voice clip. Avoid changing clean audio."""
    exe = _ffmpeg()
    if not exe:
        raise AudioError("filter")
    try:
        p = subprocess.run([exe, "-loglevel", "error", "-f", "wav", "-i", "pipe:0", "-af",
                            "highpass=f=95,afftdn=nr=10:nf=-32:tn=1,adelay=250,apad=pad_dur=0.45",
                            "-t", str(MAX_SECONDS), "-ar", "16000", "-ac", "1", "-f", "wav", "pipe:1"],
                           input=wav, capture_output=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioError("filter") from exc
    if p.returncode or not p.stdout:
        raise AudioError("filter")
    return _fix_header(p.stdout)
