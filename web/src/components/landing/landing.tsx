"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import {
  Store,
  ShoppingBag,
  Package,
  BadgePercent,
  Star,
  Boxes,
  LifeBuoy,
  ArrowRight,
  Workflow,
  Database,
  Cpu,
  type LucideIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { LanguageToggle } from "@/components/ui/language-toggle";
import { useI18n } from "@/lib/i18n";
import { heroStagger, heroItem, listStagger, listItem, cardHover, instant } from "@/lib/motion";

const REPO_URL = "https://github.com/Duhongx1n/shopgraph";

interface AgentCard {
  name: string;
  blurb: string;
  icon: LucideIcon;
}

const AGENTS: AgentCard[] = [
  { name: "Product Discovery", blurb: "Hybrid pgvector semantic + keyword search and recommendations.", icon: ShoppingBag },
  { name: "Order Management", blurb: "Track orders, shipments, and HITL return/replace approvals.", icon: Package },
  { name: "Pricing & Promotions", blurb: "Live deals, coupons, and price history breakdowns.", icon: BadgePercent },
  { name: "Reviews & Sentiment", blurb: "Summarized customer reviews and sentiment signals.", icon: Star },
  { name: "Inventory & Fulfillment", blurb: "Real-time stock checks and shipping estimates via MCP.", icon: Boxes },
  { name: "Merchant Ops", blurb: "Store analytics, operations, and internal support workflows.", icon: LifeBuoy },
];

const STACK = [
  "LangGraph",
  "A2A 1.0 + MCP 2.x",
  "OAuth 2.1 JWKS",
  "Next.js 16",
  "PostgreSQL + pgvector",
  "OpenTelemetry → Aspire",
];

