import { useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Edit3, PackagePlus, Plus, RefreshCw, Search, X } from "lucide-react";
import { erpApi } from "../../lib/erpApi";
import { queryKeys } from "../../lib/queryKeys";
import { apiErrorMessage as errorMessage } from "../../lib/errors";
import { formatMoney, formatNumber } from "../../lib/format";
import { useConfirm } from "../../components/ConfirmDialog";
import StatusBadge from "../../components/StatusBadge";
import { useLanguage } from "../../lib/i18n";

interface Category {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
}

interface Product {
  id: number;
  category: number;
  category_name: string;
  name: string;
  sku: string;
  barcode: string | null;
  description: string;
  purchase_price: string;
  selling_price: string;
  tax_rate: string;
  unit: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

interface ProductPayload {
  category: number;
  name: string;
  sku: string;
  barcode: string | null;
  description: string;
  purchase_price: string;
  selling_price: string;
  tax_rate: string;
  unit: string;
  is_active: boolean;
}

interface ProductForm {
  category: string;
  name: string;
  sku: string;
  barcode: string;
  description: string;
  purchase_price: string;
  selling_price: string;
  tax_rate: string;
  unit: string;
  is_active: boolean;
}

const emptyForm: ProductForm = {
  category: "",
  name: "",
  sku: "",
  barcode: "",
  description: "",
  purchase_price: "0.00",
  selling_price: "0.00",
  tax_rate: "20.00",
  unit: "unit",
  is_active: true,
};

function formatPrice(value: string): string {
  return Number.isFinite(Number(value)) ? formatMoney(value) : value;
}

export default function ProductsPage() {
  const { t } = useLanguage();
  const confirm = useConfirm();
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("active");
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingProduct, setEditingProduct] = useState<Product | null>(null);
  const [form, setForm] = useState<ProductForm>(emptyForm);
  const [formError, setFormError] = useState("");
  const [isCategoryFormOpen, setIsCategoryFormOpen] = useState(false);
  const [categoryName, setCategoryName] = useState("");
  const [categoryDescription, setCategoryDescription] = useState("");
  const [categoryError, setCategoryError] = useState("");

  const productsQuery = useQuery({
    queryKey: queryKeys.catalog.products(),
    queryFn: () => erpApi.catalog.products.list<Product[]>(),
  });

  const categoriesQuery = useQuery({
    queryKey: queryKeys.catalog.categories(),
    queryFn: () => erpApi.catalog.categories.list<Category[]>(),
  });

