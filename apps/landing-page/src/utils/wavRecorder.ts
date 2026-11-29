/**
 * Browser 16-bit mono PCM WAV recorder compatible with Vakyam Sarvam STT sync limits.
 */

// Longer recordings are split at pauses on the server (provider limit is 30 s per piece).
export const MAX_RECORDING_DURATION_MS = 180_000;
const TARGET_SAMPLE_RATE = 16_000;

export interface WavRecordingResult {
  blob: Blob;
  durationMs: number;
  filename: string;
}

export interface ActiveWavRecorder {
  stop: () => Promise<WavRecordingResult>;
  cancel: () => void;
}

function downsampleBuffer(
  buffer: Float32Array,
  sourceRate: number,
  targetRate: number,
): Float32Array {
  if (sourceRate <= targetRate) {
    return buffer;
  }
  const ratio = sourceRate / targetRate;
  const outputLength = Math.max(1, Math.round(buffer.length / ratio));
  const result = new Float32Array(outputLength);
  let offsetResult = 0;
  let offsetBuffer = 0;

  while (offsetResult < result.length) {
    const nextOffsetBuffer = Math.min(
      buffer.length,
      Math.round((offsetResult + 1) * ratio),
    );
    let accum = 0;
    let count = 0;
    for (let i = offsetBuffer; i < nextOffsetBuffer; i += 1) {
      accum += buffer[i];
      count += 1;
    }
    result[offsetResult] = count > 0 ? accum / count : 0;
    offsetResult += 1;
    offsetBuffer = nextOffsetBuffer;
  }

  return result;
}

function mergeBuffers(chunks: Float32Array[]): Float32Array {
  const totalLength = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
  const merged = new Float32Array(totalLength);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.length;
  }
  return merged;
}

function writeAscii(view: DataView, offset: number, value: string): void {
  for (let i = 0; i < value.length; i += 1) {
    view.setUint8(offset + i, value.charCodeAt(i));
  }
}

export function encodePcm16Wav(
  chunks: Float32Array[],
  sourceSampleRate: number,
  targetSampleRate = TARGET_SAMPLE_RATE,
): Blob {
  const merged = mergeBuffers(chunks);
  const effectiveRate = sourceSampleRate <= targetSampleRate ? sourceSampleRate : targetSampleRate;
  const samples = downsampleBuffer(merged, sourceSampleRate, effectiveRate);

  const bytesPerSample = 2;
  const dataLength = samples.length * bytesPerSample;
  const buffer = new ArrayBuffer(44 + dataLength);
  const view = new DataView(buffer);

  writeAscii(view, 0, "RIFF");
  view.setUint32(4, 36 + dataLength, true);
  writeAscii(view, 8, "WAVE");
  writeAscii(view, 12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // IEEE PCM = 1
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, effectiveRate, true);
  view.setUint32(28, effectiveRate * bytesPerSample, true);
  view.setUint16(32, bytesPerSample, true);
  view.setUint16(34, 16, true); // 16-bit
  writeAscii(view, 36, "data");
  view.setUint32(40, dataLength, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }

  return new Blob([buffer], { type: "audio/wav" });
}

export async function startWavRecorder(callbacks?: {
  onProgress?: (elapsedMs: number, level: number) => void;
  onAutoStop?: (result: WavRecordingResult) => void;
  maxDurationMs?: number;
}): Promise<ActiveWavRecorder> {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new Error(
      "Microphone capture is unavailable in this browser context. Upload a WAV/MP3/M4A/FLAC file instead.",
    );
  }

  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      echoCancellation: true,
      noiseSuppression: true,
    },
  });

  const AudioCtx =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtx) {
    stream.getTracks().forEach((track) => track.stop());
    throw new Error("Web Audio API is unavailable in this browser.");
  }

  const audioCtx = new AudioCtx();
  if (audioCtx.state === "suspended") {
    await audioCtx.resume();
  }

  const source = audioCtx.createMediaStreamSource(stream);
  const processor = audioCtx.createScriptProcessor(4096, 1, 1);
  const muteGain = audioCtx.createGain();
  muteGain.gain.value = 0;

  const chunks: Float32Array[] = [];
  const startedAt = Date.now();
  const maxDurationMs = callbacks?.maxDurationMs ?? MAX_RECORDING_DURATION_MS;
  let closed = false;

  const cleanup = async (): Promise<void> => {
    window.clearInterval(timerId);
    processor.disconnect();
    source.disconnect();
    muteGain.disconnect();
    stream.getTracks().forEach((track) => track.stop());
    if (audioCtx.state !== "closed") {
      try {
        await audioCtx.close();
      } catch {
        // Ignore close errors if browser already suspended context.
      }
    }
  };

  const finalize = async (): Promise<WavRecordingResult> => {
    if (closed) {
      return {
        blob: new Blob([], { type: "audio/wav" }),
        durationMs: 0,
        filename: "recording.wav",
      };
    }
    closed = true;
    const durationMs = Math.max(100, Date.now() - startedAt);
    const sampleRate = audioCtx.sampleRate || 44100;
    await cleanup();
    const blob = encodePcm16Wav(chunks, sampleRate, TARGET_SAMPLE_RATE);
    const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
    return {
      blob,
      durationMs,
      filename: `vakyam-voice-${stamp}.wav`,
    };
  };

  processor.onaudioprocess = (event: AudioProcessingEvent) => {
    if (closed) return;
    const channelData = event.inputBuffer.getChannelData(0);
    chunks.push(new Float32Array(channelData));

    let peak = 0;
    for (let i = 0; i < channelData.length; i += 16) {
      const abs = Math.abs(channelData[i]);
      if (abs > peak) peak = abs;
    }
    callbacks?.onProgress?.(Date.now() - startedAt, Math.min(1, peak * 1.8));
  };

  source.connect(processor);
  processor.connect(muteGain);
  muteGain.connect(audioCtx.destination);

  const timerId = window.setInterval(() => {
    if (closed) return;
    const elapsed = Date.now() - startedAt;
    callbacks?.onProgress?.(elapsed, 0);
    if (elapsed >= maxDurationMs) {
      void finalize().then((result) => callbacks?.onAutoStop?.(result));
    }
  }, 150);

  return {
    stop: finalize,
    cancel: () => {
      if (closed) return;
      closed = true;
      void cleanup();
    },
  };
}