export function Landing() {
  const reduce = useReducedMotion();
  const { t } = useI18n();

  return (
    <div className="min-h-screen bg-background bg-ambient-mesh">
      {/* Nav */}
      <header className="sticky top-0 z-30 border-b border-border/60 bg-background/75 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex size-8 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-primary/80 shadow-sm shadow-primary/25">
              <Store className="size-4 text-primary-foreground" />
            </div>
            <span className="text-sm font-semibold tracking-tight">
              {t("brand.name")}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <LanguageToggle />
            <ThemeToggle />
            <Button render={<Link href={REPO_URL} />} variant="ghost" size="sm">
              <span className="max-sm:sr-only">GitHub</span>
              <ArrowRight className="size-3.5" />
            </Button>
            <Button render={<Link href="/login" />} size="sm">
              {t("common.signIn")}
            </Button>
          </div>
        </div>
      </header>

      {/* Hero */}
      <motion.section
        variants={reduce ? instant : heroStagger}
        initial="hidden"
        animate="visible"
        className="mx-auto max-w-3xl px-4 pb-12 pt-16 text-center sm:px-6 sm:pt-24"
      >
        <motion.span
          variants={reduce ? instant : heroItem}
          className="inline-flex items-center gap-1.5 rounded-full border border-border/70 bg-card/80 px-3.5 py-1 text-xs font-medium text-muted-foreground shadow-xs backdrop-blur-md"
        >
          <Cpu className="size-3.5 text-primary" />
          5+1 specialist agents · LangGraph + A2A 1.0
        </motion.span>
        <motion.h1
          variants={reduce ? instant : heroItem}
          className="mt-6 text-balance text-4xl font-bold tracking-tight sm:text-6xl"
        >
          A multi-agent platform for{" "}
          <span className="bg-gradient-to-r from-primary via-primary to-info bg-clip-text text-transparent">
            e-commerce
          </span>
        </motion.h1>
        <motion.p
          variants={reduce ? instant : heroItem}
          className="mx-auto mt-5 max-w-xl text-pretty text-base leading-relaxed text-muted-foreground sm:text-lg"
        >
          Product discovery, orders, pricing, reviews, inventory, and merchant
          ops — orchestrated by LangGraph over A2A 1.0 and MCP 2.x with
          human-in-the-loop approvals.
        </motion.p>
        <motion.div
          variants={reduce ? instant : heroItem}
          className="mt-9 flex flex-wrap items-center justify-center gap-3"
        >
          <Button render={<Link href="/shop" />} size="xl" className="rounded-full px-7 shadow-md shadow-primary/20">
            Try the demo <ArrowRight data-icon="inline-end" aria-hidden />
          </Button>
          <Button
            render={<Link href={REPO_URL} />}
            variant="outline"
            size="xl"
            className="rounded-full bg-card/70 px-7 backdrop-blur-sm"
          >
            View on GitHub
          </Button>
        </motion.div>
        <motion.div
          variants={reduce ? instant : heroItem}
          className="mt-9 flex flex-wrap items-center justify-center gap-2"
        >
          {STACK.map((s) => (
            <span
              key={s}
              className="rounded-full border border-border/70 bg-card/70 px-3 py-1 text-xs font-medium text-muted-foreground backdrop-blur-sm"
            >
              {s}
            </span>
          ))}
        </motion.div>
      </motion.section>

      {/* Architecture flow */}
      <section className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
        <div className="grid items-stretch gap-3 sm:grid-cols-4">
          {[
            { label: "Next.js frontend", sub: "Storefront + /lab", icon: Store },
            { label: "Orchestrator", sub: "5 LangGraph modes", icon: Workflow },
            { label: "5+1 specialist agents", sub: "A2A 1.0 + MCP 2.x", icon: Cpu },
            { label: "PostgreSQL + Redis", sub: "pgvector + checkpoints", icon: Database },
          ].map((n, i) => (
            <motion.div
              key={n.label}
              variants={reduce ? undefined : cardHover}
              initial="rest"
              whileHover="hover"
              className="relative"
            >
              <div className="surface-elevated flex h-full flex-col items-center rounded-2xl border border-border/70 bg-card/90 p-5 text-center backdrop-blur-sm">
                <div className="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                  <n.icon className="size-5" />
                </div>
                <p className="mt-3 text-sm font-semibold tracking-tight">{n.label}</p>
                <p className="mt-0.5 text-xs text-muted-foreground">{n.sub}</p>
              </div>
              {i < 3 && (
                <ArrowRight className="absolute -right-2.5 top-1/2 hidden size-4 -translate-y-1/2 text-muted-foreground/50 sm:block" />
              )}
            </motion.div>
          ))}
        </div>
      </section>

      {/* Agents grid */}
      <section className="mx-auto max-w-5xl px-4 py-12 sm:px-6">
        <h2 className="text-center text-2xl font-bold tracking-tight">
          Meet the agents
        </h2>
        <p className="mt-1.5 text-center text-sm text-muted-foreground">
          Each specialist owns its domain tools, prompts, and protocol boundaries.
        </p>
        <motion.div
          variants={reduce ? undefined : listStagger}
          initial={reduce ? undefined : "hidden"}
          animate={reduce ? undefined : "visible"}
          className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
        >
          {AGENTS.map((a) => (
            <motion.div
              key={a.name}
              variants={reduce ? undefined : listItem}
              whileHover={reduce ? undefined : { y: -4 }}
              className="surface-elevated rounded-2xl border border-border/70 bg-card/90 p-5 transition-colors hover:border-primary/30"
            >
              <div className="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <a.icon className="size-4.5" />
              </div>
              <p className="mt-3.5 text-sm font-semibold tracking-tight">{a.name}</p>
              <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{a.blurb}</p>
            </motion.div>
          ))}
        </motion.div>
      </section>

      {/* CTA */}
      <section className="mx-auto max-w-3xl px-4 py-14 text-center sm:px-6">
        <div className="surface-elevated rounded-3xl border border-border/70 bg-card/90 p-9 backdrop-blur-md">
          <h2 className="text-2xl font-bold tracking-tight">
            See the agents collaborate
          </h2>
          <p className="mx-auto mt-2.5 max-w-md text-sm leading-relaxed text-muted-foreground">
            Sign in with a demo account or browse the storefront to search
            products, track orders, and compare LangGraph orchestration modes.
          </p>
          <Button render={<Link href="/shop" />} size="xl" className="mt-6 rounded-full px-8 shadow-md shadow-primary/20">
            Launch the demo <ArrowRight data-icon="inline-end" aria-hidden />
          </Button>
        </div>
      </section>

      <footer className="mx-auto max-w-6xl px-4 py-8 text-center text-xs text-muted-foreground sm:px-6">
        ShopGraph · LangGraph Multi-Agent E-Commerce Platform ·{" "}
        <Link href={REPO_URL} className="text-primary hover:underline">
          GitHub
        </Link>
      </footer>
    </div>
  );
}
