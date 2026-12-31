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
import { EASE_OUT } from "@/lib/motion";

interface WowHeroProps {
  showExploreCta?: boolean;
}

const SPRING_PARALLAX = { stiffness: 110, damping: 24, mass: 0.75 } as const;
const SPRING_TILT = { stiffness: 150, damping: 22, mass: 0.65 } as const;

export function WowHero({ showExploreCta = false }: WowHeroProps) {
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

  // GPU-composited parallax for aurora ribbons
  const auroraX = useTransform(smoothX, [-0.5, 0.5], [-28, 28]);
  const auroraY = useTransform(smoothY, [-0.5, 0.5], [-18, 18]);
  const auroraAltX = useTransform(smoothX, [-0.5, 0.5], [22, -22]);
  const auroraAltY = useTransform(smoothY, [-0.5, 0.5], [14, -14]);

  // Subtle 3D micro-tilt & opposite parallax for left/right glass sculptures
  const leftRotateY = useTransform(tiltX, [-0.5, 0.5], [-11, 11]);
  const leftRotateX = useTransform(tiltY, [-0.5, 0.5], [9, -9]);
  const leftX = useTransform(smoothX, [-0.5, 0.5], [-18, 18]);
  const leftY = useTransform(smoothY, [-0.5, 0.5], [-12, 12]);

  const rightRotateY = useTransform(tiltX, [-0.5, 0.5], [-11, 11]);
  const rightRotateX = useTransform(tiltY, [-0.5, 0.5], [9, -9]);
  const rightX = useTransform(smoothX, [-0.5, 0.5], [18, -18]);
  const rightY = useTransform(smoothY, [-0.5, 0.5], [12, -12]);

  // Scroll-linked smooth fade & upward drift for ambient sculptures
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

      {/* Left ambient glassmorphic orb + tilted orbital halo (desktop only) */}
      <motion.div
        aria-hidden
        style={
          reduce
            ? undefined
            : {
                opacity: floatOpacity,
                y: floatScrollY,
                perspective: 1000,
              }
        }
        className="pointer-events-none absolute left-4 top-[48%] hidden -translate-y-1/2 lg:block xl:left-14"
      >
        <motion.div
          initial={reduce ? false : { opacity: 0, x: -20, scale: 0.92 }}
          animate={{ opacity: 1, x: 0, scale: 1 }}
          transition={
            reduce
              ? { duration: 0 }
              : { type: "spring", stiffness: 160, damping: 24, delay: 0.18 }
          }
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
            animate={reduce ? undefined : { y: [-6, 6, -6] }}
            transition={
              reduce ? undefined : { duration: 9, repeat: Infinity, ease: "easeInOut" }
            }
            className="relative flex size-52 items-center justify-center opacity-80 xl:size-60 dark:opacity-85"
          >
            {/* Soft radial atmospheric halo blending into the aurora */}
            <div
              className="absolute inset-4 rounded-full blur-2xl"
              style={{
                background:
                  "radial-gradient(circle at 40% 35%, oklch(0.82 0.09 235 / 34%), oklch(0.84 0.07 285 / 18%) 55%, transparent 75%)",
              }}
            />

            {/* Ultra-thin tilted orbital halo ring */}
            <div className="absolute h-20 w-56 -rotate-[24deg] rounded-full border border-foreground/[0.08] shadow-[inset_0_0_18px_oklch(0.85_0.06_240/12%)] xl:h-24 xl:w-64 dark:border-white/[0.12]">
              <span
                className="absolute -right-1 top-1/2 size-2 -translate-y-1/2 rounded-full blur-[0.5px]"
                style={{
                  background:
                    "radial-gradient(circle, oklch(0.95 0.04 235 / 95%), oklch(0.78 0.1 255 / 40%) 70%, transparent)",
                }}
              />
            </div>

            {/* Primary frosted glass sphere with multi-layer specular refraction */}
            <div
              className="relative size-32 rounded-full backdrop-blur-md ring-1 ring-black/[0.06] xl:size-36 dark:ring-white/[0.14]"
              style={{
                background:
                  "radial-gradient(circle at 30% 26%, oklch(0.99 0.01 240 / 72%) 0%, oklch(0.88 0.05 235 / 26%) 38%, oklch(0.76 0.07 275 / 16%) 70%, oklch(0.88 0.06 85 / 22%) 100%)",
                boxShadow:
                  "inset 0 1px 2px rgba(255,255,255,0.55), inset 0 -10px 24px rgba(120,140,210,0.12), 0 24px 48px -28px rgba(15,23,42,0.22)",
              }}
            >
              {/* Soft inner specular crescent */}
              <div
                className="absolute left-3.5 top-3 h-8 w-12 -rotate-[28deg] rounded-full blur-sm"
                style={{
                  background:
                    "radial-gradient(ellipse, rgba(255,255,255,0.65), transparent 72%)",
                }}
              />
            </div>

            {/* Companion satellite glass orb */}
            <motion.div
              animate={reduce ? undefined : { y: [4, -4, 4], x: [-2, 2, -2] }}
              transition={
                reduce ? undefined : { duration: 6.5, repeat: Infinity, ease: "easeInOut" }
              }
              className="absolute right-6 top-6 size-9 rounded-full backdrop-blur-sm ring-1 ring-black/[0.05] xl:size-10 dark:ring-white/[0.14]"
              style={{
                background:
                  "radial-gradient(circle at 32% 28%, oklch(0.99 0.01 85 / 78%) 0%, oklch(0.88 0.06 85 / 28%) 48%, oklch(0.82 0.06 235 / 16%) 100%)",
                boxShadow: "inset 0 1px 1px rgba(255,255,255,0.6)",
              }}
            />
          </motion.div>
        </motion.div>
      </motion.div>

      {/* Right ambient frosted prism geometry + refractive halo (desktop only) */}
      <motion.div
        aria-hidden
        style={
          reduce
            ? undefined
            : {
                opacity: floatOpacity,
                y: floatScrollY,
                perspective: 1000,
              }
        }
        className="pointer-events-none absolute right-4 top-[52%] hidden -translate-y-1/2 lg:block xl:right-14"
      >
        <motion.div
          initial={reduce ? false : { opacity: 0, x: 20, scale: 0.92 }}
          animate={{ opacity: 1, x: 0, scale: 1 }}
          transition={
            reduce
              ? { duration: 0 }
              : { type: "spring", stiffness: 160, damping: 24, delay: 0.26 }
          }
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
            animate={reduce ? undefined : { y: [6, -6, 6] }}
            transition={
              reduce ? undefined : { duration: 10, repeat: Infinity, ease: "easeInOut" }
            }
            className="relative flex size-52 items-center justify-center opacity-80 xl:size-60 dark:opacity-85"
          >
            {/* Soft champagne / ice-blue back-glow */}
            <div
              className="absolute inset-4 rounded-full blur-2xl"
              style={{
                background:
                  "radial-gradient(circle at 58% 45%, oklch(0.87 0.07 85 / 30%), oklch(0.80 0.08 235 / 20%) 58%, transparent 78%)",
              }}
            />

            {/* Concentric refractive hairline halo */}
            <div className="absolute size-36 rounded-full border border-foreground/[0.07] xl:size-40 dark:border-white/[0.1]" />

            {/* Primary tilted frosted glass prism shard */}
            <div
              className="relative h-40 w-24 rotate-[16deg] overflow-hidden rounded-[28px] backdrop-blur-md ring-1 ring-black/[0.06] xl:h-44 xl:w-26 dark:ring-white/[0.14]"
              style={{
                background:
                  "linear-gradient(148deg, oklch(0.99 0.01 240 / 52%) 0%, oklch(0.88 0.05 235 / 20%) 45%, oklch(0.88 0.06 85 / 24%) 100%)",
                boxShadow:
                  "inset 0 1px 1.5px rgba(255,255,255,0.52), 0 24px 48px -28px rgba(15,23,42,0.2)",
              }}
            >
              {/* Diagonal internal prism sheen */}
              <div
                className="absolute -inset-y-6 left-1/3 w-8 rotate-[18deg] blur-md"
                style={{
                  background:
                    "linear-gradient(180deg, transparent, rgba(255,255,255,0.48), transparent)",
                }}
              />
            </div>

            {/* Secondary intersecting slim frosted glass facet */}
            <motion.div
              animate={reduce ? undefined : { y: [-3, 3, -3] }}
              transition={
                reduce ? undefined : { duration: 7.5, repeat: Infinity, ease: "easeInOut" }
              }
              className="absolute bottom-7 left-8 h-24 w-14 -rotate-[18deg] rounded-[20px] backdrop-blur-md ring-1 ring-black/[0.05] xl:h-28 xl:w-16 dark:ring-white/[0.12]"
              style={{
                background:
                  "linear-gradient(160deg, oklch(0.95 0.03 265 / 42%) 0%, oklch(0.84 0.07 235 / 16%) 60%, oklch(0.90 0.05 85 / 18%) 100%)",
                boxShadow: "inset 0 1px 1px rgba(255,255,255,0.45)",
              }}
            />

            {/* Small luminous pearl accent orb */}
            <div
              className="absolute right-8 top-9 size-7 rounded-full backdrop-blur-sm ring-1 ring-black/[0.05] xl:size-8 dark:ring-white/[0.14]"
              style={{
                background:
                  "radial-gradient(circle at 30% 30%, oklch(0.99 0.01 240 / 82%) 0%, oklch(0.85 0.07 235 / 26%) 55%, transparent 100%)",
                boxShadow: "inset 0 1px 1px rgba(255,255,255,0.65)",
              }}
            />
          </motion.div>
        </motion.div>
      </motion.div>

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