  const saveMutation = useMutation({
    mutationFn: ({ id, payload }: { id?: number; payload: ProductPayload }) =>
      id
        ? erpApi.catalog.products.update<Product, ProductPayload>(id, payload)
        : erpApi.catalog.products.create<Product, ProductPayload>(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.catalog.all });
      setIsFormOpen(false);
      setEditingProduct(null);
      setForm(emptyForm);
      setFormError("");
    },
    onError: (error) => setFormError(errorMessage(error)),
  });

  const categoryMutation = useMutation({
    mutationFn: () =>
      erpApi.catalog.categories.create<Category, { name: string; description: string; is_active: boolean }>({
        name: categoryName.trim(),
        description: categoryDescription.trim(),
        is_active: true,
      }),
    onSuccess: async (createdCategory) => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.catalog.categories() });
      setCategoryName("");
      setCategoryDescription("");
      setCategoryError("");
      setIsCategoryFormOpen(false);
      setForm((current) => ({ ...current, category: String(createdCategory.id) }));
    },
    onError: (error) => setCategoryError(errorMessage(error)),
  });

  const archiveMutation = useMutation({
    mutationFn: (id: number) => erpApi.catalog.products.deactivate(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.catalog.all }),
  });

  const products = productsQuery.data ?? [];
  const categories = (categoriesQuery.data ?? []).filter((category) => category.is_active);

  const filteredProducts = useMemo(() => {
    const term = search.trim().toLowerCase();
    return products.filter((product) => {
      const matchesSearch =
        !term || [product.name, product.sku, product.barcode ?? ""].some((value) => value.toLowerCase().includes(term));
      const matchesCategory = categoryFilter === "all" || String(product.category) === categoryFilter;
      const matchesStatus =
        statusFilter === "all" || (statusFilter === "active" ? product.is_active : !product.is_active);
      return matchesSearch && matchesCategory && matchesStatus;
    });
  }, [products, search, categoryFilter, statusFilter]);

  function openCreateForm() {
    setEditingProduct(null);
    setForm({
      ...emptyForm,
      category: categories[0] ? String(categories[0].id) : "",
    });
    setFormError("");
    setIsFormOpen(true);
  }

  function openEditForm(product: Product) {
    setEditingProduct(product);
    setForm({
      category: String(product.category),
      name: product.name,
      sku: product.sku,
      barcode: product.barcode ?? "",
      description: product.description ?? "",
      purchase_price: product.purchase_price,
      selling_price: product.selling_price,
      tax_rate: product.tax_rate,
      unit: product.unit,
      is_active: product.is_active,
    });
    setFormError("");
    setIsFormOpen(true);
  }

  function submitForm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");
    const payload: ProductPayload = {
      category: Number(form.category),
      name: form.name.trim(),
      sku: form.sku.trim(),
      barcode: form.barcode.trim() || null,
      description: form.description.trim(),
      purchase_price: form.purchase_price,
      selling_price: form.selling_price,
      tax_rate: form.tax_rate,
      unit: form.unit.trim() || "unit",
      is_active: form.is_active,
    };
    if (!payload.category) {
      setFormError(t("products.error.noCategory"));
      return;
    }
    if (!payload.name || !payload.sku) {
      setFormError(t("products.error.nameSku"));
      return;
    }
    const duplicateSku = products.some(
      (product) =>
        product.sku.trim().toLocaleLowerCase() === payload.sku.toLocaleLowerCase() && product.id !== editingProduct?.id,
    );
    if (duplicateSku) {
      setFormError(t("products.error.duplicateSku"));
      return;
    }
    const purchasePrice = Number(payload.purchase_price);
    const sellingPrice = Number(payload.selling_price);
    const taxRate = Number(payload.tax_rate);
    if (!Number.isFinite(purchasePrice) || purchasePrice < 0 || !Number.isFinite(sellingPrice) || sellingPrice < 0) {
      setFormError(t("products.error.prices"));
      return;
    }
    if (!Number.isFinite(taxRate) || taxRate < 0 || taxRate > 100) {
      setFormError(t("products.error.vat"));
      return;
    }
    saveMutation.mutate({ id: editingProduct?.id, payload });
  }

  function archiveProduct(product: Product) {
    void confirm({ message: t("products.archivePrompt", { name: product.name }), danger: true }).then(
      (confirmed) => confirmed && archiveMutation.mutate(product.id),
    );
  }

  const activeCount = products.filter((product) => product.is_active).length;
  const archivedCount = products.length - activeCount;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <p className="text-sm font-medium text-slate-500">{t("products.kicker")}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-slate-950">{t("products.title")}</h1>
          <p className="mt-1 text-sm text-slate-500">{t("products.subtitle")}</p>
        </div>
        <button type="button" onClick={openCreateForm} className="btn-primary gap-2">
          <Plus size={17} /> {t("products.add")}
        </button>
      </div>

      <section className="grid gap-4 sm:grid-cols-3">
        <article className="card p-5">
          <p className="text-sm text-slate-500">{t("products.stat.total")}</p>
          <p className="mt-2 text-2xl font-semibold text-slate-950">{products.length}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">{t("products.stat.active")}</p>
          <p className="mt-2 text-2xl font-semibold text-emerald-600">{activeCount}</p>
        </article>
        <article className="card p-5">
          <p className="text-sm text-slate-500">{t("products.stat.archived")}</p>
          <p className="mt-2 text-2xl font-semibold text-slate-500">{archivedCount}</p>
        </article>
      </section>

      <section className="card overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-slate-100 p-4 sm:flex-row sm:items-center">
          <label className="flex flex-1 items-center gap-2 rounded-xl border border-slate-200 px-3 py-2.5">
            <Search size={17} className="text-slate-400" />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder={t("products.searchPlaceholder")}
              className="w-full bg-transparent text-sm outline-none placeholder:text-slate-400"
            />
          </label>
          <select
            value={categoryFilter}
            onChange={(event) => setCategoryFilter(event.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-600"
          >
            <option value="all">{t("products.allCategories")}</option>
            {categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value as typeof statusFilter)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-600"
          >
            <option value="active">{t("products.active")}</option>
            <option value="inactive">{t("products.archived")}</option>
            <option value="all">{t("common.allStatuses")}</option>
          </select>
          <button
            type="button"
            onClick={() => {
              void productsQuery.refetch();
              void categoriesQuery.refetch();
            }}
            aria-label={t("products.refresh")}
            className="rounded-xl border border-slate-200 p-2.5 text-slate-500 transition hover:bg-slate-50"
          >
            <RefreshCw size={17} />
          </button>
        </div>

        {productsQuery.isError ? (
          <div role="alert" className="p-8 text-center text-sm text-rose-700">
            {errorMessage(productsQuery.error)}
            <div>
              <button type="button" onClick={() => void productsQuery.refetch()} className="btn-secondary mt-3">
                {t("products.retry")}
              </button>
            </div>
          </div>
        ) : productsQuery.isPending ? (
          <div className="flex min-h-56 items-center justify-center text-sm text-slate-500">
            {t("products.loading")}
          </div>
        ) : filteredProducts.length === 0 ? (
          <div className="flex min-h-56 flex-col items-center justify-center p-8 text-center">
            <div className="rounded-2xl bg-brand-50 p-4 text-brand-600">
              <PackagePlus size={25} />
            </div>
            <h2 className="mt-4 font-semibold text-slate-900">
              {products.length === 0 ? t("products.emptyCatalogue") : t("products.noMatch")}
            </h2>
            <p className="mt-1 max-w-sm text-sm text-slate-500">
              {products.length === 0 ? t("products.emptyHint") : t("products.noMatchHint")}
            </p>
            {products.length === 0 && (
              <button type="button" onClick={openCreateForm} className="btn-primary mt-4">
                {t("products.addFirst")}
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[850px] text-start text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-semibold">{t("products.col.product")}</th>
                  <th className="px-5 py-3 font-semibold">{t("products.col.sku")}</th>
                  <th className="px-5 py-3 font-semibold">{t("products.col.category")}</th>
                  <th className="px-5 py-3 font-semibold">{t("products.col.purchasePrice")}</th>
                  <th className="px-5 py-3 font-semibold">{t("products.col.sellingPrice")}</th>
                  <th className="px-5 py-3 font-semibold">{t("products.col.vat")}</th>
                  <th className="px-5 py-3 font-semibold">{t("products.col.status")}</th>
                  <th className="px-5 py-3 text-end font-semibold">{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredProducts.map((product) => (
                  <tr key={product.id} className="hover:bg-slate-50/70">
                    <td className="px-5 py-4">
                      <p className="font-semibold text-slate-800">{product.name}</p>
                      <p className="mt-1 text-xs text-slate-400">
                        {product.barcode || t("products.noBarcode")} · {t("products.perUnit", { unit: product.unit })}
                      </p>
                    </td>
                    <td className="px-5 py-4 font-mono text-xs text-slate-600">{product.sku}</td>
                    <td className="px-5 py-4 text-slate-600">{product.category_name || "—"}</td>
                    <td className="px-5 py-4 text-slate-600">{formatPrice(product.purchase_price)}</td>
                    <td className="px-5 py-4 font-medium text-slate-800">{formatPrice(product.selling_price)}</td>
                    <td className="px-5 py-4 text-slate-600">{formatNumber(product.tax_rate)}%</td>
                    <td className="px-5 py-4">
                      <StatusBadge tone={product.is_active ? "success" : "neutral"}>
                        {product.is_active ? t("products.active") : t("products.archived")}
                      </StatusBadge>
                    </td>
                    <td className="px-5 py-4">
                      <div className="flex justify-end gap-1">
                        <button
                          type="button"
                          onClick={() => openEditForm(product)}
                          aria-label={t("products.editOf", { name: product.name })}
                          className="rounded-lg p-2 text-slate-500 hover:bg-brand-50 hover:text-brand-700"
                        >
                          <Edit3 size={16} />
                        </button>
                        {product.is_active && (
                          <button
                            type="button"
                            onClick={() => archiveProduct(product)}
                            disabled={archiveMutation.isPending}
                            aria-label={t("products.archiveOf", { name: product.name })}
                            className="rounded-lg p-2 text-slate-500 hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50"
                          >
                            <Archive size={16} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="border-t border-slate-100 px-5 py-3 text-xs text-slate-400">
          {t("products.showingOf", { shown: filteredProducts.length, total: products.length })}
          {archiveMutation.isError && <span className="ms-3 text-rose-600">{errorMessage(archiveMutation.error)}</span>}
        </div>
      </section>

      {isCategoryFormOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-4"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setIsCategoryFormOpen(false);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="category-form-title"
            className="w-full max-w-md rounded-2xl bg-white shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
              <h2 id="category-form-title" className="font-semibold text-slate-950">
                {t("products.category.title")}
              </h2>
              <button
                type="button"
                onClick={() => setIsCategoryFormOpen(false)}
                aria-label={t("products.category.close")}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                setCategoryError("");
                categoryMutation.mutate();
              }}
              className="space-y-4 p-6"
            >
              {categoryError && (
                <p
                  role="alert"
                  className="rounded-xl border border-rose-100 bg-rose-50 px-3 py-2.5 text-sm text-rose-700"
                >
                  {categoryError}
                </p>
              )}
              <label className="block text-sm font-medium text-slate-700">
                {t("products.category.name")}
                <input
                  required
                  maxLength={150}
                  value={categoryName}
                  onChange={(event) => setCategoryName(event.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                />
              </label>
              <label className="block text-sm font-medium text-slate-700">
                {t("products.description")} <span className="font-normal text-slate-400">{t("common.optional")}</span>
                <textarea
                  rows={3}
                  value={categoryDescription}
                  onChange={(event) => setCategoryDescription(event.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                />
              </label>
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => setIsCategoryFormOpen(false)} className="btn-secondary">
                  {t("common.cancel")}
                </button>
                <button type="submit" disabled={categoryMutation.isPending} className="btn-primary disabled:opacity-60">
                  {categoryMutation.isPending ? t("products.category.creating") : t("products.category.title")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}

      {isFormOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/40 p-4"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setIsFormOpen(false);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="product-form-title"
            className="my-8 w-full max-w-2xl rounded-2xl bg-white shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
              <div>
                <h2 id="product-form-title" className="font-semibold text-slate-950">
                  {editingProduct ? t("products.form.editTitle") : t("products.add")}
                </h2>
                <p className="mt-1 text-xs text-slate-500">{t("products.form.subtitle")}</p>
              </div>
              <button
                type="button"
                onClick={() => setIsFormOpen(false)}
                aria-label={t("products.form.close")}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={18} />
              </button>
            </div>
            <form onSubmit={submitForm} className="space-y-4 p-6">
              {formError && (
                <p
                  role="alert"
                  className="rounded-xl border border-rose-100 bg-rose-50 px-3 py-2.5 text-sm text-rose-700"
                >
                  {formError}
                </p>
              )}
              {categoriesQuery.isError && (
                <p role="alert" className="text-sm text-rose-600">
                  {t("products.form.categoriesError", { error: errorMessage(categoriesQuery.error) })}
                </p>
              )}
              {categories.length === 0 && (
                <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-800">{t("products.form.noCategories")}</p>
              )}
              <div className="grid gap-4 sm:grid-cols-2">
                <label className="text-sm font-medium text-slate-700 sm:col-span-2">
                  {t("products.form.name")}
                  <input
                    required
                    maxLength={200}
                    value={form.name}
                    onChange={(event) => setForm({ ...form, name: event.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                  />
                </label>
                <label className="text-sm font-medium text-slate-700">
                  {t("products.col.sku")}
                  <input
                    required
                    maxLength={100}
                    value={form.sku}
                    onChange={(event) => setForm({ ...form, sku: event.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-mono font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                  />
                </label>
                <label className="text-sm font-medium text-slate-700">
                  {t("products.col.category")}
                  <select
                    required
                    value={form.category}
                    onChange={(event) => setForm({ ...form, category: event.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                  >
                    <option value="">{t("products.form.selectCategory")}</option>
                    {categories.map((category) => (
                      <option key={category.id} value={category.id}>
                        {category.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-sm font-medium text-slate-700">
                  {t("products.form.barcode")}{" "}
                  <span className="font-normal text-slate-400">{t("common.optional")}</span>
                  <input
                    maxLength={100}
                    value={form.barcode}
                    onChange={(event) => setForm({ ...form, barcode: event.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                  />
                </label>
                <label className="text-sm font-medium text-slate-700">
                  {t("products.form.unit")}
                  <input
                    required
                    maxLength={30}
                    value={form.unit}
                    onChange={(event) => setForm({ ...form, unit: event.target.value })}
                    placeholder={t("products.form.unitPlaceholder")}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                  />
                </label>
                <label className="text-sm font-medium text-slate-700">
                  {t("products.form.purchasePrice")}
                  <input
                    required
                    type="number"
                    min="0"
                    step="0.01"
                    value={form.purchase_price}
                    onChange={(event) => setForm({ ...form, purchase_price: event.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                  />
                </label>
                <label className="text-sm font-medium text-slate-700">
                  {t("products.form.vatRate")}
                  <input
                    required
                    type="number"
                    min="0"
                    max="100"
                    step="0.01"
                    value={form.tax_rate}
                    onChange={(event) => setForm({ ...form, tax_rate: event.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                  />
                </label>
                <label className="text-sm font-medium text-slate-700">
                  {t("products.form.sellingPrice")}
                  <input
                    required
                    type="number"
                    min="0"
                    step="0.01"
                    value={form.selling_price}
                    onChange={(event) => setForm({ ...form, selling_price: event.target.value })}
                    className="mt-1.5 w-full rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                  />
                </label>
                <label className="text-sm font-medium text-slate-700 sm:col-span-2">
                  {t("products.description")}
                  <textarea
                    rows={3}
                    value={form.description}
                    onChange={(event) => setForm({ ...form, description: event.target.value })}
                    className="mt-1.5 w-full resize-y rounded-xl border border-slate-200 px-3 py-2.5 font-normal outline-none focus:border-brand-500 focus:ring-4 focus:ring-brand-100"
                  />
                </label>
                <label className="flex items-center gap-2 text-sm text-slate-700 sm:col-span-2">
                  <input
                    type="checkbox"
                    checked={form.is_active}
                    onChange={(event) => setForm({ ...form, is_active: event.target.checked })}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                  />
                  {t("products.form.isActive")}
                </label>
              </div>
              <div className="flex justify-end gap-3 border-t border-slate-100 pt-4">
                <button type="button" onClick={() => setIsFormOpen(false)} className="btn-secondary">
                  {t("common.cancel")}
                </button>
                <button
                  type="submit"
                  disabled={saveMutation.isPending || categories.length === 0}
                  className="btn-primary disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {saveMutation.isPending
                    ? t("common.saving")
                    : editingProduct
                      ? t("products.form.saveChanges")
                      : t("products.form.create")}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
