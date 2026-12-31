"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { SPRING_SNAPPY } from "@/lib/motion";
import { ProductGridCard, type ShopProduct } from "@/components/shop/product-grid-card";
import { WowHero } from "@/components/shop/wow-hero";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export default function ShopHome() {
  const reduce = useReducedMotion();
  const { t } = useI18n();
  const [products, setProducts] = useState<ShopProduct[] | null>(null);
  const [categories, setCategories] = useState<string[]>([]);
  const [activeCategory, setActiveCategory] = useState<string>("");

  useEffect(() => {
    api
      .getProducts({ sort: "rating" })
      .then((r) => {
        setProducts((r?.products ?? []) as ShopProduct[]);
        setCategories((r?.categories ?? []) as string[]);
      })
      .catch(() => setProducts([]));
  }, []);

  const featuredProducts = useMemo(
    () => (products ?? []).slice(0, 2),
    [products],
  );

  const visibleProducts = useMemo(() => {
    if (!products) return null;
    const filtered = activeCategory
      ? products.filter((p) => p.category === activeCategory)
      : products;
    return filtered.slice(0, 9);
  }, [products, activeCategory]);

  return (
    <div className="bg-background">
      <WowHero featuredProducts={featuredProducts} />

      <section className="mx-auto max-w-6xl px-4 pb-24 pt-6 sm:px-6 sm:pt-10">
        {/* Minimalist pure-text category filter bar */}
        <div className="mb-12 flex flex-wrap items-center justify-between gap-4 border-b border-border/40 pb-4">
          <div
            role="tablist"
            aria-label={t("shopHome.categoriesTitle")}
            className="flex flex-wrap items-center gap-x-7 gap-y-2"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeCategory === ""}
              onClick={() => setActiveCategory("")}
              className={cn(
                "relative pb-1.5 text-sm transition-colors",
                activeCategory === ""
                  ? "font-medium text-foreground"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {t("common.all")}
              {activeCategory === "" && (
                <motion.span
                  layoutId="minimal-cat-underline"
                  transition={reduce ? { duration: 0 } : SPRING_SNAPPY}
                  className="absolute inset-x-0 -bottom-[17px] h-[1.5px] bg-foreground"
                />
              )}
            </button>
            {categories.map((cat) => {
              const isActive = activeCategory === cat;
              return (
                <button
                  key={cat}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  onClick={() => setActiveCategory(cat)}
                  className={cn(
                    "relative pb-1.5 text-sm transition-colors",
                    isActive
                      ? "font-medium text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {cat}
                  {isActive && (
                    <motion.span
                      layoutId="minimal-cat-underline"
                      transition={reduce ? { duration: 0 } : SPRING_SNAPPY}
                      className="absolute inset-x-0 -bottom-[17px] h-[1.5px] bg-foreground"
                    />
                  )}
                </button>
              );
            })}
          </div>

          <Link
            href={
              activeCategory
                ? `/shop/products?category=${encodeURIComponent(activeCategory)}`
                : "/shop/products"
            }
            className="inline-flex items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
          >
            <span>{t("gallery.viewAll")}</span>
            <ArrowRight className="size-3.5" aria-hidden />
          </Link>
        </div>

        {/* Borderless 3-column gallery */}
        {visibleProducts == null ? (
          <div className="grid grid-cols-1 gap-x-8 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="space-y-3">
                <Skeleton className="aspect-[4/5] w-full rounded-xl" />
                <Skeleton className="h-4 w-2/3" />
                <Skeleton className="h-3.5 w-1/4" />
              </div>
            ))}
          </div>
        ) : (
          <motion.div
            layout={!reduce}
            className="grid grid-cols-1 gap-x-8 gap-y-12 sm:grid-cols-2 lg:grid-cols-3"
          >
            {visibleProducts.map((p) => (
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
      </section>
    </div>
  );
}
