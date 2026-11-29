"""Small pure-Python synthetic audio fixture builders for Phase 2 tests."""

import io
import struct
import wave


def build_wav_bytes(
    *,
    sample_rate: int = 16000,
    channels: int = 1,
    sample_width: int = 2,
    duration_seconds: float = 0.5,
) -> bytes:
    """Create a valid PCM WAV byte buffer."""
    frame_count = int(sample_rate * duration_seconds)
    pcm_data = b"\x00" * (frame_count * channels * sample_width)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_data)
    return buf.getvalue()


def build_mp3_bytes(*, frame_count: int = 10) -> bytes:
    """Create minimal valid MPEG1 Layer-III frames (128 kbps, 44100 Hz, mono)."""
    # Header: 0xFF 0xFB (MPEG1, Layer III, no CRC), 0x90 (128 kbps, 44100 Hz), 0xC0 (mono)
    header = bytes([0xFF, 0xFB, 0x90, 0xC0])
    # Frame size = int(144 * 128000 / 44100) = 417 bytes
    frame = header + (b"\x00" * (417 - 4))
    return frame * frame_count


def build_flac_bytes(
    *,
    sample_rate: int = 16000,
    channels: int = 1,
    bits_per_sample: int = 16,
    duration_seconds: float = 1.0,
) -> bytes:
    """Create a minimal valid FLAC byte buffer containing a STREAMINFO metadata block."""
    total_samples = int(sample_rate * duration_seconds)
    # Pack 64-bit field:
    # 20 bits sample_rate | 3 bits (channels-1) | 5 bits (bps-1) | 36 bits total_samples
    packed = (
        ((sample_rate & 0xFFFFF) << 44)
        | (((channels - 1) & 0x7) << 41)
        | (((bits_per_sample - 1) & 0x1F) << 36)
        | (total_samples & 0xFFFFFFFFF)
    )
    streaminfo = (
        struct.pack(">HH", 4096, 4096)  # min/max block size
        + b"\x00\x00\x10"  # min frame size (16)
        + b"\x00\x00\x10"  # max frame size (16)
        + struct.pack(">Q", packed)
        + (b"\x00" * 16)  # MD5
    )
    assert len(streaminfo) == 34
    block_header = struct.pack(">I", 0x80000000 | len(streaminfo))  # is_last=1, type=0
    return b"fLaC" + block_header + streaminfo


def _mp4_box(box_type: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", 8 + len(payload)) + box_type + payload


def _mp4_full_box(box_type: bytes, version: int, flags: int, payload: bytes) -> bytes:
    header = struct.pack(">I", (version << 24) | (flags & 0xFFFFFF))
    return _mp4_box(box_type, header + payload)


def build_m4a_bytes(
    *,
    sample_rate: int = 16000,
    channels: int = 1,
    duration_seconds: float = 1.0,
) -> bytes:
    """Create a minimal valid ISO BMFF M4A container parseable by Mutagen MP4."""
    ftyp = _mp4_box(b"ftyp", b"M4A " + struct.pack(">I", 0) + b"M4A mp42isom")

    timescale = sample_rate
    duration_units = int(timescale * duration_seconds)

    mvhd_payload = (
        struct.pack(">IIII", 0, 0, timescale, duration_units)
        + struct.pack(">IH", 0x00010000, 0x0100)  # rate 1.0, volume 1.0
        + (b"\x00" * 10)
        + struct.pack(">9I", 0x00010000, 0, 0, 0, 0x00010000, 0, 0, 0, 0x40000000)
        + (b"\x00" * 24)
        + struct.pack(">I", 2)
    )
    mvhd = _mp4_full_box(b"mvhd", 0, 0, mvhd_payload)

    tkhd_payload = (
        struct.pack(">IIIII", 0, 0, 1, 0, duration_units)
        + (b"\x00" * 8)
        + struct.pack(">HHHH", 0, 0, 0x0100, 0)
        + struct.pack(">9I", 0x00010000, 0, 0, 0, 0x00010000, 0, 0, 0, 0x40000000)
        + struct.pack(">II", 0, 0)
    )
    tkhd = _mp4_full_box(b"tkhd", 0, 1, tkhd_payload)

    mdhd = _mp4_full_box(
        b"mdhd",
        0,
        0,
        struct.pack(">IIIIHH", 0, 0, timescale, duration_units, 0x55C4, 0),
    )
    hdlr = _mp4_full_box(b"hdlr", 0, 0, b"\x00" * 4 + b"soun" + (b"\x00" * 12) + b"Sound\x00")
    smhd = _mp4_full_box(b"smhd", 0, 0, b"\x00\x00\x00\x00")
    dref = _mp4_full_box(b"dref", 0, 0, struct.pack(">I", 1) + _mp4_full_box(b"url ", 0, 1, b""))
    dinf = _mp4_box(b"dinf", dref)

    mp4a_payload = (
        (b"\x00" * 6)
        + struct.pack(">H", 1)  # data_reference_index
        + (b"\x00" * 8)  # reserved
        + struct.pack(">HHHH", channels, 16, 0, 0)
        + struct.pack(">I", sample_rate << 16)
        + _mp4_box(b"free", b"")
    )
    mp4a = _mp4_box(b"mp4a", mp4a_payload)
    stsd = _mp4_full_box(b"stsd", 0, 0, struct.pack(">I", 1) + mp4a)
    stts = _mp4_full_box(b"stts", 0, 0, struct.pack(">I", 0))
    stsc = _mp4_full_box(b"stsc", 0, 0, struct.pack(">I", 0))
    stsz = _mp4_full_box(b"stsz", 0, 0, struct.pack(">II", 0, 0))
    stco = _mp4_full_box(b"stco", 0, 0, struct.pack(">I", 0))
    stbl = _mp4_box(b"stbl", stsd + stts + stsc + stsz + stco)
    minf = _mp4_box(b"minf", smhd + dinf + stbl)
    mdia = _mp4_box(b"mdia", mdhd + hdlr + minf)
    trak = _mp4_box(b"trak", tkhd + mdia)
    moov = _mp4_box(b"moov", mvhd + trak)

    return ftyp + moov
