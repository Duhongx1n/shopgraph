"use client";

import Link from "next/link";
import { Sparkles } from "lucide-react";
import { formatPrice } from "@/lib/format";
import { productImageUrl } from "@/lib/images";
import { useI18n } from "@/lib/i18n";

export interface ShopProduct {
  id: string;
  name: string;
  price: number;
  original_price?: number | null;
  brand?: string | null;
  category?: string | null;
  image_url?: string | null;
  rating?: number | null;
  review_count?: number | null;
  in_stock?: boolean;
}

/**
 * Borderless gallery-style product tile (Aesop / museum aesthetic):
 * neutral studio mat, clean photography, two-line typography below,
 * and subtle hover quick actions.
 */
export function ProductGridCard({
  product,
  href = `/shop/products/${product.id}`,
}: {
  product: ShopProduct;
  href?: string;
}) {
  const { t } = useI18n();
  const hasDiscount =
    product.original_price != null && product.original_price > product.price;
  const aiHref = `/shop/assistant?q=${encodeURIComponent(
    t("product.tellMeMorePrompt", { name: product.name }),
  )}`;

  return (
    <article className="group/card flex flex-col">
      <div className="relative aspect-[4/5] overflow-hidden rounded-xl bg-[#F5F5F5] dark:bg-zinc-900">
        <Link href={href} className="block size-full">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={productImageUrl(
              product.id,
              640,
              800,
              product.image_url,
              product.category,
              product.name,
            )}
            alt={product.name}
            className="size-full object-cover transition-transform duration-700 ease-out group-hover/card:scale-[1.035]"
          />
        </Link>

        {/* Minimalist hover quick actions */}
        <div className="pointer-events-none absolute inset-x-3 bottom-3 flex translate-y-2 items-center justify-center gap-2 opacity-0 transition-all duration-300 ease-out group-hover/card:pointer-events-auto group-hover/card:translate-y-0 group-hover/card:opacity-100 group-focus-within/card:pointer-events-auto group-focus-within/card:translate-y-0 group-focus-within/card:opacity-100">
          <Link
            href={href}
            className="inline-flex h-8 items-center rounded-full bg-background/90 px-3.5 text-xs font-medium text-foreground shadow-sm backdrop-blur-md transition-colors hover:bg-background"
          >
            {t("gallery.viewDetails")}
          </Link>
          <Link
            href={aiHref}
            className="inline-flex h-8 items-center gap-1 rounded-full bg-foreground/90 px-3.5 text-xs font-medium text-background shadow-sm backdrop-blur-md transition-opacity hover:opacity-100"
          >
            <Sparkles className="size-3" aria-hidden />
            <span>{t("gallery.askAi")}</span>
          </Link>
        </div>
      </div>

      <Link href={href} className="mt-3.5 block space-y-1">
        <h3 className="line-clamp-1 text-sm font-medium tracking-[-0.01em] text-foreground transition-opacity group-hover/card:opacity-75">
          {product.name}
        </h3>
        <div className="flex items-baseline gap-2 text-sm tabular-nums text-muted-foreground">
          <span>{formatPrice(product.price)}</span>
          {hasDiscount && (
            <span className="text-xs text-muted-foreground/60 line-through">
              {formatPrice(product.original_price!)}
            </span>
          )}
          {product.in_stock === false && (
            <span className="text-xs text-muted-foreground/75">
              · {t("product.outOfStock")}
            </span>
          )}
        </div>
      </Link>
    </article>
  );
}
