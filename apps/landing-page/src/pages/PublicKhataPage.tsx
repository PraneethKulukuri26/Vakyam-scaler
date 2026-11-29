import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { AlertCircle, Loader2, ShieldCheck } from "lucide-react";
import { CustomerStatement } from "../components/khata/CustomerStatement";
import { getKhataLabels } from "../data/khataLabels";
import { apiPublicKhata } from "../services/khataApi";
import type { KhataCustomerDetail, PublicKhata } from "../types/khata";

/** What a customer sees from an acknowledgement link: only their own account, read-only. */
export function PublicKhataPage() {
  const { token } = useParams<{ token: string }>();
  const [data, setData] = useState<PublicKhata | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!token) return;
    let active = true;
    apiPublicKhata(token)
      .then((res) => {
        if (active) setData(res);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, [token]);

  const kl = useMemo(() => getKhataLabels(data?.language), [data?.language]);
  const locale = data?.language ? `${data.language}-IN` : "en-IN";

  // Reuse the statement view by shaping the public data like an owner's customer detail.
  const detail: KhataCustomerDetail | null = useMemo(() => {
    if (!data) return null;
    return {
      customer: {
        customer_id: "",
        name: data.customer.name,
        phone: data.customer.phone,
        balance_paise: data.customer.balance_paise,
        entry_count: data.entries.length,
        last_entry_at: null,
        last_payment_at: null,
        days_since_payment: null,
        overdue: false,
        created_at: data.generated_at,
      },
      entries: data.entries.map((e) => ({
        ...e,
        customer_id: "",
        source: "voice" as const,
        quote: null,
        run_id: null,
        created_at: e.occurred_at,
        original_amount_paise: null,
      })),
      reminder_text: null,
    };
  }, [data]);

  return (
    <main className="min-h-screen bg-earth-50 px-4 py-6">
      <div className="mx-auto w-full max-w-xl space-y-4">
        {failed ? (
          <div className="mt-16 rounded-2xl border border-sindoor-200 bg-white p-6 text-center">
            <AlertCircle className="mx-auto h-8 w-8 text-sindoor-500" />
            <p className="indic-script mt-3 text-base font-semibold text-earth-900">{kl.linkUnavailable}</p>
          </div>
        ) : !data || !detail ? (
          <div className="flex justify-center py-24">
            <Loader2 className="h-8 w-8 animate-spin text-brand-600" />
          </div>
        ) : (
          <>
            <header className="text-center">
              <p className="indic-script text-sm font-semibold text-earth-500">{kl.publicTitle}</p>
              <h1 className="indic-script text-2xl font-bold text-earth-900">{data.shop_name}</h1>
              <p className="indic-script mt-1 text-sm text-earth-500">{kl.publicHint.replace("{shop}", data.shop_name)}</p>
            </header>
            <CustomerStatement detail={detail} shopName={data.shop_name} kl={kl} locale={locale} variant="public" />
            <p className="flex items-center justify-center gap-1.5 text-xs text-earth-400">
              <ShieldCheck className="h-3.5 w-3.5" />
              <span className="indic-script">
                {kl.updatedAt}{" "}
                {new Date(data.generated_at).toLocaleString(locale, {
                  day: "numeric",
                  month: "short",
                  hour: "numeric",
                  minute: "2-digit",
                })}{" "}
                · Vakyam
              </span>
            </p>
          </>
        )}
      </div>
    </main>
  );
}
