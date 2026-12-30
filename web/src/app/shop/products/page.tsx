"use client";

import { Suspense, useCallback, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { useLoadEffect } from "@/lib/use-load-effect";
import { ProductGridCard, type ShopProduct } from "@/components/shop/product-grid-card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { SearchX } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/empty-state";
import { useI18n } from "@/lib/i18n";
import { motion, useReducedMotion } from "framer-motion";
import { listStagger, listItem, SPRING_SNAPPY } from "@/lib/motion";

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
      .getProducts({ search: search || undefined, category: category || undefined, sort: "rating" })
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
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <div className="mb-6">
        <h1 className="text-2xl font-bold tracking-tight">{heading}</h1>
        <p className="text-sm text-muted-foreground">
          {products == null ? t("common.loading") : t("catalog.count", { count: products.length })}
        </p>
      </div>

      {/* Category chips */}
      {categories.length > 0 && (
        <div className="mb-7 flex flex-wrap gap-2">
          <Link
            href="/shop/products"
            className={cn(
              "relative rounded-full border border-border/70 px-3.5 py-1.5 text-sm font-medium transition-colors hover:bg-accent/60",
              !category && !search ? "border-transparent text-primary" : "bg-card/80 text-muted-foreground",
            )}
          >
            {!category && !search && (
              <motion.span
                layoutId="shop-category-pill"
                transition={SPRING_SNAPPY}
                aria-hidden
                className="absolute inset-0 rounded-full bg-primary/10 ring-1 ring-primary/25"
              />
            )}
            <span className="relative z-10">{t("common.all")}</span>
          </Link>
          {categories.map((c) => {
            const active = category === c;
            return (
              <Link
                key={c}
                href={`/shop/products?category=${encodeURIComponent(c)}`}
                className={cn(
                  "relative rounded-full border border-border/70 px-3.5 py-1.5 text-sm font-medium transition-colors hover:bg-accent/60",
                  active ? "border-transparent text-primary" : "bg-card/80 text-muted-foreground",
                )}
              >
                {active && (
                  <motion.span
                    layoutId="shop-category-pill"
                    transition={SPRING_SNAPPY}
                    aria-hidden
                    className="absolute inset-0 rounded-full bg-primary/10 ring-1 ring-primary/25"
                  />
                )}
                <span className="relative z-10">{c}</span>
              </Link>
            );
          })}
        </div>
      )}

      {products == null ? (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="aspect-[4/3] w-full rounded-2xl" />
          ))}
        </div>
      ) : products.length === 0 ? (
        <EmptyState icon={SearchX} title={t("catalog.emptyTitle")} description={t("catalog.emptyDesc")}>
          <Button render={<Link href="/shop/products" />} variant="outline" size="sm">
            {t("common.clearFilters")}
          </Button>
        </EmptyState>
      ) : (
        <motion.div
          variants={reduce ? undefined : listStagger}
          initial={reduce ? undefined : "hidden"}
          animate={reduce ? undefined : "visible"}
          className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4"
        >
          {products.map((p) => (
            <motion.div key={p.id} variants={reduce ? undefined : listItem}>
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
    <Suspense fallback={<div className="mx-auto max-w-7xl px-4 py-8 sm:px-6" />}>
      <Catalog />
    </Suspense>
  );
}
