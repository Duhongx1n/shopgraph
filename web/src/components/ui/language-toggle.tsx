"use client";

import { useI18n } from "@/lib/i18n";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** Compact global bilingual switcher ("中 / EN"). */
export function LanguageToggle({ className }: { className?: string }) {
  const { locale, toggleLocale, t } = useI18n();

  return (
    <Button
      type="button"
      variant="ghost"
      size="sm"
      onClick={toggleLocale}
      aria-label={t("common.switchLangAria")}
      className={cn("h-8 px-2 text-xs font-medium", className)}
    >
      <span className={locale === "zh" ? "font-semibold text-foreground" : "text-muted-foreground"}>
        中
      </span>
      <span className="mx-1 text-muted-foreground/50">/</span>
      <span className={locale === "en" ? "font-semibold text-foreground" : "text-muted-foreground"}>
        EN
      </span>
    </Button>
  );
}
