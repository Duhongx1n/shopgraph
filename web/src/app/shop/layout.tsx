"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Store, Search, Bot } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { useI18n } from "@/lib/i18n";
import { CartProvider } from "@/lib/cart-context";
import { Button } from "@/components/ui/button";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { LanguageToggle } from "@/components/ui/language-toggle";

/**
 * Public storefront shell (no auth guard). Header adapts: "Sign in" when
 * anonymous, account avatar when logged in. Footer links back to the project.
 */
export default function ShopLayout({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const { t } = useI18n();
  const router = useRouter();
  const [q, setQ] = useState("");

  const initials = user?.name
    ? user.name.split(" ").map((n) => n[0]).join("").toUpperCase().slice(0, 2)
    : "U";

  function onSearch(e: FormEvent) {
    e.preventDefault();
    const query = q.trim();
    router.push(query ? `/shop/products?search=${encodeURIComponent(query)}` : "/shop/products");
  }

  return (
    <CartProvider>
    <div className="flex min-h-screen flex-col bg-background">
      <header className="sticky top-0 z-40 border-b border-border/70 bg-background/75 backdrop-blur-xl supports-backdrop-filter:bg-background/60">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:px-6">
          <Link href="/shop" className="group flex items-center gap-2.5">
            <div className="flex size-8 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-primary/80 shadow-sm shadow-primary/25 transition-transform duration-200 group-hover:scale-105">
              <Store className="size-4 text-primary-foreground" />
            </div>
            <span className="hidden text-sm font-semibold tracking-tight sm:inline">
              {t("brand.name")}
            </span>
          </Link>

          <form onSubmit={onSearch} className="ml-2 flex flex-1 items-center">
            <div className="relative w-full max-w-md">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder={t("common.search")}
                aria-label={t("common.searchProducts")}
                className="h-9.5 w-full rounded-full border border-border/70 bg-muted/45 pl-10 pr-4 text-sm outline-none transition-all placeholder:text-muted-foreground/80 focus:border-primary/50 focus:bg-background focus:ring-2 focus:ring-primary/15"
              />
            </div>
          </form>

          <nav className="flex items-center gap-1.5">
            <Button render={<Link href="/shop/products" />} variant="ghost" size="sm">
              {t("common.products")}
            </Button>
            <LanguageToggle />
            <ThemeToggle />
            {user ? (
              <Link href="/home" aria-label={t("common.yourAccount")} className="rounded-full focus-visible:ring-2 focus-visible:ring-ring">
                <Avatar className="size-8">
                  <AvatarFallback className="text-xs">{initials}</AvatarFallback>
                </Avatar>
              </Link>
            ) : (
              <Button render={<Link href="/login" />} size="sm">
                {t("common.signIn")}
              </Button>
            )}
          </nav>
        </div>
      </header>

      <main className="flex-1">{children}</main>

      <footer className="border-t">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-3 px-4 py-6 text-sm text-muted-foreground sm:flex-row sm:px-6">
          <p className="flex items-center gap-1.5">
            <Bot className="size-3.5 text-primary" aria-hidden />
            {t("shopLayout.footerTagline")}
          </p>
          <div className="flex items-center gap-4">
            <Link href="/" className="hover:text-foreground">{t("shopLayout.aboutProject")}</Link>
            <Link
              href="https://github.com/Duhongx1n/shopgraph"
              className="hover:text-foreground"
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
