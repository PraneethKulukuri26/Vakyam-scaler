"""Tests for pause-aware long-audio splitting and chunked transcription merging."""

import asyncio
import io
import shutil
import wave
from contextlib import asynccontextmanager
from pathlib import Path

import numpy as np
import pytest
from voice_engine.application.audio.dto import IncomingAudioDTO
from voice_engine.application.transcription.dto import TranscriptionRequest
from voice_engine.application.transcription.ports import AudioChunk
from voice_engine.application.transcription.service import TranscriptionService
from voice_engine.domain.audio.entities import AudioInput
from voice_engine.domain.audio.exceptions import UnsupportedAudioFormatError
from voice_engine.domain.audio.value_objects import AudioFormat, AudioStorageRef
from voice_engine.domain.transcription.entities import ProviderTranscript, TranscriptSegment
from voice_engine.domain.transcription.exceptions import (
    ProviderTimeoutError,
    UnsupportedProviderCapabilityError,
)
from voice_engine.domain.transcription.schemas import (
    ProviderCapabilities,
    TranscriptionMode,
    TranscriptionOptions,
)
from voice_engine.infrastructure.audio.chunker import (
    SilenceAwareAudioChunker,
    plan_cuts,
)
from voice_engine.infrastructure.audio.temporary_storage import LocalTemporaryAudioStorage

pytestmark = pytest.mark.unit

RATE = 16_000


