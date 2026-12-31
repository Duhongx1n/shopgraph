"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ShoppingBag } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { useI18n } from "@/lib/i18n";
import { CartProvider, useCart } from "@/lib/cart-context";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { LanguageToggle } from "@/components/ui/language-toggle";
import { SPRING_SNAPPY } from "@/lib/motion";
import { cn } from "@/lib/utils";

function MinimalHeader() {
  const { user } = useAuth();
  const { t } = useI18n();
  const { itemCount } = useCart();
  const pathname = usePathname();
  const reduce = useReducedMotion();

  const thirdLink = user
    ? { href: "/orders", label: t("nav.orders") }
    : { href: "/login", label: t("common.signIn") };

  const navItems = [
    { href: "/shop/products", label: t("common.products") },
    { href: "/shop/assistant", label: t("nav.assistant") },
    thirdLink,
  ];

  return (
    <header className="sticky top-0 z-40 border-b border-border/40 bg-background/80 backdrop-blur-xl supports-backdrop-filter:bg-background/70">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link
          href="/shop"
          className="text-[15px] font-medium tracking-[-0.025em] text-foreground transition-opacity hover:opacity-75"
        >
          {t("brand.name")}
        </Link>

        <nav aria-label="Main navigation" className="flex items-center gap-6 sm:gap-8">
          {navItems.map((item) => {
            const active =
              item.href !== "/login" && pathname?.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "text-xs tracking-wide transition-colors sm:text-[13px]",
                  active
                    ? "font-medium text-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-1 sm:gap-1.5">
          <LanguageToggle />
          <ThemeToggle />
          <Link
            href={user ? "/cart" : "/login"}
            aria-label={t("nav.cart")}
            className="relative inline-flex size-8 items-center justify-center rounded-full text-foreground/80 transition-colors hover:bg-muted/60 hover:text-foreground"
          >
            <motion.span
              key={itemCount}
              initial={reduce ? false : { scale: 0.85 }}
              animate={{ scale: 1 }}
              transition={SPRING_SNAPPY}
              className="inline-flex"
            >
              <ShoppingBag className="size-4" strokeWidth={1.75} aria-hidden />
            </motion.span>
            <AnimatePresence>
              {itemCount > 0 && (
                <motion.span
                  key={`badge-${itemCount}`}
                  initial={reduce ? false : { scale: 0.4, opacity: 0 }}
                  animate={{ scale: 1, opacity: 1 }}
                  exit={reduce ? undefined : { scale: 0.4, opacity: 0 }}
                  transition={SPRING_SNAPPY}
                  className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-foreground px-1 text-[10px] font-medium tabular-nums text-background"
                >
                  {itemCount > 99 ? "99+" : itemCount}
                </motion.span>
              )}
            </AnimatePresence>
          </Link>
        </div>
      </div>
    </header>
  );
}

/**
 * Public storefront shell (no auth guard). Ultra-minimal single-row header
 * and restrained gallery footer.
 */
export default function ShopLayout({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();

  return (
    <CartProvider>
      <div className="flex min-h-screen flex-col bg-background">
        <MinimalHeader />

        <main className="flex-1">{children}</main>

        <footer className="border-t border-border/40">
          <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-4 py-8 text-xs text-muted-foreground sm:flex-row sm:px-6">
            <span>{t("shopLayout.footerTagline")}</span>
            <div className="flex items-center gap-6">
              <Link href="/" className="transition-colors hover:text-foreground">
                {t("shopLayout.aboutProject")}
              </Link>
              <Link
                href="https://github.com/Duhongx1n/shopgraph"
                className="transition-colors hover:text-foreground"
              >
                GitHub
              </Link>
            </div>
          </div>
        </footer>
      </div>
    </CartProvider>
  );
}
