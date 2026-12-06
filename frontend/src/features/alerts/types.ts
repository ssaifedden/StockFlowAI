/** In-app alerts, as described in docs/ALERTS_API.md. */

export type AlertService = "inventory" | "sales" | "purchases";
export type AlertSeverity = "HIGH" | "MEDIUM" | "LOW";

export type KnownAlertType =
  "OUT_OF_STOCK" | "LOW_STOCK" | "OVERDUE_INVOICE" | "FAILED_SAGA" | "STUCK_SAGA" | "SUPPLIER_INVOICE_TO_REVIEW";

/** One alert exactly as a service sends it. `data` depends on `type`. */
export interface ApiAlert {
  id: string;
  type: KnownAlertType | (string & {});
  severity: AlertSeverity;
  /** ISO date or date-time, or null. */
  since: string | null;
  /** Frontend route. */
  link: string;
  data: Record<string, unknown>;
}

export interface AlertsResponse {
  service: string;
  generated_at: string;
  count: number;
  alerts: ApiAlert[];
}

/** An alert after merging: it remembers its service, and `key` is unique across services. */
export interface Alert extends ApiAlert {
  service: AlertService;
  key: string;
}

/** Turns ids into display names (see useAlertNames). */
export interface AlertNames {
  product: (id: unknown) => string;
  supplier: (id: unknown) => string;
}
