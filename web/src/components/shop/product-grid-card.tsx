"use client";

import Link from "next/link";
import { Star } from "lucide-react";
import { motion, useReducedMotion } from "framer-motion";
import { formatPrice } from "@/lib/format";
import { productImageUrl } from "@/lib/images";
import { cardHover } from "@/lib/motion";
import { Badge } from "@/components/ui/badge";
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
 * Product tile — image, name, price, rating; links to detail. Shared by the
 * public storefront and the signed-in catalogue so both look the same.
 */
export function ProductGridCard({
  product,
  href = `/shop/products/${product.id}`,
}: {
  product: ShopProduct;
  href?: string;
}) {
  const reduce = useReducedMotion();
  const { t } = useI18n();
  const discount =
    product.original_price && product.original_price > product.price
      ? Math.round((1 - product.price / product.original_price) * 100)
      : 0;

  return (
    <motion.div
      variants={reduce ? undefined : cardHover}
      initial="rest"
      whileHover="hover"
      whileTap="tap"
    >
      <Link
        href={href}
        className="group/card surface-elevated block overflow-hidden rounded-2xl border border-border/70 bg-card transition-colors hover:border-primary/35"
      >
        <div className="relative aspect-[4/3] overflow-hidden bg-muted/70">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={productImageUrl(product.id, 480, 360, product.image_url, product.category, product.name)}
            alt={product.name}
            className="size-full object-cover transition-transform duration-500 ease-out group-hover/card:scale-105"
          />
          {discount > 0 && (
            <Badge variant="destructive-solid" className="absolute left-2.5 top-2.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold shadow-sm">
              {t("product.savePct", { pct: discount })}
            </Badge>
          )}
        </div>
        <div className="p-3.5">
          {product.brand && (
            <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">{product.brand}</p>
          )}
          <p className="mt-0.5 line-clamp-1 text-sm font-semibold tracking-tight text-foreground group-hover/card:text-primary transition-colors">{product.name}</p>
          <div className="mt-2 flex items-center justify-between gap-2">
            <div className="flex items-baseline gap-1.5">
              <span className="text-base font-semibold tabular-nums text-foreground">
                {formatPrice(product.price)}
              </span>
              {discount > 0 && (
                <span className="text-xs tabular-nums text-muted-foreground line-through">
                  {formatPrice(product.original_price!)}
                </span>
              )}
            </div>
            {product.rating != null && product.rating > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-muted/70 px-2 py-0.5 text-xs font-medium text-muted-foreground">
                <Star className="size-3 fill-warning text-warning" />
                {product.rating.toFixed(1)}
              </span>
            )}
          </div>
          {product.in_stock === false && (
            <p className="mt-1.5 text-xs font-medium text-destructive">
              {t("product.outOfStock")}
            </p>
          )}
        </div>
      </Link>
    </motion.div>
  );
}
