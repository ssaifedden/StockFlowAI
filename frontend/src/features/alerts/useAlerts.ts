import { useCallback, useEffect, useMemo, useSyncExternalStore } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { useAuth } from "../auth/AuthContext";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import {
  alertServicesFor,
  buildAlertNames,
  countBySeverity,
  dismissedStorageKey,
  mergeAlerts,
  parseDismissed,
  pruneDismissed,
  writeDismissed,
} from "./alerts";
import type { Alert, AlertNames, AlertService, AlertSeverity, AlertsResponse } from "./types";

export const ALERTS_REFETCH_MS = 60_000;

const fetchers: Record<AlertService, () => Promise<AlertsResponse>> = {
  inventory: () => erpApi.inventory.alerts<AlertsResponse>(),
  sales: () => erpApi.sales.alerts<AlertsResponse>(),
  purchases: () => erpApi.purchases.alerts<AlertsResponse>(),
};

// Dismissed keys live in localStorage; this tiny store lets the bell and the dashboard card share them.
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = (event: StorageEvent) => {
    if (event.key === null || event.key.startsWith("stockflow-dismissed-alerts")) listener();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

function readRaw(storageKey: string): string | null {
  try {
    return localStorage.getItem(storageKey);
  } catch {
    return null;
  }
}

function saveDismissed(userId: number | undefined, keys: string[]) {
  writeDismissed(userId, keys);
  listeners.forEach((listener) => listener());
}

export interface UseAlertsResult {
  /** Services the user may read, by permission. */
  services: AlertService[];
  /** Every alert that loaded, sorted. */
  all: Alert[];
  /** Alerts not dismissed, sorted. */
  alerts: Alert[];
  counts: Record<AlertSeverity, number>;
  /** true for a service whose last request failed; its alerts may be stale or missing. */
  errors: Record<AlertService, boolean>;
  isLoading: boolean;
  dismiss: (key: string) => void;
  dismissAll: () => void;
}

/** Alerts from each service the user may see, refreshed every minute. One failing service hides nothing else. */
export function useAlerts(): UseAlertsResult {
  const { user, can } = useAuth();
  const userId = user?.id;
  const services = useMemo(() => alertServicesFor(can), [can]);

  const results = useQueries({
    queries: services.map((service) => ({
      queryKey: queryKeys.alerts.service(service),
      queryFn: fetchers[service],
      refetchInterval: ALERTS_REFETCH_MS,
    })),
  });

  // `results` is a new array on every render, so memos depend on these keys instead.
  const dataKey = results.map((result) => result.dataUpdatedAt).join(",");
  const statusKey = results.map((result) => result.status).join(",");
  const responses = results.map((result) => result.data);
  const all = useMemo(() => {
    const byService: Partial<Record<AlertService, AlertsResponse>> = {};
    services.forEach((service, index) => (byService[service] = responses[index]));
    return mergeAlerts(byService);
  }, [services, dataKey]);

  const { errors, loadedServices } = useMemo(() => {
    const statuses = statusKey.split(",");
    const flags: Record<AlertService, boolean> = { inventory: false, sales: false, purchases: false };
    services.forEach((service, index) => (flags[service] = statuses[index] === "error"));
    return { errors: flags, loadedServices: services.filter((_, index) => statuses[index] === "success") };
  }, [services, statusKey]);

  const storageKey = dismissedStorageKey(userId);
  const raw = useSyncExternalStore(
    subscribe,
    () => readRaw(storageKey),
    () => null,
  );
  const dismissed = useMemo(() => parseDismissed(raw), [raw]);

  // Forget dismissals of alerts that are gone, once their service has answered.
  useEffect(() => {
    if (loadedServices.length === 0) return;
    const pruned = pruneDismissed(dismissed, all, loadedServices);
    if (pruned.length !== dismissed.length) saveDismissed(userId, pruned);
  }, [all, dismissed, loadedServices, userId]);

  const alerts = useMemo(() => {
    const hidden = new Set(dismissed);
    return all.filter((alert) => !hidden.has(alert.key));
  }, [all, dismissed]);

  const dismiss = useCallback(
    (key: string) => saveDismissed(userId, [...parseDismissed(readRaw(storageKey)), key]),
    [storageKey, userId],
  );
  const dismissAll = useCallback(
    () => saveDismissed(userId, [...parseDismissed(readRaw(storageKey)), ...alerts.map((alert) => alert.key)]),
    [alerts, storageKey, userId],
  );

  return {
    services,
    all,
    alerts,
    counts: useMemo(() => countBySeverity(alerts), [alerts]),
    errors,
    isLoading: results.some((result) => result.isLoading),
    dismiss,
    dismissAll,
  };
}

interface Product {
  id: number;
  name: string;
  sku: string;
}
interface Supplier {
  id: number;
  name: string;
}

/** Product and supplier names for the alerts shown, from the lists other pages already cache. */
export function useAlertNames(alerts: Alert[]): AlertNames {
  const { can } = useAuth();
  const needsProducts = alerts.some((alert) => alert.type === "OUT_OF_STOCK" || alert.type === "LOW_STOCK");
  const needsSuppliers = alerts.some((alert) => alert.type === "SUPPLIER_INVOICE_TO_REVIEW");

  const productsQuery = useQuery({
    queryKey: queryKeys.catalog.products(),
    queryFn: () => erpApi.catalog.products.list<Product[]>(),
    enabled: needsProducts && can("VIEW_PRODUCTS"),
  });
  const suppliersQuery = useQuery({
    queryKey: queryKeys.crm.suppliers({ page_size: 100 }),
    queryFn: () => erpApi.crm.suppliers.list<Supplier[]>(),
    enabled: needsSuppliers && can("VIEW_SUPPLIERS"),
  });

  return useMemo(
    () =>
      buildAlertNames(
        Array.isArray(productsQuery.data) ? productsQuery.data : [],
        Array.isArray(suppliersQuery.data) ? suppliersQuery.data : [],
      ),
    [productsQuery.data, suppliersQuery.data],
  );
}
