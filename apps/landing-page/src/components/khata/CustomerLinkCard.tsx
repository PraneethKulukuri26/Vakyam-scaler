import { useEffect, useState } from "react";
import { Check, Copy, Eye, Link2, Loader2, MessageCircle, XCircle } from "lucide-react";
import type { KhataLabels } from "../../data/khataLabels";
import { ApiError } from "../../services/authApi";
import { apiCreateShareLink, apiGetShareLink, apiRevokeShareLink, shareLinkUrl } from "../../services/khataApi";
import type { KhataCustomer, KhataShareLink } from "../../types/khata";

/** Acknowledgement link: a private read-only page the customer can open any time. */
export function CustomerLinkCard({
  token,
  workspaceId,
  customer,
  shopName,
  kl,
}: {
  token: string;
  workspaceId: string;
  customer: KhataCustomer;
  shopName: string;
  kl: KhataLabels;
}) {
  const [link, setLink] = useState<KhataShareLink | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState<"create" | "stop" | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoaded(false);
    apiGetShareLink(token, workspaceId, customer.customer_id)
      .then((res) => {
        if (active) setLink(res);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoaded(true);
      });
    return () => {
      active = false;
    };
  }, [token, workspaceId, customer.customer_id]);

  const fail = (err: unknown) => setError(err instanceof ApiError ? err.message : kl.failed);
  const url = link ? shareLinkUrl(link.token) : "";
  const message = kl.linkMessage.replace("{name}", customer.name).replace("{shop}", shopName).replace("{url}", url);

  const create = async () => {
    setBusy("create");
    setError("");
    try {
      setLink(await apiCreateShareLink(token, workspaceId, customer.customer_id));
    } catch (err) {
      fail(err);
    } finally {
      setBusy(null);
    }
  };

  const stop = async () => {
    if (!window.confirm(kl.confirmStopLink)) return;
    setBusy("stop");
    setError("");
    try {
      await apiRevokeShareLink(token, workspaceId, customer.customer_id);
      setLink(null);
    } catch (err) {
      fail(err);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="rounded-2xl border border-earth-200 bg-white p-3">
      <p className="indic-script flex items-center gap-1.5 text-sm font-bold text-earth-900">
        <Link2 className="h-4 w-4 text-brand-600" />
        {kl.ackLink}
      </p>
      <p className="indic-script mt-0.5 text-xs text-earth-500">{kl.ackLinkHint}</p>

      {!loaded ? (
        <Loader2 className="mt-3 h-5 w-5 animate-spin text-earth-400" />
      ) : link ? (
        <>
          <p className="mt-2 truncate rounded-lg bg-earth-50 px-2 py-1.5 font-mono text-xs text-earth-700" title={url}>
            {url}
          </p>
          <p className="indic-script mt-1 flex items-center gap-1 text-xs text-earth-500">
            <Eye className="h-3.5 w-3.5" />
            {link.view_count > 0 ? kl.openedTimes.replace("{n}", String(link.view_count)) : kl.notOpened}
          </p>
          <div className="mt-2 grid grid-cols-2 gap-2">
            <a
              href={`https://wa.me/${customer.phone ? `91${customer.phone}` : ""}?text=${encodeURIComponent(message)}`}
              target="_blank"
              rel="noopener noreferrer"
              className="indic-script inline-flex h-11 items-center justify-center gap-1.5 rounded-xl bg-[#25D366] text-sm font-bold text-white"
            >
              <MessageCircle className="h-4 w-4" />
              {kl.sendLink}
            </a>
            <button
              type="button"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(url);
                  setCopied(true);
                  setTimeout(() => setCopied(false), 2000);
                } catch {
                  setError(kl.failed);
                }
              }}
              className="indic-script inline-flex h-11 items-center justify-center gap-1.5 rounded-xl border border-earth-200 text-sm font-semibold text-earth-700"
            >
              {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
              {copied ? kl.copied : kl.copyLink}
            </button>
          </div>
          <button
            type="button"
            disabled={busy === "stop"}
            onClick={() => void stop()}
            className="indic-script mt-2 inline-flex items-center gap-1 text-xs font-medium text-sindoor-600 hover:underline"
          >
            {busy === "stop" ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <XCircle className="h-3.5 w-3.5" />}
            {kl.stopLink}
          </button>
        </>
      ) : (
        <button
          type="button"
          disabled={busy === "create"}
          onClick={() => void create()}
          className="indic-script mt-2 inline-flex h-11 w-full items-center justify-center gap-1.5 rounded-xl bg-brand-600 text-sm font-bold text-white disabled:opacity-60"
        >
          {busy === "create" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Link2 className="h-4 w-4" />}
          {kl.createLink}
        </button>
      )}
      {error && <p className="indic-script mt-2 text-xs text-sindoor-700">{error}</p>}
    </div>
  );
}
