"""Audio metadata extraction using Python stdlib wave and Mutagen."""

import wave
from pathlib import Path

from mutagen import MutagenError
from mutagen.flac import FLAC
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4
from mutagen.wave import WAVE

from voice_engine.domain.audio.exceptions import (
    CorruptAudioError,
    MetadataExtractionError,
)
from voice_engine.domain.audio.value_objects import (
    AudioFormat,
    AudioMetadata,
    AudioStorageRef,
)


class MutagenMetadataExtractor:
    """Extracts reliable audio stream properties without modifying source audio."""

    def extract(self, ref: AudioStorageRef, detected_format: AudioFormat) -> AudioMetadata:
        """Parse audio headers for duration, sample rate, channels, and optional bit depth."""
        path = Path(ref.location)
        try:
            if detected_format == AudioFormat.WAV:
                return self._extract_wav(path)
            if detected_format == AudioFormat.MP3:
                return self._extract_mp3(path)
            if detected_format == AudioFormat.M4A:
                return self._extract_m4a(path)
            if detected_format == AudioFormat.FLAC:
                return self._extract_flac(path)
        except CorruptAudioError:
            raise
        except (wave.Error, EOFError, MutagenError, ValueError) as exc:
            raise CorruptAudioError(
                f"Malformed or corrupt {detected_format.value.upper()} audio stream."
            ) from exc
        except OSError as exc:
            raise MetadataExtractionError(
                "Unable to read stored audio during metadata extraction."
            ) from exc
        except Exception as exc:
            raise MetadataExtractionError(
                "Unexpected failure during audio metadata extraction."
            ) from exc

        raise MetadataExtractionError(
            f"No metadata extractor registered for '{detected_format.value}'."
        )

    def _extract_wav(self, path: Path) -> AudioMetadata:
        try:
            with wave.open(str(path), "rb") as wav_file:
                channels = wav_file.getnchannels()
                sample_rate = wav_file.getframerate()
                sample_width = wav_file.getsampwidth()
                frame_count = wav_file.getnframes()
        except wave.Error:
            # Fallback to mutagen WAVE for non-PCM WAV variants (e.g. IEEE float)
            parsed = WAVE(str(path))
            return self._build_metadata_from_mutagen(parsed.info, format_name="WAV")

        if sample_rate <= 0 or channels <= 0 or frame_count <= 0 or sample_width <= 0:
            raise CorruptAudioError("WAV header contains invalid or zero stream parameters.")

        duration_ms = max(1, round((frame_count / sample_rate) * 1000))
        return AudioMetadata(
            duration_ms=duration_ms,
            sample_rate=sample_rate,
            channels=channels,
            bit_depth=sample_width * 8,
        )

    def _extract_mp3(self, path: Path) -> AudioMetadata:
        parsed = MP3(str(path))
        # MPEG frames do not define PCM bit depth; keep explicitly None.
        return self._build_metadata_from_mutagen(
            parsed.info, format_name="MP3", include_bit_depth=False
        )

    def _extract_m4a(self, path: Path) -> AudioMetadata:
        parsed = MP4(str(path))
        return self._build_metadata_from_mutagen(parsed.info, format_name="M4A")

    def _extract_flac(self, path: Path) -> AudioMetadata:
        parsed = FLAC(str(path))
        return self._build_metadata_from_mutagen(parsed.info, format_name="FLAC")

    @staticmethod
    def _build_metadata_from_mutagen(
        info: object,
        *,
        format_name: str,
        include_bit_depth: bool = True,
    ) -> AudioMetadata:
        if info is None:
            raise CorruptAudioError(f"Missing stream info in {format_name} audio.")

        length = getattr(info, "length", None)
        sample_rate = getattr(info, "sample_rate", None)
        channels = getattr(info, "channels", None)
        bits_per_sample = getattr(info, "bits_per_sample", None) if include_bit_depth else None

        if not length or length <= 0 or not sample_rate or sample_rate <= 0:
            raise CorruptAudioError(
                f"{format_name} stream reports invalid duration or sample rate."
            )
        if not channels or channels <= 0:
            raise CorruptAudioError(f"{format_name} stream reports invalid channel count.")

        bit_depth = int(bits_per_sample) if bits_per_sample and int(bits_per_sample) > 0 else None
        return AudioMetadata(
            duration_ms=max(1, round(float(length) * 1000)),
            sample_rate=int(sample_rate),
            channels=int(channels),
            bit_depth=bit_depth,
        )
