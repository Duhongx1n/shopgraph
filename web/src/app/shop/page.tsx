"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, Bot } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { pageEnter, heroStagger, heroItem, listStagger, listItem, cardHover, instant } from "@/lib/motion";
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
      <section className="border-b border-border/70 bg-ambient-mesh">
        <motion.div
          variants={reduce ? instant : heroStagger}
          initial="hidden"
          animate="visible"
          className="mx-auto max-w-7xl px-4 py-18 text-center sm:px-6 sm:py-24"
        >
          <motion.span
            variants={reduce ? instant : heroItem}
            className="inline-flex items-center gap-1.5 rounded-full border border-border/70 bg-card/85 px-3.5 py-1 text-xs font-medium text-muted-foreground shadow-xs backdrop-blur-md"
          >
            <Bot className="size-3.5 text-primary" aria-hidden />
            {t("shopHome.badge")}
          </motion.span>
          <motion.h1
            variants={reduce ? instant : heroItem}
            className="mt-6 text-balance text-4xl font-bold tracking-tight sm:text-6xl"
          >
            {t("shopHome.title")}
          </motion.h1>
          <motion.p
            variants={reduce ? instant : heroItem}
            className="mx-auto mt-5 max-w-xl text-pretty leading-relaxed text-muted-foreground sm:text-lg"
          >
            {t("shopHome.subtitle")}
          </motion.p>
          <motion.div
            variants={reduce ? instant : heroItem}
            className="mt-9 flex flex-wrap items-center justify-center gap-3"
          >
            <Button render={<Link href="/shop/assistant" />} size="xl" className="rounded-full px-7 shadow-md shadow-primary/20">
              <Bot data-icon="inline-start" aria-hidden /> {t("shopHome.askAssistant")}
            </Button>
            <Button render={<Link href="/shop/products" />} variant="outline" size="xl" className="rounded-full bg-card/75 px-7 backdrop-blur-sm">
              {t("common.browseProducts")} <ArrowRight data-icon="inline-end" aria-hidden />
            </Button>
          </motion.div>
          <motion.p
            variants={reduce ? instant : heroItem}
            className="mt-4 text-xs text-muted-foreground/80"
          >
            {t("shopHome.tryExamples")}
          </motion.p>
        </motion.div>
      </section>

      {/* Demo scenarios — visible without login */}
      <div className="border-b border-border/70 bg-muted/25">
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
                <motion.div
                  key={c}
                  variants={reduce ? undefined : cardHover}
                  initial="rest"
                  whileHover="hover"
                  whileTap="tap"
                >
                  <Link
                    href={`/shop/products?category=${encodeURIComponent(c)}`}
                    className="group/cat surface-elevated block overflow-hidden rounded-2xl border border-border/70"
                  >
                    <div className="relative aspect-[4/3] bg-muted">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={categoryImageUrl(c, 320, 240)}
                        alt={c}
                        className="size-full object-cover transition-transform duration-500 ease-out group-hover/cat:scale-105"
                      />
                      <div className="absolute inset-0 flex items-end bg-gradient-to-t from-black/70 via-black/15 to-transparent p-3">
                        <span className="text-sm font-semibold tracking-tight text-white">{c}</span>
                      </div>
                    </div>
                  </Link>
                </motion.div>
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
