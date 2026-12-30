"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Bot } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { pageEnter, listStagger, listItem, instant } from "@/lib/motion";
import { ProductGridCard, type ShopProduct } from "@/components/shop/product-grid-card";
import { SectionHeader } from "@/components/ui/section-header";
import { Skeleton } from "@/components/ui/skeleton";
import { categoryImageUrl } from "@/lib/images";
import { DEMO_SCENARIOS, shopAssistantHref } from "@/lib/scenarios";
import { ScenarioCard } from "@/components/demo/scenario-card";
import { useI18n } from "@/lib/i18n";

export default function ShopHome() {
  const reduce = useReducedMotion();
  const { t } = useI18n();
  const [products, setProducts] = useState<ShopProduct[] | null>(null);
  const [categories, setCategories] = useState<string[]>([]);

  useEffect(() => {
    api
      .getProducts({ sort: "rating" })
      .then((r) => {
        setProducts(((r?.products ?? []) as ShopProduct[]).slice(0, 8));
        setCategories((r?.categories ?? []).slice(0, 5));
      })
      .catch(() => setProducts([]));
  }, []);

  return (
    <motion.div
      variants={reduce ? instant : pageEnter}
      initial="hidden"
      animate="visible"
    >
      {/* Hero */}
      <section className="border-b bg-gradient-to-b from-muted/50 to-background">
        <div className="mx-auto max-w-7xl px-4 py-16 text-center sm:px-6 sm:py-20">
          <span className="inline-flex items-center gap-1.5 rounded-full border bg-card px-3 py-1 text-xs font-medium text-muted-foreground">
            <Bot className="size-3.5 text-primary" aria-hidden />
            {t("shopHome.badge")}
          </span>
          <h1 className="mt-5 text-balance text-4xl font-bold tracking-tight sm:text-5xl">
            {t("shopHome.title")}
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-pretty text-muted-foreground sm:text-lg">
            {t("shopHome.subtitle")}
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Button render={<Link href="/shop/assistant" />} size="xl" className="shadow-sm">
              <Bot data-icon="inline-start" aria-hidden /> {t("shopHome.askAssistant")}
            </Button>
            <Button render={<Link href="/shop/products" />} variant="outline" size="xl">
              {t("common.browseProducts")} <ArrowRight data-icon="inline-end" aria-hidden />
            </Button>
          </div>
          <p className="mt-3 text-xs text-muted-foreground/70">
            {t("shopHome.tryExamples")}
          </p>
        </div>
      </section>

      {/* Demo scenarios — visible without login */}
      <div className="border-b bg-muted/30">
        <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
          <SectionHeader
            eyebrow={t("shopHome.scenariosEyebrow")}
            title={t("shopHome.scenariosTitle")}
          />
          <p className="mb-6 max-w-xl text-sm text-muted-foreground">
            {t("shopHome.scenariosDesc")}
          </p>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {DEMO_SCENARIOS.map((s) => (
              <ScenarioCard
                key={s.id}
                scenario={s}
                href={shopAssistantHref(s.prompt)}
              />
            ))}
          </div>
        </div>
      </div>

      <div className="mx-auto max-w-7xl space-y-12 px-4 py-12 sm:px-6">
        {/* Categories */}
        {categories.length > 0 && (
          <section>
            <SectionHeader title={t("shopHome.categoriesTitle")} />
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
              {categories.map((c) => (
                <Link
                  key={c}
                  href={`/shop/products?category=${encodeURIComponent(c)}`}
                  className="group/cat overflow-hidden rounded-xl ring-1 ring-foreground/10"
                >
                  <div className="relative aspect-[4/3] bg-muted">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={categoryImageUrl(c, 320, 240)}
                      alt={c}
                      className="size-full object-cover transition-transform duration-300 group-hover/cat:scale-105"
                    />
                    <div className="absolute inset-0 flex items-end bg-gradient-to-t from-black/60 to-transparent p-2">
                      <span className="text-sm font-medium text-white">{c}</span>
                    </div>
                  </div>
                </Link>
              ))}
            </div>
          </section>
        )}

        {/* Featured */}
        <section>
          <SectionHeader
            eyebrow={t("shopHome.featuredEyebrow")}
            title={t("shopHome.featuredTitle")}
            action={
              <Link href="/shop/products" className="text-sm font-medium text-primary hover:underline">
                {t("common.viewAll")}
              </Link>
            }
          />
          {products == null ? (
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
              {Array.from({ length: 8 }).map((_, i) => (
                <Skeleton key={i} className="aspect-[4/3] w-full rounded-xl" />
              ))}
            </div>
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
        </section>
      </div>
    </motion.div>
  );
}
