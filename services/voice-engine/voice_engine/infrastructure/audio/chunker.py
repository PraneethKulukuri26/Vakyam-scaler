"""Pause-aware splitting of long recordings into provider-sized WAV chunks.

Audio is decoded to 16 kHz mono PCM (FFmpeg for any format, stdlib ``wave`` as a fallback
for PCM WAV), loudness is measured in short frames, and cuts are placed inside the longest
quiet stretch near each chunk boundary so words are not split.
"""

import asyncio
import io
import logging
import shutil
import wave
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import numpy as np

from voice_engine.application.transcription.ports import AudioChunk
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.audio.exceptions import CorruptAudioError, UnsupportedAudioFormatError
from voice_engine.domain.audio.value_objects import AudioFormat, AudioStorageRef
from voice_engine.infrastructure.audio.temporary_storage import LocalTemporaryAudioStorage

logger = logging.getLogger(__name__)

TARGET_SAMPLE_RATE = 16_000
FRAME_MS = 20
MIN_SILENCE_MS = 300
# Never let a chunk be shorter than this unless it is the final remainder.
MIN_CHUNK_MS = 8_000
# Floor for the silence threshold, so a very clean recording still finds pauses.
SILENCE_FLOOR_DBFS = -55.0
# How far above the recording's own background noise a frame may be and still count as quiet.
NOISE_MARGIN_DB = 8.0
# A chunk with less speech than this fraction is treated as silence and skipped.
MIN_SPEECH_FRACTION = 0.02


@dataclass(frozen=True)
class CutPlan:
    """Sample ranges for each chunk plus whether it contains any speech."""

    start_sample: int
    end_sample: int
    has_speech: bool


