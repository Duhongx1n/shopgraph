"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import type { AgentStep } from "@/lib/api";

const STEP_AGENT_LABELS: Record<string, string> = {
  "product-discovery": "正在查找商品信息…",
  "order-management": "正在查询订单信息…",
  "pricing-promotions": "正在核对价格与优惠…",
  "review-sentiment": "正在分析商品评价…",
  "inventory-fulfillment": "正在核实库存与物流…",
  "merchant-ops": "正在查询运营数据…",
};

function timedLabel(elapsedMs: number): string {
  if (elapsedMs < 2000) return "正在理解你的问题…";
  if (elapsedMs < 5000) return "正在查找相关信息…";
  return "正在组织语言…";
}

export function WaitingStatus({ steps }: { steps?: AgentStep[] }) {
  const [elapsedMs, setElapsedMs] = useState(0);

  useEffect(() => {
    const startedAt = Date.now();
    const id = window.setInterval(() => {
      setElapsedMs(Date.now() - startedAt);
    }, 500);
    return () => window.clearInterval(id);
  }, []);

  const latestStep = steps && steps.length > 0 ? steps[steps.length - 1] : undefined;
  const stepLabel = latestStep?.agent ? STEP_AGENT_LABELS[latestStep.agent] : undefined;
  const label = stepLabel ?? timedLabel(elapsedMs);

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
