import { useEffect, useRef, useState } from "react";
import { Camera, FileSpreadsheet, Keyboard, Loader2, Mic, Square } from "lucide-react";
import type { ImportLabels } from "../../data/importLabels";
import { ApiError } from "../../services/authApi";
import { apiDesignFormByVoice, apiImportFormTemplate } from "../../services/formsApi";
import type { StoredTemplateInfo } from "../../types/forms";
import { startWavRecorder, type ActiveWavRecorder } from "../../utils/wavRecorder";

type Busy = "voice" | "document" | "xlsform" | null;

interface NewFormOptionsProps {
  token: string;
  il: ImportLabels;
  /** A draft was created; the caller opens the review screen. */
  onCreated: (template: StoredTemplateInfo) => void;
}

/** Three ways to make a form for the library: speak it, photograph a paper form, or upload XLSForm. */
export function NewFormOptions({ token, il, onCreated }: NewFormOptionsProps) {
  const recorderRef = useRef<ActiveWavRecorder | null>(null);
  const photoInput = useRef<HTMLInputElement>(null);
  const xlsInput = useRef<HTMLInputElement>(null);
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState("");
  const [typing, setTyping] = useState(false);
  const [text, setText] = useState("");

  useEffect(() => () => void recorderRef.current?.stop().catch(() => {}), []);

  const run = async (kind: Exclude<Busy, null>, action: () => Promise<{ template: StoredTemplateInfo }>) => {
    setBusy(kind);
    setError("");
    try {
      const res = await action();
      setText("");
      setTyping(false);
      onCreated(res.template);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(null);
    }
  };

  const sendRecording = (blob: Blob, filename: string) => {
    if (blob.size <= 44) return;
    void run("voice", () => apiDesignFormByVoice(token, { audio: blob, filename }));
  };

  const toggleRecording = async () => {
    const active = recorderRef.current;
    if (active) {
      recorderRef.current = null;
      setRecording(false);
      const result = await active.stop();
      sendRecording(result.blob, result.filename);
      return;
    }
    setError("");
    try {
      recorderRef.current = await startWavRecorder({
        onProgress: (ms) => setElapsed(ms),
        onAutoStop: (result) => {
          recorderRef.current = null;
          setRecording(false);
          sendRecording(result.blob, result.filename);
        },
      });
      setElapsed(0);
      setRecording(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Microphone is not available.");
    }
  };

  if (busy) {
    return (
      <div className="flex items-center gap-4 rounded-2xl border border-brand-200 bg-brand-50/50 p-4" role="status">
        <Loader2 className="h-8 w-8 shrink-0 animate-spin text-brand-600" />
        <span>
          <span className="indic-script block text-lg font-bold text-earth-900">
            {busy === "voice" ? il.designing : il.reading}
          </span>
          <span className="indic-script block text-sm text-earth-500">{il.readingHint}</span>
        </span>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="rounded-2xl border border-earth-200 bg-white p-4">
        <button
          type="button"
          onClick={() => void toggleRecording()}
          className={`flex h-16 w-full items-center justify-center gap-3 rounded-full text-white transition-transform active:scale-[0.98] ${recording ? "bg-sindoor-600 " : "bg-brand-600 "}`}
        >
          {recording ? <Square className="h-5 w-5 fill-current" /> : <Mic className="h-7 w-7" />}
          <span className="indic-script text-lg font-bold">
            {recording ? `${il.listening} · ${Math.ceil(elapsed / 1000)}s` : il.speakForm}
          </span>
        </button>
        <p className="indic-script mt-2 text-center text-sm text-earth-600">{il.speakFormHint}</p>
        <p className="indic-script mt-1 text-center text-xs text-earth-400">{il.speakExample}</p>

        {typing ? (
          <div className="mt-3 space-y-2">
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={3}
              placeholder={il.describePlaceholder}
              className="indic-script w-full rounded-xl border border-earth-200 bg-white px-3 py-2 text-sm text-earth-900 focus:border-brand-500 focus:outline-none"
            />
            <button
              type="button"
              disabled={text.trim().length < 8}
              onClick={() => void run("voice", () => apiDesignFormByVoice(token, { text: text.trim() }))}
              className="indic-script h-11 w-full rounded-xl bg-earth-900 text-sm font-bold text-white disabled:opacity-40"
            >
              {il.makeForm}
            </button>
          </div>
        ) : (
          !recording && (
            <button
              type="button"
              onClick={() => setTyping(true)}
              className="indic-script mx-auto mt-2 flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:underline"
            >
              <Keyboard className="h-4 w-4" />
              {il.typeInstead}
            </button>
          )
        )}
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <button
          type="button"
          disabled={recording}
          onClick={() => photoInput.current?.click()}
          className="flex items-center gap-3 rounded-2xl border border-dashed border-earth-300 bg-white p-4 text-left hover:border-brand-600 hover:bg-brand-50/30 disabled:opacity-50"
        >
          <Camera className="h-8 w-8 shrink-0 text-brand-600" />
          <span>
            <span className="indic-script block font-bold text-earth-900">{il.fromPhoto}</span>
            <span className="indic-script block text-xs text-earth-500">{il.fromPhotoHint}</span>
          </span>
        </button>
        <button
          type="button"
          disabled={recording}
          onClick={() => xlsInput.current?.click()}
          className="flex items-center gap-3 rounded-2xl border border-dashed border-earth-300 bg-white p-4 text-left hover:border-brand-600 hover:bg-brand-50/30 disabled:opacity-50"
        >
          <FileSpreadsheet className="h-8 w-8 shrink-0 text-leaf-600" />
          <span>
            <span className="indic-script block font-bold text-earth-900">{il.fromXls}</span>
            <span className="indic-script block text-xs text-earth-500">{il.fromXlsHint}</span>
          </span>
        </button>
      </div>

      {error && <p className="indic-script rounded-xl bg-sindoor-50 p-3 text-sm text-sindoor-700">{error}</p>}

      <input
        ref={photoInput}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/heic,application/pdf"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void run("document", () => apiImportFormTemplate(token, "document", file));
        }}
      />
      <input
        ref={xlsInput}
        type="file"
        accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void run("xlsform", () => apiImportFormTemplate(token, "xlsform", file));
        }}
      />
    </div>
  );
}
