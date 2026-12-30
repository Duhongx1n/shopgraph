"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { Store } from "lucide-react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth-context";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useI18n } from "@/lib/i18n";
import { LanguageToggle } from "@/components/ui/language-toggle";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { motion } from "framer-motion";
import { pageEnter } from "@/lib/motion";

export default function SignupPage() {
  const router = useRouter();
  const { signup } = useAuth();
  const { t } = useI18n();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");

    if (!name || !email || !password) {
      setError(t("auth.errAllFields"));
      return;
    }

    if (password.length < 6) {
      setError(t("auth.errPasswordLength"));
      return;
    }

    setIsLoading(true);
    try {
      await signup(name, email, password);
      router.push("/chat");
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : t("auth.errSignupFailed");
      setError(message);
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center bg-background bg-ambient-mesh px-4 py-10">
      <div className="absolute right-4 top-4 flex items-center gap-1.5">
        <LanguageToggle />
        <ThemeToggle />
      </div>
      <motion.div
        variants={pageEnter}
        initial="hidden"
        animate="visible"
        className="w-full max-w-md"
      >
        <div className="mb-8 text-center">
          <Link
            href="/shop"
            aria-label={t("auth.goToStore")}
            className="mx-auto mb-4 flex size-12 items-center justify-center rounded-2xl bg-gradient-to-br from-primary to-primary/80 shadow-md shadow-primary/25 transition-transform duration-200 hover:scale-105"
          >
            <Store className="size-5 text-primary-foreground" aria-hidden />
          </Link>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            {t("brand.name")}
          </h1>
          <p className="mt-1.5 text-sm text-muted-foreground">
            {t("auth.signUpTagline")}
          </p>
        </div>

        <Card className="surface-elevated rounded-2xl border-border/70 bg-card/90 backdrop-blur-xl">
          <CardHeader>
            <CardTitle className="text-lg">{t("auth.signUpTitle")}</CardTitle>
            <CardDescription>
              {t("auth.signUpDesc")}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="flex flex-col gap-4">
              {error && (
                <div className="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                  {error}
                </div>
              )}

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="name">{t("auth.name")}</Label>
                <Input
                  id="name"
                  type="text"
                  placeholder={t("auth.namePlaceholder")}
                  autoComplete="name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  disabled={isLoading}
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="email">{t("auth.email")}</Label>
                <Input
                  id="email"
                  type="email"
                  placeholder={t("auth.emailPlaceholder")}
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  disabled={isLoading}
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="password">{t("auth.password")}</Label>
                <Input
                  id="password"
                  type="password"
                  placeholder={t("auth.passwordMinPlaceholder")}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  disabled={isLoading}
                />
              </div>

              <Button
                type="submit"
                size="lg"
                disabled={isLoading}
                className="mt-2 w-full"
              >
                {isLoading ? t("auth.creatingAccount") : t("auth.createAccount")}
              </Button>

              <p className="text-center text-sm text-muted-foreground">
                {t("auth.haveAccount")}{" "}
                <Link
                  href="/login"
                  className="font-medium text-primary hover:underline"
                >
                  {t("common.signIn")}
                </Link>
              </p>
            </form>
          </CardContent>
        </Card>
      </motion.div>
    </div>
  );
}
