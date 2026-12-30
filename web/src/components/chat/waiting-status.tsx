"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import type { AgentStep } from "@/lib/api";
import { useI18n, type TranslationKey } from "@/lib/i18n";

const STEP_AGENT_KEYS: Record<string, TranslationKey> = {
  "product-discovery": "waiting.agent.product-discovery",
  "order-management": "waiting.agent.order-management",
  "pricing-promotions": "waiting.agent.pricing-promotions",
  "review-sentiment": "waiting.agent.review-sentiment",
  "inventory-fulfillment": "waiting.agent.inventory-fulfillment",
  "merchant-ops": "waiting.agent.merchant-ops",
};

function timedKey(elapsedMs: number): TranslationKey {
  if (elapsedMs < 2000) return "waiting.timed.understand";
  if (elapsedMs < 5000) return "waiting.timed.search";
  return "waiting.timed.compose";
}

export function WaitingStatus({ steps }: { steps?: AgentStep[] }) {
  const { t } = useI18n();
  const [elapsedMs, setElapsedMs] = useState(0);

  useEffect(() => {
    const startedAt = Date.now();
    const id = window.setInterval(() => {
      setElapsedMs(Date.now() - startedAt);
    }, 500);
    return () => window.clearInterval(id);
  }, []);

  const latestStep = steps && steps.length > 0 ? steps[steps.length - 1] : undefined;
  const stepKey = latestStep?.agent ? STEP_AGENT_KEYS[latestStep.agent] : undefined;
  const label = t(stepKey ?? timedKey(elapsedMs));

  return (
    <span
      role="status"
      aria-live="polite"
      className="inline-flex items-center gap-2 text-xs text-muted-foreground"
    >
      <Loader2 className="size-4 shrink-0 animate-spin" aria-hidden />
      <span>{label}</span>
    </span>
  );
}
