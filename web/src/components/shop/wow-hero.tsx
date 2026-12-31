"use client";

import { useRef, useState, type FormEvent, type MouseEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  motion,
  useMotionValue,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
} from "framer-motion";
import { ArrowRight, Sparkles } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { formatPrice } from "@/lib/format";
import { productImageUrl } from "@/lib/images";
import { EASE_OUT } from "@/lib/motion";
import type { ShopProduct } from "@/components/shop/product-grid-card";

interface WowHeroProps {
  featuredProducts: ShopProduct[];
  showExploreCta?: boolean;
}

const SPRING_PARALLAX = { stiffness: 120, damping: 24, mass: 0.7 } as const;
const SPRING_TILT = { stiffness: 160, damping: 22, mass: 0.6 } as const;

export function WowHero({ featuredProducts, showExploreCta = false }: WowHeroProps) {
  const { t, locale } = useI18n();
  const router = useRouter();
  const reduce = useReducedMotion();
  const heroRef = useRef<HTMLElement | null>(null);
  const [query, setQuery] = useState("");

  // Normalized pointer coordinates in [-0.5, 0.5]
  const rawX = useMotionValue(0);
  const rawY = useMotionValue(0);
  const smoothX = useSpring(rawX, SPRING_PARALLAX);
  const smoothY = useSpring(rawY, SPRING_PARALLAX);
  const tiltX = useSpring(rawX, SPRING_TILT);
  const tiltY = useSpring(rawY, SPRING_TILT);

  // Subtle GPU-composited parallax for aurora ribbons
  const auroraX = useTransform(smoothX, [-0.5, 0.5], [-28, 28]);
  const auroraY = useTransform(smoothY, [-0.5, 0.5], [-18, 18]);
  const auroraAltX = useTransform(smoothX, [-0.5, 0.5], [22, -22]);
  const auroraAltY = useTransform(smoothY, [-0.5, 0.5], [14, -14]);

  // 3D micro-tilt & opposite parallax for the two floating featured products
  const leftRotateY = useTransform(tiltX, [-0.5, 0.5], [-9, 9]);
  const leftRotateX = useTransform(tiltY, [-0.5, 0.5], [7, -7]);
  const leftX = useTransform(smoothX, [-0.5, 0.5], [-14, 14]);
  const leftY = useTransform(smoothY, [-0.5, 0.5], [-10, 10]);

  const rightRotateY = useTransform(tiltX, [-0.5, 0.5], [-9, 9]);
  const rightRotateX = useTransform(tiltY, [-0.5, 0.5], [7, -7]);
  const rightX = useTransform(smoothX, [-0.5, 0.5], [14, -14]);
  const rightY = useTransform(smoothY, [-0.5, 0.5], [10, -10]);

  // Scroll-linked fade & lift out for floating products
  const { scrollYProgress } = useScroll({
    target: heroRef,
    offset: ["start start", "end start"],
  });
  const floatOpacity = useTransform(scrollYProgress, [0, 0.55], [1, 0]);
  const floatScrollY = useTransform(scrollYProgress, [0, 0.6], [0, -56]);

  function handleMouseMove(e: MouseEvent<HTMLElement>) {
    if (reduce) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    rawX.set((e.clientX - rect.left) / rect.width - 0.5);
    rawY.set((e.clientY - rect.top) / rect.height - 0.5);
  }

  function handleMouseLeave() {
    rawX.set(0);
    rawY.set(0);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = query.trim();
    router.push(trimmed ? `/shop/assistant?q=${encodeURIComponent(trimmed)}` : "/shop/assistant");
  }

  const headline = t("hero.headline");
  const tokens = locale === "zh" ? Array.from(headline) : headline.split(" ");
  const tokenDelay = locale === "zh" ? 0.032 : 0.065;

  const quickPrompts = [t("hero.quick1"), t("hero.quick2"), t("hero.quick3")];
  const leftProduct = featuredProducts[0] ?? null;
  const rightProduct = featuredProducts[1] ?? null;

  return (
    <section
      ref={heroRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className="relative isolate flex min-h-[72vh] items-center justify-center overflow-hidden bg-background px-4 py-24 sm:min-h-[78vh] sm:px-6 sm:py-32"
    >
      {/* Breathing pearlescent aurora ribbons */}
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 overflow-hidden">
        <motion.div
          style={reduce ? undefined : { x: auroraX, y: auroraY }}
          className="absolute left-1/2 top-[18%] h-[420px] w-[760px] -translate-x-1/2"
        >
          <div
            className="wow-aurora-primary size-full rounded-full blur-3xl"
            style={{
              background:
                "radial-gradient(ellipse at 35% 45%, oklch(0.84 0.08 235 / 32%), transparent 62%), radial-gradient(ellipse at 70% 55%, oklch(0.88 0.07 85 / 28%), transparent 60%)",
            }}
          />
        </motion.div>
        <motion.div
          style={reduce ? undefined : { x: auroraAltX, y: auroraAltY }}
          className="absolute left-1/2 top-[34%] h-[340px] w-[620px] -translate-x-1/2"
        >
          <div
            className="wow-aurora-secondary size-full rounded-full blur-3xl"
            style={{
              background:
                "radial-gradient(ellipse at 50% 50%, oklch(0.86 0.025 260 / 34%), transparent 65%), radial-gradient(ellipse at 25% 60%, oklch(0.82 0.07 280 / 20%), transparent 60%)",
            }}
          />
        </motion.div>
      </div>

      {/* Left floating 3D product (desktop only) */}
      {leftProduct && (
        <motion.div
          style={
            reduce
              ? undefined
              : {
                  opacity: floatOpacity,
                  y: floatScrollY,
                  perspective: 1000,
                }
          }
          className="pointer-events-auto absolute left-6 top-[46%] hidden -translate-y-1/2 lg:block xl:left-14"
        >
          <motion.div
            initial={reduce ? undefined : { opacity: 0, x: -24, scale: 0.94 }}
            animate={reduce ? undefined : { opacity: 1, x: 0, scale: 1 }}
            transition={{ type: "spring", stiffness: 200, damping: 24, delay: 0.2 }}
            style={
              reduce
                ? undefined
                : {
                    x: leftX,
                    y: leftY,
                    rotateX: leftRotateX,
                    rotateY: leftRotateY,
                    transformStyle: "preserve-3d",
                  }
            }
          >
            <motion.div
              animate={reduce ? undefined : { y: [-5, 5, -5] }}
              transition={reduce ? undefined : { duration: 7.5, repeat: Infinity, ease: "easeInOut" }}
            >
              <Link
                href={`/shop/products/${leftProduct.id}`}
                className="group block w-40 xl:w-48"
              >
                <div className="overflow-hidden rounded-2xl bg-[#F5F5F5] shadow-[0_24px_48px_-24px_rgba(0,0,0,0.22)] ring-1 ring-black/[0.04] transition-transform duration-500 ease-out group-hover:scale-[1.03] dark:bg-zinc-900 dark:ring-white/[0.07]">
                  <div className="aspect-[4/5] overflow-hidden">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={productImageUrl(
                        leftProduct.id,
                        400,
                        500,
                        leftProduct.image_url,
                        leftProduct.category,
                        leftProduct.name,
                      )}
                      alt={leftProduct.name}
                      className="size-full object-cover transition-transform duration-700 ease-out group-hover:scale-105"
                    />
                  </div>
                </div>
                <div className="mt-2.5 flex items-baseline justify-between gap-2 px-0.5 opacity-80 transition-opacity group-hover:opacity-100">
                  <span className="truncate text-xs font-medium text-foreground">
                    {leftProduct.name}
                  </span>
                  <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
                    {formatPrice(leftProduct.price)}
                  </span>
                </div>
              </Link>
            </motion.div>
          </motion.div>
        </motion.div>
      )}

      {/* Right floating 3D product (desktop only) */}
      {rightProduct && (
        <motion.div
          style={
            reduce
              ? undefined
              : {
                  opacity: floatOpacity,
                  y: floatScrollY,
                  perspective: 1000,
                }
          }
          className="pointer-events-auto absolute right-6 top-[54%] hidden -translate-y-1/2 lg:block xl:right-14"
        >
          <motion.div
            initial={reduce ? undefined : { opacity: 0, x: 24, scale: 0.94 }}
            animate={reduce ? undefined : { opacity: 1, x: 0, scale: 1 }}
            transition={{ type: "spring", stiffness: 200, damping: 24, delay: 0.3 }}
            style={
              reduce
                ? undefined
                : {
                    x: rightX,
                    y: rightY,
                    rotateX: rightRotateX,
                    rotateY: rightRotateY,
                    transformStyle: "preserve-3d",
                  }
            }
          >
            <motion.div
              animate={reduce ? undefined : { y: [5, -5, 5] }}
              transition={reduce ? undefined : { duration: 8.5, repeat: Infinity, ease: "easeInOut" }}
            >
              <Link
                href={`/shop/products/${rightProduct.id}`}
                className="group block w-40 xl:w-48"
              >
                <div className="overflow-hidden rounded-2xl bg-[#F5F5F5] shadow-[0_24px_48px_-24px_rgba(0,0,0,0.22)] ring-1 ring-black/[0.04] transition-transform duration-500 ease-out group-hover:scale-[1.03] dark:bg-zinc-900 dark:ring-white/[0.07]">
                  <div className="aspect-[4/5] overflow-hidden">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={productImageUrl(
                        rightProduct.id,
                        400,
                        500,
                        rightProduct.image_url,
                        rightProduct.category,
                        rightProduct.name,
                      )}
                      alt={rightProduct.name}
                      className="size-full object-cover transition-transform duration-700 ease-out group-hover:scale-105"
                    />
                  </div>
                </div>
                <div className="mt-2.5 flex items-baseline justify-between gap-2 px-0.5 opacity-80 transition-opacity group-hover:opacity-100">
                  <span className="truncate text-xs font-medium text-foreground">
                    {rightProduct.name}
                  </span>
                  <span className="shrink-0 text-xs tabular-nums text-muted-foreground">
                    {formatPrice(rightProduct.price)}
                  </span>
                </div>
              </Link>
            </motion.div>
          </motion.div>
        </motion.div>
      )}

      {/* Center focal content */}
      <div className="relative z-10 mx-auto w-full max-w-2xl text-center">
        <h1
          key={locale}
          aria-label={headline}
          className="text-balance text-4xl font-semibold tracking-[-0.035em] text-foreground sm:text-6xl sm:leading-[1.08]"
        >
          {tokens.map((token, idx) => (
            <motion.span
              key={`${locale}-${idx}-${token}`}
              initial={reduce ? false : { opacity: 0, filter: "blur(10px)", y: 14 }}
              animate={{ opacity: 1, filter: "blur(0px)", y: 0 }}
              transition={
                reduce
                  ? { duration: 0 }
                  : {
                      type: "spring",
                      stiffness: 260,
                      damping: 26,
                      delay: idx * tokenDelay,
                    }
              }
              className="inline-block"
            >
              {token}
              {locale === "en" && idx < tokens.length - 1 ? "\u00A0" : ""}
            </motion.span>
          ))}
        </h1>

        <motion.p
          initial={reduce ? false : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={reduce ? { duration: 0 } : { duration: 0.5, delay: 0.28, ease: EASE_OUT }}
          className="mx-auto mt-5 max-w-md text-pretty text-sm leading-relaxed text-muted-foreground sm:text-base"
        >
          {t("hero.subtitle")}
        </motion.p>

        {/* Single iridescent hairline AI search capsule */}
        <motion.form
          onSubmit={handleSubmit}
          initial={reduce ? false : { opacity: 0, y: 14, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={reduce ? { duration: 0 } : { type: "spring", stiffness: 240, damping: 26, delay: 0.36 }}
          className="mx-auto mt-10 max-w-xl"
        >
          <div className="wow-capsule-border rounded-full p-[1.25px] shadow-[0_12px_40px_-16px_rgba(0,0,0,0.16)] transition-shadow duration-300 focus-within:shadow-[0_16px_48px_-14px_rgba(0,0,0,0.22)] dark:shadow-[0_16px_48px_-18px_rgba(0,0,0,0.7)]">
            <div className="flex items-center gap-2 rounded-full bg-background/85 py-1.5 pl-4 pr-1.5 backdrop-blur-xl dark:bg-zinc-950/85">
              <Sparkles className="size-4 shrink-0 text-muted-foreground/75" aria-hidden />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t("hero.searchPlaceholder")}
                aria-label={t("hero.searchPlaceholder")}
                className="h-10 min-w-0 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground/65 sm:text-[15px]"
              />
              <button
                type="submit"
                className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-full bg-foreground px-4 text-xs font-medium text-background transition-transform duration-200 hover:opacity-90 active:scale-95 sm:px-5 sm:text-sm"
              >
                <span>{t("hero.searchSubmit")}</span>
                <ArrowRight className="size-3.5" aria-hidden />
              </button>
            </div>
          </div>
        </motion.form>

        {/* 3 borderless ultra-light quick prompts */}
        <motion.div
          initial={reduce ? false : { opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={reduce ? { duration: 0 } : { duration: 0.5, delay: 0.5 }}
          className="mt-5 flex flex-wrap items-center justify-center gap-x-6 gap-y-2"
        >
          {quickPrompts.map((prompt) => (
            <Link
              key={prompt}
              href={`/shop/assistant?q=${encodeURIComponent(prompt)}`}
              className="text-xs text-muted-foreground/70 transition-colors hover:text-foreground"
            >
              {prompt}
            </Link>
          ))}
        </motion.div>

        {showExploreCta && (
          <motion.div
            initial={reduce ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={reduce ? { duration: 0 } : { duration: 0.5, delay: 0.58 }}
            className="mt-8"
          >
            <Link
              href="/shop"
              className="inline-flex items-center gap-1.5 text-xs font-medium tracking-wide text-foreground/80 underline-offset-4 transition-colors hover:text-foreground hover:underline"
            >
              <span>{t("hero.exploreStore")}</span>
              <ArrowRight className="size-3.5" aria-hidden />
            </Link>
          </motion.div>
        )}
      </div>
    </section>
  );
}
