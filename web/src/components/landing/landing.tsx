"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, ShoppingBag } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { useI18n } from "@/lib/i18n";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { LanguageToggle } from "@/components/ui/language-toggle";
import { WowHero } from "@/components/shop/wow-hero";
import { ProductGridCard, type ShopProduct } from "@/components/shop/product-grid-card";
import { Skeleton } from "@/components/ui/skeleton";

const REPO_URL = "https://github.com/Duhongx1n/shopgraph";

export function Landing() {
  const { user } = useAuth();
  const { t } = useI18n();
  const [products, setProducts] = useState<ShopProduct[] | null>(null);

  useEffect(() => {
    api
      .getProducts({ sort: "rating" })
      .then((r) => setProducts(((r?.products ?? []) as ShopProduct[]).slice(0, 6)))
      .catch(() => setProducts([]));
  }, []);

  const thirdLink = user
    ? { href: "/orders", label: t("nav.orders") }
    : { href: "/login", label: t("common.signIn") };

  return (
    <div className="flex min-h-screen flex-col bg-background">
      {/* Ultra-minimal single-row header */}
      <header className="sticky top-0 z-40 border-b border-border/40 bg-background/80 backdrop-blur-xl supports-backdrop-filter:bg-background/70">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link
            href="/shop"
            className="text-[15px] font-medium tracking-[-0.025em] text-foreground transition-opacity hover:opacity-75"
          >
            {t("brand.name")}
          </Link>

          <nav aria-label="Main navigation" className="flex items-center gap-6 sm:gap-8">
            <Link
              href="/shop/products"
              className="text-xs tracking-wide text-muted-foreground transition-colors hover:text-foreground sm:text-[13px]"
            >
              {t("common.products")}
            </Link>
            <Link
              href="/shop/assistant"
              className="text-xs tracking-wide text-muted-foreground transition-colors hover:text-foreground sm:text-[13px]"
            >
              {t("nav.assistant")}
            </Link>
            <Link
              href={thirdLink.href}
              className="text-xs tracking-wide text-muted-foreground transition-colors hover:text-foreground sm:text-[13px]"
            >
              {thirdLink.label}
            </Link>
          </nav>

          <div className="flex items-center gap-1 sm:gap-1.5">
            <LanguageToggle />
            <ThemeToggle />
            <Link
              href={user ? "/cart" : "/login"}
              aria-label={t("nav.cart")}
              className="inline-flex size-8 items-center justify-center rounded-full text-foreground/80 transition-colors hover:bg-muted/60 hover:text-foreground"
            >
              <ShoppingBag className="size-4" strokeWidth={1.75} aria-hidden />
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        <WowHero featuredProducts={(products ?? []).slice(0, 2)} showExploreCta />

        {/* Curated borderless 3-column showcase */}
        <section className="mx-auto max-w-6xl px-4 pb-24 pt-6 sm:px-6 sm:pt-10">
          <div className="mb-10 flex items-baseline justify-between border-b border-border/40 pb-4">
            <h2 className="text-sm font-medium tracking-wide text-foreground">
              {t("gallery.curatedTitle")}
            </h2>
            <Link
              href="/shop/products"
              className="inline-flex items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
            >
              <span>{t("gallery.viewAll")}</span>
              <ArrowRight className="size-3.5" aria-hidden />
            </Link>
          </div>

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
          ) : (
            <div className="grid grid-cols-1 gap-x-8 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
              {products.map((p) => (
                <ProductGridCard key={p.id} product={p} />
              ))}
            </div>
          )}
        </section>
      </main>

      <footer className="border-t border-border/40">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-4 py-8 text-xs text-muted-foreground sm:flex-row sm:px-6">
          <span>{t("shopLayout.footerTagline")}</span>
          <div className="flex items-center gap-6">
            <Link href="/shop" className="transition-colors hover:text-foreground">
              {t("hero.exploreStore")}
            </Link>
            <Link href={REPO_URL} className="transition-colors hover:text-foreground">
              GitHub
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
