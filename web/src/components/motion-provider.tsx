"use client";

import type { ReactNode } from "react";
import { MotionConfig } from "framer-motion";

/** Root Motion configuration honoring the user's OS reduced-motion preference. */
export function MotionProvider({ children }: { children: ReactNode }) {
  return <MotionConfig reducedMotion="user">{children}</MotionConfig>;
}
