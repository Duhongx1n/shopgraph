"use client";

import { Suspense, useCallback, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { motion, useReducedMotion } from "framer-motion";
import { SearchX } from "lucide-react";
import { api } from "@/lib/api";
import { useLoadEffect } from "@/lib/use-load-effect";
import { ProductGridCard, type ShopProduct } from "@/components/shop/product-grid-card";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/empty-state";
import { useI18n } from "@/lib/i18n";
import { SPRING_SNAPPY } from "@/lib/motion";
import { cn } from "@/lib/utils";

function Catalog() {
  const { t } = useI18n();
  const reduce = useReducedMotion();
  const params = useSearchParams();
  const search = params.get("search") ?? "";
  const category = params.get("category") ?? "";

  const [products, setProducts] = useState<ShopProduct[] | null>(null);
  const [categories, setCategories] = useState<string[]>([]);

  const loadProducts = useCallback(() => {
    setProducts(null);
    api
      .getProducts({
        search: search || undefined,
        category: category || undefined,
        sort: "rating",
      })
      .then((r) => {
        setProducts((r?.products ?? []) as ShopProduct[]);
        setCategories((r?.categories ?? []) as string[]);
      })
      .catch(() => setProducts([]));
  }, [search, category]);
  useLoadEffect(loadProducts, true);

  const heading = search
    ? t("catalog.resultsFor", { query: search })
    : category
      ? category
      : t("catalog.allProducts");

  return (
    <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6 sm:py-16">
      <div className="mb-10 flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-[-0.025em] text-foreground sm:text-3xl">
          {heading}
        </h1>
        <p className="text-xs text-muted-foreground sm:text-sm">
          {products == null
            ? t("common.loading")
            : t("catalog.count", { count: products.length })}
        </p>
      </div>

      {/* Pure-text horizontal category filter with sliding underline */}
      {categories.length > 0 && (
        <div className="mb-12 flex flex-wrap items-center gap-x-7 gap-y-2 border-b border-border/40 pb-4">
          <Link
            href="/shop/products"
            className={cn(
              "relative pb-1.5 text-sm transition-colors",
              !category && !search
                ? "font-medium text-foreground"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            {t("common.all")}
            {!category && !search && (
              <motion.span
                layoutId="minimal-cat-underline"
                transition={reduce ? { duration: 0 } : SPRING_SNAPPY}
                aria-hidden
                className="absolute inset-x-0 -bottom-[17px] h-[1.5px] bg-foreground"
              />
            )}
          </Link>
          {categories.map((c) => {
            const active = category === c;
            return (
              <Link
                key={c}
                href={`/shop/products?category=${encodeURIComponent(c)}`}
                className={cn(
                  "relative pb-1.5 text-sm transition-colors",
                  active
                    ? "font-medium text-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {c}
                {active && (
                  <motion.span
                    layoutId="minimal-cat-underline"
                    transition={reduce ? { duration: 0 } : SPRING_SNAPPY}
                    aria-hidden
                    className="absolute inset-x-0 -bottom-[17px] h-[1.5px] bg-foreground"
                  />
                )}
              </Link>
            );
          })}
        </div>
      )}

      {products == null ? (
        <div className="grid grid-cols-1 gap-x-8 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="space-y-3">
              <Skeleton className="aspect-[4/5] w-full rounded-xl" />
              <Skeleton className="h-4 w-2/3" />
              <Skeleton className="h-3.5 w-1/4" />
            </div>
          ))}
        </div>
      ) : products.length === 0 ? (
        <EmptyState
          icon={SearchX}
          title={t("catalog.emptyTitle")}
          description={t("catalog.emptyDesc")}
        >
          <Button render={<Link href="/shop/products" />} variant="outline" size="sm">
            {t("common.clearFilters")}
          </Button>
        </EmptyState>
      ) : (
        <motion.div
          layout={!reduce}
          className="grid grid-cols-1 gap-x-8 gap-y-12 sm:grid-cols-2 lg:grid-cols-3"
        >
          {products.map((p) => (
            <motion.div
              key={p.id}
              layout={!reduce}
              transition={reduce ? { duration: 0 } : SPRING_SNAPPY}
            >
              <ProductGridCard product={p} />
            </motion.div>
          ))}
        </motion.div>
      )}
    </div>
  );
}

export default function ProductsPage() {
  // useSearchParams requires a Suspense boundary in Next App Router.
  return (
    <Suspense fallback={<div className="mx-auto max-w-6xl px-4 py-14 sm:px-6" />}>
      <Catalog />
    </Suspense>
  );
}
