export type EntryKind = "credit" | "payment";

export interface KhataItem {
  name: string;
  quantity: string | null;
  unit: string | null;
  price_paise: number | null;
}

export interface KhataCustomer {
  customer_id: string;
  name: string;
  phone: string | null;
  /** Positive: customer owes the shop. Negative: shop holds an advance. */
  balance_paise: number;
  entry_count: number;
  last_entry_at: string | null;
  last_payment_at: string | null;
  days_since_payment: number | null;
  overdue: boolean;
  created_at: string;
}

export interface KhataEntry {
  entry_id: string;
  customer_id: string;
  kind: EntryKind;
  amount_paise: number;
  description: string | null;
  source: "voice" | "manual";
  quote: string | null;
  run_id: string | null;
  created_at: string;
  /** When the customer actually took it (may be earlier than created_at). */
  occurred_at: string;
  items: KhataItem[];
  edited: boolean;
  original_amount_paise: number | null;
}

export interface KhataQuestion {
  id: string;
  kind: "choose_customer" | "amount" | "speak";
  prompt: string;
  options: { value: string; label: string }[];
}

export interface KhataChange {
  type: "entry_added" | "entry_corrected" | "entry_removed" | "phone_set";
  customer_id: string;
  customer_name: string | null;
  kind?: EntryKind;
  amount_paise?: number;
  from_paise?: number;
  description?: string | null;
  items?: KhataItem[];
  occurred_at?: string;
  balance_paise: number | null;
  new_customer: boolean;
  to?: string;
}

export interface KhataRun {
  run_id: string;
  status: "applied" | "awaiting" | "no_op" | "answered" | "failed" | "undone";
  transcript: string;
  input_kind: "voice" | "text";
  summary: string;
  questions: KhataQuestion[];
  changes: KhataChange[];
  rejected: string[];
  balances: { customer_id: string; name: string; balance_paise: number }[];
  created_at: string;
}

export interface KhataBook {
  workspace_id: string;
  totals: {
    outstanding_paise: number;
    advance_paise: number;
    customers_owing: number;
    customer_count: number;
    today_credit_paise: number;
    today_payment_paise: number;
    overdue_count: number;
  };
  customers: KhataCustomer[];
  recent_runs: KhataRun[];
}

export interface KhataCustomerDetail {
  customer: KhataCustomer;
  entries: KhataEntry[];
  reminder_text: string | null;
}

export interface KhataDayLog {
  date: string;
  is_today: boolean;
  entries: (KhataEntry & { customer_name: string })[];
  totals: { credit_paise: number; payment_paise: number; entry_count: number; customer_count: number };
  item_totals: { name: string; unit: string | null; quantity: string | null; times: number; price_paise: number | null }[];
  days: { date: string; count: number }[];
}

export interface KhataShareLink {
  token: string;
  created_at: string;
  view_count: number;
  last_viewed_at: string | null;
}

/** What a customer sees when opening their acknowledgement link (no login). */
export interface PublicKhata {
  shop_name: string;
  language: string | null;
  customer: { name: string; phone: string | null; balance_paise: number };
  entries: {
    entry_id: string;
    kind: EntryKind;
    amount_paise: number;
    items: KhataItem[];
    description: string | null;
    occurred_at: string;
    edited: boolean;
  }[];
  generated_at: string;
}