def frame_levels_dbfs(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    """Return per-frame RMS loudness in dBFS for int16 mono samples."""
    frame_len = max(1, sample_rate * FRAME_MS // 1000)
    usable = (len(samples) // frame_len) * frame_len
    if usable == 0:
        return np.array([-120.0])
    frames = samples[:usable].astype(np.float64).reshape(-1, frame_len) / 32768.0
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    return 20.0 * np.log10(np.maximum(rms, 1e-6))


def silence_threshold_dbfs(levels: np.ndarray) -> float:
    """Adaptive threshold: a margin above this recording's noise floor, never below a floor."""
    noise_floor = float(np.percentile(levels, 10))
    median = float(np.percentile(levels, 50))
    threshold = max(noise_floor + NOISE_MARGIN_DB, SILENCE_FLOOR_DBFS)
    # In recordings that are mostly speech, keep the threshold below typical speech.
    return min(threshold, median - 1.0) if median > noise_floor + 1.0 else threshold


def _silent_runs(quiet: np.ndarray, min_frames: int) -> list[tuple[int, int]]:
    """Return [start, end) frame ranges of consecutive quiet frames at least `min_frames` long."""
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for i, is_quiet in enumerate(quiet):
        if is_quiet and start is None:
            start = i
        elif not is_quiet and start is not None:
            if i - start >= min_frames:
                runs.append((start, i))
            start = None
    if start is not None and len(quiet) - start >= min_frames:
        runs.append((start, len(quiet)))
    return runs


def plan_cuts(samples: np.ndarray, sample_rate: int, *, max_chunk_ms: int) -> list[CutPlan]:
    """Choose pause-aligned chunk boundaries so no chunk exceeds `max_chunk_ms`."""
    total = len(samples)
    if total == 0:
        return []
    frame_len = max(1, sample_rate * FRAME_MS // 1000)
    levels = frame_levels_dbfs(samples, sample_rate)
    threshold = silence_threshold_dbfs(levels)
    quiet = levels < threshold
    runs = _silent_runs(quiet, max(1, MIN_SILENCE_MS // FRAME_MS))

    max_frames = max(1, max_chunk_ms // FRAME_MS)
    min_frames = min(max_frames - 1, max(1, MIN_CHUNK_MS // FRAME_MS))
    total_frames = len(levels)

    cut_frames: list[int] = []
    pos = 0
    while total_frames - pos > max_frames:
        lo, hi = pos + min_frames, pos + max_frames
        # Prefer the longest quiet stretch in the window; ties go to the quietest one.
        best: tuple[int, float, int] | None = None
        for run_start, run_end in runs:
            a, b = max(run_start, lo), min(run_end, hi)
            if b - a <= 0:
                continue
            mean_db = float(np.mean(levels[a:b]))
            candidate = (b - a, -mean_db, (a + b) // 2)
            if best is None or candidate[:2] > best[:2]:
                best = candidate
        if best is not None:
            cut = best[2]
        else:
            # No pause long enough: cut at the quietest single frame in the window.
            cut = lo + int(np.argmin(levels[lo:hi]))
        cut = min(max(cut, pos + 1), hi)
        cut_frames.append(cut)
        pos = cut

    boundaries = [0, *[c * frame_len for c in cut_frames], total]
    plans: list[CutPlan] = []
    for start, end in zip(boundaries[:-1], boundaries[1:], strict=True):
        f0, f1 = start // frame_len, max(start // frame_len + 1, end // frame_len)
        loud = ~quiet[f0:f1]
        has_speech = bool(loud.size) and float(np.mean(loud)) >= MIN_SPEECH_FRACTION
        plans.append(CutPlan(start_sample=start, end_sample=end, has_speech=has_speech))
    return plans


def encode_wav(samples: np.ndarray, sample_rate: int) -> bytes:
    """Encode int16 mono samples as a PCM WAV file."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(samples.astype("<i2").tobytes())
    return buffer.getvalue()


class SilenceAwareAudioChunker:
    """`AudioChunker` writing chunks into the same temporary storage the provider reads."""

    def __init__(
        self,
        *,
        storage: LocalTemporaryAudioStorage,
        ffmpeg_path: str | None = None,
        decode_timeout_seconds: float = 30.0,
    ) -> None:
        self._storage = storage
        self._ffmpeg = ffmpeg_path if ffmpeg_path is not None else shutil.which("ffmpeg")
        self._decode_timeout_seconds = decode_timeout_seconds

    @property
    def has_ffmpeg(self) -> bool:
        """True when FFmpeg is available for decoding non-WAV formats."""
        return bool(self._ffmpeg)

    async def _decode_ffmpeg(self, path: str) -> tuple[np.ndarray, int]:
        assert self._ffmpeg is not None
        proc = await asyncio.create_subprocess_exec(
            self._ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-i",
            path,
            "-ac",
            "1",
            "-ar",
            str(TARGET_SAMPLE_RATE),
            "-f",
            "s16le",
            "-",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=self._decode_timeout_seconds
            )
        except (TimeoutError, asyncio.CancelledError):
            proc.kill()
            await proc.wait()
            raise
        if proc.returncode != 0 or not stdout:
            logger.warning(
                "ffmpeg_decode_failed returncode=%s stderr=%s",
                proc.returncode,
                stderr.decode("utf-8", "replace")[:300],
            )
            raise CorruptAudioError("Audio could not be decoded for splitting.")
        return np.frombuffer(stdout, dtype="<i2").copy(), TARGET_SAMPLE_RATE

    @staticmethod
    def _decode_wav(path: str) -> tuple[np.ndarray, int]:
        try:
            with wave.open(path, "rb") as handle:
                if handle.getsampwidth() != 2:
                    raise UnsupportedAudioFormatError(
                        "Only 16-bit PCM WAV can be split without FFmpeg."
                    )
                channels = handle.getnchannels()
                rate = handle.getframerate()
                raw = handle.readframes(handle.getnframes())
        except wave.Error as exc:
            raise CorruptAudioError("WAV audio could not be read for splitting.") from exc
        samples = np.frombuffer(raw, dtype="<i2")
        if channels > 1:
            samples = samples.reshape(-1, channels).mean(axis=1).astype("<i2")
        return samples.copy(), rate

    async def decode(self, audio: AudioInput) -> tuple[np.ndarray, int]:
        """Decode the stored audio into int16 mono samples and their sample rate."""
        path = audio.file_reference.location
        if self._ffmpeg:
            return await self._decode_ffmpeg(path)
        if audio.detected_format != AudioFormat.WAV:
            raise UnsupportedAudioFormatError(
                "Recordings longer than the provider limit must be WAV unless FFmpeg is installed."
            )
        return await asyncio.to_thread(self._decode_wav, path)

    @asynccontextmanager
    async def split(
        self,
        audio: AudioInput,
        *,
        max_chunk_ms: int,
    ) -> AsyncIterator[tuple[AudioChunk, ...]]:
        """Yield pause-aligned WAV chunks and always delete them afterwards."""
        samples, rate = await self.decode(audio)
        plans = await asyncio.to_thread(plan_cuts, samples, rate, max_chunk_ms=max_chunk_ms)
        refs: list[AudioStorageRef] = []
        stem = Path(audio.original_filename).stem or "audio"
        try:
            chunks: list[AudioChunk] = []
            for index, plan in enumerate(plans):
                if not plan.has_speech:
                    continue
                piece = samples[plan.start_sample : plan.end_sample]
                data = encode_wav(piece, rate)
                ref = await self._storage.save_stream(
                    io.BytesIO(data), suffix=".wav", max_bytes=len(data) + 1
                )
                refs.append(ref)
                start_ms = plan.start_sample * 1000 // rate
                end_ms = plan.end_sample * 1000 // rate
                chunks.append(
                    AudioChunk(
                        index=index,
                        start_ms=start_ms,
                        end_ms=end_ms,
                        audio=AudioInput(
                            audio_id=f"aud_chunk_{uuid4().hex}",
                            file_reference=ref,
                            original_filename=f"{stem}-part{index + 1}.wav",
                            detected_format=AudioFormat.WAV,
                            mime_type="audio/wav",
                            file_size_bytes=ref.file_size_bytes,
                            duration_ms=max(1, end_ms - start_ms),
                            sample_rate=rate,
                            channels=1,
                            bit_depth=16,
                        ),
                    )
                )
            logger.info(
                "audio_split total_ms=%d chunks=%d skipped_silent=%d",
                len(samples) * 1000 // max(rate, 1),
                len(chunks),
                len(plans) - len(chunks),
            )
            yield tuple(chunks)
        finally:
            for ref in refs:
                try:
                    await self._storage.delete(ref)
                except Exception:  # noqa: BLE001 - cleanup must not mask the real error
                    logger.warning("audio_chunk_cleanup_failed storage_id=%s", ref.storage_id)
