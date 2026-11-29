import { toCanvas } from "html-to-image";
import type { WorkspaceListArtifact } from "../types/workspace";

/** Item line like "కందిపప్పు – 1 kg", keeping the spoken script. */
function itemLine(item: { name: string; quantity: string | null; unit: string | null }): string {
  const amount = [item.quantity, item.unit].filter(Boolean).join(" ");
  return amount ? `${item.name} – ${amount}` : item.name;
}

/** Plain numbered list grouped by category, ready for WhatsApp or SMS. */
export function formatListText(list: WorkspaceListArtifact, locale: string): string {
  const date = new Date().toLocaleDateString(locale, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  const lines = [`*${list.title}*`, date];
  let n = 0;
  for (const category of list.categories) {
    if (category.items.length === 0) continue;
    lines.push("", `_${category.name}_`);
    for (const item of category.items) {
      n += 1;
      lines.push(`${n}. ${itemLine(item)}${item.checked ? " ✓" : ""}`);
    }
  }
  return lines.join("\n");
}

export function safeFileName(title: string): string {
  const cleaned = title.replace(/[\\/:*?"<>|]+/g, " ").trim().replace(/\s+/g, "-");
  return cleaned || "list";
}

async function renderCanvas(node: HTMLElement): Promise<HTMLCanvasElement> {
  // The preview card is centred on screen with auto margins. html-to-image copies those
  // margins into the capture, shifting the content right and cutting off the amounts, so the
  // capture is pinned to the card's own box with margins removed.
  const options = {
    pixelRatio: 2,
    backgroundColor: "#ffffff",
    cacheBust: true,
    width: Math.ceil(node.offsetWidth),
    height: Math.ceil(node.scrollHeight),
    style: { margin: "0", maxWidth: "none", transform: "none" },
  };
  try {
    return await toCanvas(node, options);
  } catch {
    // If web fonts cannot be embedded (offline, blocked), fall back to system fonts,
    // which include Indic scripts on Android and Windows.
    return await toCanvas(node, { ...options, skipFonts: true });
  }
}

function canvasBlob(canvas: HTMLCanvasElement, type: string, quality?: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("Could not create the file."))),
      type,
      quality,
    );
  });
}

export async function renderListPng(node: HTMLElement): Promise<Blob> {
  return canvasBlob(await renderCanvas(node), "image/png");
}

/**
 * Single-page PDF that embeds the rendered list as a JPEG.
 * Rendering text as an image keeps Telugu, Hindi, and other scripts shaped correctly,
 * which PDF text fonts would not do without bundling large font files.
 */
export async function renderListPdf(node: HTMLElement): Promise<Blob> {
  const canvas = await renderCanvas(node);
  const jpeg = new Uint8Array(await (await canvasBlob(canvas, "image/jpeg", 0.92)).arrayBuffer());
  return jpegToPdf(jpeg, canvas.width, canvas.height);
}

export function jpegToPdf(jpeg: Uint8Array, widthPx: number, heightPx: number): Blob {
  // A4 width in points; page height follows the image so long lists stay on one page.
  const pageW = 595.28;
  const pageH = Math.round((pageW * heightPx) / widthPx * 100) / 100;
  const encoder = new TextEncoder();
  const parts: Uint8Array[] = [];
  const offsets: number[] = [];
  let length = 0;
  const push = (chunk: Uint8Array | string) => {
    const bytes = typeof chunk === "string" ? encoder.encode(chunk) : chunk;
    parts.push(bytes);
    length += bytes.length;
  };
  const object = (id: number, body: string) => {
    offsets[id] = length;
    push(`${id} 0 obj\n${body}\nendobj\n`);
  };

  push("%PDF-1.4\n");
  object(1, "<< /Type /Catalog /Pages 2 0 R >>");
  object(2, "<< /Type /Pages /Kids [3 0 R] /Count 1 >>");
  object(
    3,
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${pageW} ${pageH}] ` +
      "/Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>",
  );
  offsets[4] = length;
  push(
    `4 0 obj\n<< /Type /XObject /Subtype /Image /Width ${widthPx} /Height ${heightPx} ` +
      `/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`,
  );
  push(jpeg);
  push("\nendstream\nendobj\n");
  const content = `q ${pageW} 0 0 ${pageH} 0 0 cm /Im0 Do Q`;
  object(5, `<< /Length ${content.length} >>\nstream\n${content}\nendstream`);

  const xrefStart = length;
  const pad = (n: number) => String(n).padStart(10, "0");
  push(`xref\n0 6\n0000000000 65535 f \n`);
  for (let id = 1; id <= 5; id += 1) push(`${pad(offsets[id])} 00000 n \n`);
  push(`trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xrefStart}\n%%EOF\n`);

  return new Blob(parts as BlobPart[], { type: "application/pdf" });
}

/** Share through the phone's share sheet (WhatsApp etc.); fall back to downloading. */
export async function shareOrDownloadFile(blob: Blob, filename: string, title: string): Promise<"shared" | "downloaded"> {
  const file = new File([blob], filename, { type: blob.type });
  const nav = navigator as Navigator & { canShare?: (data: ShareData) => boolean };
  if (nav.share && nav.canShare?.({ files: [file] })) {
    try {
      await nav.share({ files: [file], title });
      return "shared";
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return "shared";
    }
  }
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return "downloaded";
}