def _speech(seconds: float, *, amplitude: float = 0.3, seed: int = 0) -> np.ndarray:
    """Speech-like signal: a modulated tone with a little noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * RATE)) / RATE
    envelope = 0.6 + 0.4 * np.sin(2 * np.pi * 3 * t)
    signal = amplitude * envelope * np.sin(2 * np.pi * 220 * t) + 0.01 * rng.standard_normal(t.size)
    return (signal * 32767).astype(np.int16)


def _silence(seconds: float, *, noise: float = 0.002, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return (noise * rng.standard_normal(int(seconds * RATE)) * 32767).astype(np.int16)


def _ms(sample: int) -> int:
    return sample * 1000 // RATE


# ---------- cut planning ----------


def test_short_audio_is_a_single_chunk() -> None:
    plans = plan_cuts(_speech(10), RATE, max_chunk_ms=27_000)
    assert len(plans) == 1
    assert plans[0].has_speech


def test_cuts_land_inside_pauses_and_respect_limit() -> None:
    # Speech 0-20s, pause 20-21s, speech 21-41s, pause 41-42s, speech 42-60s.
    audio = np.concatenate(
        [_speech(20, seed=2), _silence(1), _speech(20, seed=3), _silence(1), _speech(18, seed=4)]
    )
    plans = plan_cuts(audio, RATE, max_chunk_ms=27_000)

    assert len(plans) == 3
    cuts_ms = [_ms(p.start_sample) for p in plans[1:]]
    assert 20_000 <= cuts_ms[0] <= 21_000
    assert 41_000 <= cuts_ms[1] <= 42_000
    for plan in plans:
        assert _ms(plan.end_sample - plan.start_sample) <= 27_000
    assert plans[0].start_sample == 0 and plans[-1].end_sample == len(audio)


def test_longest_pause_wins_within_window() -> None:
    # A short 0.35s pause at 12s and a long 1.5s pause at 19s: cut at the long one.
    audio = np.concatenate(
        [_speech(12, seed=5), _silence(0.35), _speech(6.65, seed=6), _silence(1.5), _speech(15)]
    )
    plans = plan_cuts(audio, RATE, max_chunk_ms=27_000)
    assert 19_000 <= _ms(plans[1].start_sample) <= 20_500


def test_no_pause_falls_back_to_hard_cut_under_limit() -> None:
    audio = _speech(70, seed=7)
    plans = plan_cuts(audio, RATE, max_chunk_ms=27_000)
    assert len(plans) >= 3
    for plan in plans:
        assert _ms(plan.end_sample - plan.start_sample) <= 27_000


def test_noisy_background_still_finds_pauses() -> None:
    # Louder background noise (busy shop) raises the adaptive threshold.
    audio = np.concatenate([_speech(22, seed=8), _silence(1, noise=0.03), _speech(22, seed=9)])
    noise = (0.03 * np.random.default_rng(10).standard_normal(audio.size) * 32767).astype(np.int16)
    plans = plan_cuts(audio + noise, RATE, max_chunk_ms=27_000)
    assert len(plans) == 2
    assert 22_000 <= _ms(plans[1].start_sample) <= 23_000


def test_silent_stretch_is_marked_without_speech() -> None:
    audio = np.concatenate([_speech(20, seed=11), _silence(30), _speech(5, seed=12)])
    plans = plan_cuts(audio, RATE, max_chunk_ms=27_000)
    assert any(not p.has_speech for p in plans)
    assert plans[0].has_speech and plans[-1].has_speech


# ---------- real splitting into stored files ----------


def _write_wav(path: Path, samples: np.ndarray, *, rate: int = RATE, channels: int = 1) -> int:
    data = samples if channels == 1 else np.repeat(samples, channels)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(data.astype("<i2").tobytes())
    return path.stat().st_size


def _audio_input(path: Path, *, fmt: AudioFormat = AudioFormat.WAV, duration_ms: int) -> AudioInput:
    size = path.stat().st_size
    return AudioInput(
        audio_id="aud_long",
        file_reference=AudioStorageRef(
            storage_id=path.name, location=str(path), file_size_bytes=size, sha256="a" * 64
        ),
        original_filename="family.wav",
        detected_format=fmt,
        mime_type="audio/wav",
        file_size_bytes=size,
        duration_ms=duration_ms,
        sample_rate=RATE,
        channels=1,
        bit_depth=16,
    )


@pytest.mark.parametrize("use_ffmpeg", [False, True])
def test_split_writes_valid_chunks_and_deletes_them(tmp_path: Path, use_ffmpeg: bool) -> None:
    if use_ffmpeg and shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is not installed")
    storage = LocalTemporaryAudioStorage(base_directory=tmp_path)
    source = tmp_path / "aud_source.wav"
    audio = np.concatenate([_speech(20), _silence(1), _speech(20, seed=3)])
    _write_wav(source, audio, channels=2)
    chunker = SilenceAwareAudioChunker(storage=storage, ffmpeg_path=None if use_ffmpeg else "")

    async def run() -> list[str]:
        async with chunker.split(
            _audio_input(source, duration_ms=41_000), max_chunk_ms=27_000
        ) as chunks:
            assert [c.index for c in chunks] == [0, 1]
            paths = [c.audio.file_reference.location for c in chunks]
            for chunk in chunks:
                with wave.open(chunk.audio.file_reference.location, "rb") as handle:
                    assert handle.getnchannels() == 1
                    assert handle.getsampwidth() == 2
                    seconds = handle.getnframes() / handle.getframerate()
                assert seconds <= 27.0
                assert chunk.audio.duration_ms == chunk.end_ms - chunk.start_ms
            assert chunks[0].start_ms == 0 and chunks[1].start_ms == chunks[0].end_ms
            return paths

    paths = asyncio.run(run())
    assert all(not Path(p).exists() for p in paths)


def test_non_wav_without_ffmpeg_is_rejected(tmp_path: Path) -> None:
    storage = LocalTemporaryAudioStorage(base_directory=tmp_path)
    source = tmp_path / "aud_source.mp3"
    source.write_bytes(b"ID3fake")
    chunker = SilenceAwareAudioChunker(storage=storage, ffmpeg_path="")

    async def run() -> None:
        async with chunker.split(
            _audio_input(source, fmt=AudioFormat.MP3, duration_ms=60_000), max_chunk_ms=27_000
        ):
            pass

    with pytest.raises(UnsupportedAudioFormatError):
        asyncio.run(run())


# ---------- service orchestration ----------


def _caps(max_ms: int | None = 30_000) -> ProviderCapabilities:
    return ProviderCapabilities(
        provider_name="fake-stt",
        model="fake-v1",
        supports_auto_language=True,
        supports_segments=True,
        supports_vocabulary_hints=True,
        max_duration_ms=max_ms,
        supported_modes=frozenset({TranscriptionMode.TRANSCRIBE, TranscriptionMode.CODEMIX}),
    )


def _input(duration_ms: int, name: str = "aud_main") -> AudioInput:
    return AudioInput(
        audio_id=name,
        file_reference=AudioStorageRef(
            storage_id=name, location=f"/tmp/{name}", file_size_bytes=100, sha256="a" * 64
        ),
        original_filename="long.wav",
        detected_format=AudioFormat.WAV,
        mime_type="audio/wav",
        file_size_bytes=100,
        duration_ms=duration_ms,
        sample_rate=RATE,
        channels=1,
        bit_depth=16,
    )


class _Ingestor:
    def __init__(self, audio: AudioInput) -> None:
        self._audio = audio

    @asynccontextmanager
    async def ingest_context(self, request: IncomingAudioDTO):
        yield self._audio


class _Chunker:
    def __init__(self, spans: list[tuple[int, int]]) -> None:
        self._spans = spans
        self.max_chunk_ms: int | None = None
        self.cleaned = False

    @asynccontextmanager
    async def split(self, audio: AudioInput, *, max_chunk_ms: int):
        self.max_chunk_ms = max_chunk_ms
        try:
            yield tuple(
                AudioChunk(index=i, start_ms=a, end_ms=b, audio=_input(b - a, f"aud_part{i}"))
                for i, (a, b) in enumerate(self._spans)
            )
        finally:
            self.cleaned = True


class _Provider:
    """Returns per-chunk text; later chunks finish first to prove ordering is preserved."""

    def __init__(self, *, fail_on: str | None = None) -> None:
        self.calls: list[str] = []
        self._fail_on = fail_on
        self.max_in_flight = 0
        self._in_flight = 0

    @property
    def capabilities(self) -> ProviderCapabilities:
        return _caps()

    async def transcribe(
        self, audio: AudioInput, options: TranscriptionOptions | None = None
    ) -> ProviderTranscript:
        self.calls.append(audio.audio_id)
        self._in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self._in_flight)
        try:
            index = int(audio.audio_id.removeprefix("aud_part"))
            await asyncio.sleep(0.03 * (3 - index))
            if audio.audio_id == self._fail_on:
                raise ProviderTimeoutError("slow")
            lang = "te-IN" if index != 1 else "en-IN"
            return ProviderTranscript(
                transcript=f"part{index} " if index != 2 else "   ",
                detected_language=lang,
                language_confidence=0.9,
                segments=(TranscriptSegment(text=f"p{index}", start_ms=100, end_ms=900),),
                provider_name="fake-stt",
                provider_model="fake-v1",
                latency_ms=200,
                request_id=f"req_{index}",
            )
        finally:
            self._in_flight -= 1


def _request(include_segments: bool = True) -> TranscriptionRequest:
    return TranscriptionRequest(
        audio=IncomingAudioDTO(stream=io.BytesIO(b"x"), original_filename="long.wav"),
        mode=TranscriptionMode.CODEMIX,
        include_segments=include_segments,
    )


def test_long_audio_is_split_transcribed_concurrently_and_merged_in_order() -> None:
    chunker = _Chunker([(0, 25_000), (25_000, 29_000), (29_000, 50_000), (50_000, 75_000)])
    provider = _Provider()
    service = TranscriptionService(
        audio_ingestion=_Ingestor(_input(75_000)),
        provider=provider,
        chunker=chunker,
        max_total_duration_ms=300_000,
        chunk_concurrency=2,
    )
    result = asyncio.run(service.transcribe(_request()))

    assert result.transcript == "part0 part1 part3"
    # te-IN covers 71s of audio vs en-IN 4s.
    assert result.detected_language == "te-IN"
    assert result.segments is not None
    assert [s.start_ms for s in result.segments] == [100, 25_100, 29_100, 50_100]
    assert result.provider_latency_ms == 800
    assert chunker.max_chunk_ms == 27_000
    assert chunker.cleaned
    assert provider.max_in_flight == 2
    assert service.capabilities.max_duration_ms == 300_000


def test_short_audio_skips_chunking() -> None:
    chunker = _Chunker([(0, 1)])
    provider = _Provider()
    service = TranscriptionService(
        audio_ingestion=_Ingestor(_input(12_000, "aud_part0")),
        provider=provider,
        chunker=chunker,
        max_total_duration_ms=300_000,
    )
    result = asyncio.run(service.transcribe(_request()))
    assert chunker.max_chunk_ms is None
    assert provider.calls == ["aud_part0"]
    assert result.transcript == "part0 "


def test_chunk_failure_propagates_and_cleans_up() -> None:
    chunker = _Chunker([(0, 25_000), (25_000, 50_000), (50_000, 60_000)])
    service = TranscriptionService(
        audio_ingestion=_Ingestor(_input(60_000)),
        provider=_Provider(fail_on="aud_part1"),
        chunker=chunker,
        max_total_duration_ms=300_000,
    )
    with pytest.raises(ProviderTimeoutError):
        asyncio.run(service.transcribe(_request()))
    assert chunker.cleaned


def test_audio_over_total_limit_is_rejected_before_splitting() -> None:
    chunker = _Chunker([(0, 1)])
    service = TranscriptionService(
        audio_ingestion=_Ingestor(_input(301_000)),
        provider=_Provider(),
        chunker=chunker,
        max_total_duration_ms=300_000,
    )
    with pytest.raises(UnsupportedProviderCapabilityError):
        asyncio.run(service.transcribe(_request()))
    assert chunker.max_chunk_ms is None


def test_without_chunker_long_audio_is_still_rejected() -> None:
    service = TranscriptionService(audio_ingestion=_Ingestor(_input(60_000)), provider=_Provider())
    assert service.capabilities.max_duration_ms == 30_000
    with pytest.raises(UnsupportedProviderCapabilityError):
        asyncio.run(service.transcribe(_request()))
