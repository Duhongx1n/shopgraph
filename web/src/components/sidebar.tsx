"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import { Store, LogOut, Menu } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { useCart } from "@/lib/cart-context";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import { SPRING_SNAPPY } from "@/lib/motion";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import {
  Sheet,
  SheetContent,
  SheetTrigger,
  SheetTitle,
} from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import { visibleGroups, type NavItem } from "@/lib/nav";
import { NotificationBell } from "@/components/notification-bell";

function NavLink({
  item,
  label,
  isActive,
  onClick,
}: {
  item: NavItem;
  label: string;
  isActive: boolean;
  onClick?: () => void;
}) {
  const Icon = item.icon;

  return (
    <Link
      href={item.href}
      onClick={onClick}
      aria-current={isActive ? "page" : undefined}
      className={cn(
        "group/navlink relative flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors",
        isActive
          ? "text-primary"
          : "text-muted-foreground hover:bg-accent/60 hover:text-accent-foreground",
      )}
    >
      {isActive && (
        <motion.span
          layoutId="sidebar-active-pill"
          transition={SPRING_SNAPPY}
          aria-hidden
          className="absolute inset-0 rounded-xl bg-primary/10 ring-1 ring-primary/15"
        />
      )}
      <Icon
        className={cn(
          "relative z-10 size-4 shrink-0 transition-colors",
          isActive
            ? "text-primary"
            : "text-muted-foreground/70 group-hover/navlink:text-accent-foreground",
        )}
      />
      <span className="relative z-10 flex-1">{label}</span>
      {item.cartBadge && <span className="relative z-10"><CartBadge /></span>}
    </Link>
  );
}

function CartBadge() {
  const { itemCount } = useCart();
  if (itemCount === 0) return null;
  return (
    <span className="flex size-5 items-center justify-center rounded-full bg-primary text-[10px] font-bold text-primary-foreground">
      {itemCount > 99 ? "99+" : itemCount}
    </span>
  );
}

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { user, logout, isAdmin, isStaff } = useAuth();
  const { t } = useI18n();
  const pathname = usePathname();

  const isSeller = user?.role === "seller" || isAdmin;
  const groups = visibleGroups({ isAdmin, isSeller, isStaff });

  // Only the most specific matching item is active, so a parent route like
  // /admin doesn't also light up while on /admin/usage.
  const activeHref = groups
    .flatMap((g) => g.items)
    .filter((i) => pathname === i.href || pathname.startsWith(i.href + "/"))
    .sort((a, b) => b.href.length - a.href.length)[0]?.href;

  const initials = user?.name
    ? user.name
        .split(" ")
        .map((n) => n[0])
        .join("")
        .toUpperCase()
        .slice(0, 2)
    : "U";

  return (
    <div className="flex h-full flex-col">
      {/* Brand */}
      <div className="flex h-15 items-center gap-2.5 px-4">
        <div className="flex size-8 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-primary/80 shadow-sm shadow-primary/25">
          <Store className="size-4 text-primary-foreground" />
        </div>
        <span className="flex-1 text-sm font-semibold tracking-tight">
          {t("brand.name")}
        </span>
        {user && <NotificationBell />}
      </div>

      <Separator />

      {/* Navigation */}
      <ScrollArea className="min-h-0 flex-1 px-3 py-2">
        <nav className="flex flex-col gap-3">
          {groups.map((group) => (
            <div key={group.label} className="flex flex-col gap-0.5">
              <p className="px-3 pb-0.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                {t(`nav.group.${group.label}` as TranslationKey)}
              </p>
              {group.items.map((item) => (
                <NavLink
                  key={item.href}
                  item={item}
                  label={t(`nav.item.${item.label}` as TranslationKey)}
                  isActive={item.href === activeHref}
                  onClick={onNavigate}
                />
              ))}
            </div>
          ))}
        </nav>
      </ScrollArea>

      {/* User section */}
      <Separator />
      <div className="p-2">
        <Link
          href="/profile"
          onClick={onNavigate}
          className="flex items-center gap-3 rounded-lg px-3 py-2 transition-colors hover:bg-accent"
        >
          <Avatar className="size-8">
            <AvatarFallback className="text-xs">{initials}</AvatarFallback>
          </Avatar>
          <div className="flex-1 overflow-hidden">
            <p className="truncate text-sm font-medium">{user?.name}</p>
            <p className="truncate text-xs text-muted-foreground">
              {user?.email}
            </p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              logout();
              onNavigate?.();
            }}
            aria-label={t("common.logOut")}
          >
            <LogOut className="size-4" />
          </Button>
        </Link>
      </div>
    </div>
  );
}

/** Fixed sidebar for desktop viewports */
export function DesktopSidebar() {
  return (
    <aside className="hidden w-64 shrink-0 border-r border-sidebar-border bg-sidebar lg:block">
      <SidebarContent />
    </aside>
  );
}

/** Sheet-based sidebar for mobile viewports */
export function MobileSidebar() {
  const { t } = useI18n();
  return (
    <Sheet>
      <SheetTrigger
        render={<Button variant="ghost" size="icon" className="lg:hidden" />}
      >
        <Menu className="size-5" />
        <span className="sr-only">{t("common.toggleMenu")}</span>
      </SheetTrigger>
      <SheetContent side="left" showCloseButton={false} className="w-64 p-0">
        <SheetTitle className="sr-only">{t("common.navigation")}</SheetTitle>
        <SidebarContent />
      </SheetContent>
    </Sheet>
  );
}
