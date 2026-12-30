/**
 * Shared Motion (framer-motion) physics & variants for ShopGraph.
 *
 * Guidelines:
 * - Animate only GPU-composited properties (`transform`, `opacity`).
 * - Prefer physical springs for interactive state changes and micro-feedback.
 * - Root `<MotionConfig reducedMotion="user">` handles OS reduced-motion
 *   globally; components can also pass {@link instant} via `useReducedMotion`.
 */
import type { Transition, Variants } from "framer-motion";

/** Standard ease-out curve for crisp non-spring transitions. */
export const EASE_OUT: Transition["ease"] = [0.16, 1, 0.3, 1];

export const DURATION = {
  fast: 0.16,
  base: 0.24,
  slow: 0.38,
} as const;

/** Snappy spring for interactive micro-feedback (layoutId pills, hover/tap). */
export const SPRING_SNAPPY: Transition = {
  type: "spring",
  stiffness: 420,
  damping: 32,
  mass: 0.8,
};

/** Gentle spring for cards, messages, and section entrances. */
export const SPRING_GENTLE: Transition = {
  type: "spring",
  stiffness: 280,
  damping: 28,
  mass: 0.9,
};

/** Page / route content enter. */
export const pageEnter: Variants = {
  hidden: { opacity: 0, y: 10 },
  visible: {
    opacity: 1,
    y: 0,
    transition: { duration: DURATION.base, ease: EASE_OUT },
  },
};

/** Editorial hero stagger container. */
export const heroStagger: Variants = {
  hidden: {},
  visible: {
    transition: { staggerChildren: 0.06, delayChildren: 0.02 },
  },
};

/** Hero child item. */
export const heroItem: Variants = {
  hidden: { opacity: 0, y: 12 },
  visible: {
    opacity: 1,
    y: 0,
    transition: SPRING_GENTLE,
  },
};

/** Container that staggers its children (use with {@link listItem}). */
export const listStagger: Variants = {
  hidden: {},
  visible: {
    transition: { staggerChildren: 0.045, delayChildren: 0.02 },
  },
};

/** Item inside a {@link listStagger} container. */
export const listItem: Variants = {
  hidden: { opacity: 0, y: 10 },
  visible: {
    opacity: 1,
    y: 0,
    transition: SPRING_GENTLE,
  },
};

/** Tactile lift + press for interactive cards (GPU-only transform). */
export const cardHover = {
  rest: { y: 0, scale: 1 },
  hover: { y: -4, scale: 1.008, transition: SPRING_SNAPPY },
  tap: { y: -1, scale: 0.988, transition: SPRING_SNAPPY },
} satisfies Variants;

/** Chat message bubble entrance. */
export const messageEnter: Variants = {
  hidden: { opacity: 0, y: 8, scale: 0.985 },
  visible: {
    opacity: 1,
    y: 0,
    scale: 1,
    transition: SPRING_GENTLE,
  },
};

/** Gentle pulse for streaming / in-progress indicators. */
export const streamPulse: Variants = {
  animate: {
    opacity: [0.4, 1, 0.4],
    transition: { duration: 1.2, repeat: Infinity, ease: "easeInOut" },
  },
};

/** Zero-motion variant set, returned when the user prefers reduced motion. */
export const instant: Variants = {
  hidden: { opacity: 0 },
  visible: { opacity: 1, transition: { duration: 0 } },
};

/**
 * SSR-safe reduced-motion check. Returns `false` on the server (no matchMedia)
 * so first paint matches; pair with framer-motion's `useReducedMotion` in
 * client components for the reactive case.
 */
export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Pick the appropriate variants for the user's motion preference.
 * @param variants the animated variant set
 * @param reduced whether the user prefers reduced motion
 */
export function withMotionPreference(
  variants: Variants,
  reduced: boolean,
): Variants {
  return reduced ? instant : variants;
}
