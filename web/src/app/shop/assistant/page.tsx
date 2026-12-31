"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowUp, Loader2, User as UserIcon, Bot } from "lucide-react";
import { motion } from "framer-motion";
import { api, type AgentStep, type GroundingReport } from "@/lib/api";
import { cn } from "@/lib/utils";
import { RichMessage } from "@/components/chat/rich-message";
import { WaitingStatus } from "@/components/chat/waiting-status";
import { useI18n } from "@/lib/i18n";
import { heroStagger, heroItem, messageEnter, SPRING_SNAPPY } from "@/lib/motion";

interface Msg {
  role: "user" | "assistant";
  content: string;
  steps?: AgentStep[];
  grounding?: GroundingReport;
}

function Assistant() {
  const { locale, t } = useI18n();
  const params = useSearchParams();
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const sentInitial = useRef(false);

  const starters = [
    t("assistant.starter1"),
    t("assistant.starter2"),
    t("assistant.starter3"),
    t("assistant.starter4"),
  ];

  const send = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || streaming) return;
      setInput("");
      setMessages((m) => [...m, { role: "user", content: trimmed }, { role: "assistant", content: "", steps: [] }]);
      setStreaming(true);
      try {
        await api.chatStream(
          trimmed,
          undefined,
          (chunk) => {
            setMessages((m) => {
              const next = [...m];
              const last = next[next.length - 1];
              if (last?.role === "assistant") last.content += chunk;
              return next;
            });
          },
          undefined,
          {
            onStep: (step) => {
              setMessages((m) => {
                const next = [...m];
                const last = next[next.length - 1];
                if (last?.role === "assistant") last.steps = [...(last.steps ?? []), step];
                return next;
              });
            },
            onGrounding: (report) => {
              setMessages((m) => {
                const next = [...m];
                const last = next[next.length - 1];
                if (last?.role === "assistant") last.grounding = report;
                return next;
              });
            },
            onReplayMiss: (miss) => {
              setMessages((m) => {
                const next = [...m];
                const last = next[next.length - 1];
                if (last?.role === "assistant" && !last.content) {
                  last.content = miss.message || t("assistant.replayMissFallback");
                }
                return next;
              });
            },
            locale,
          },
        );
      } catch {
        setMessages((m) => {
          const next = [...m];
          const last = next[next.length - 1];
          if (last?.role === "assistant" && !last.content) {
            last.content = t("assistant.errUnreachable");
          }
          return next;
        });
      } finally {
        setStreaming(false);
      }
    },
    [streaming, locale, t],
  );

  // Auto-send a prompt passed via ?prompt= or ?q= (e.g. from Hero or product page).
  useEffect(() => {
    const prompt = params.get("prompt") ?? params.get("q");
    if (prompt && !sentInitial.current) {
      sentInitial.current = true;
      void send(prompt);
    }
  }, [params, send]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  return (
    <div className="mx-auto flex h-[calc(100vh-4rem)] max-w-3xl flex-col px-4 sm:px-6">
      <div ref={scrollRef} className="flex-1 overflow-y-auto py-8">
        {messages.length === 0 ? (
          <motion.div
            variants={heroStagger}
            initial="hidden"
            animate="visible"
            className="mx-auto max-w-xl py-12 text-center"
          >
            <motion.div
              variants={heroItem}
              className="mx-auto flex size-14 items-center justify-center rounded-2xl bg-gradient-to-br from-primary/15 via-primary/10 to-info/15 ring-1 ring-primary/20 shadow-sm"
            >
              <Bot className="size-7 text-primary" aria-hidden />
            </motion.div>
            <motion.h1 variants={heroItem} className="mt-5 text-2xl font-bold tracking-tight">
              {t("assistant.title")}
            </motion.h1>
            <motion.p variants={heroItem} className="mt-2 text-sm leading-relaxed text-muted-foreground">
              {t("assistant.subtitle")}
            </motion.p>
            <motion.div variants={heroItem} className="mt-7 grid gap-2.5 sm:grid-cols-2">
              {starters.map((s) => (
                <motion.button
                  key={s}
                  type="button"
                  whileHover={{ y: -2 }}
                  whileTap={{ scale: 0.985 }}
                  transition={SPRING_SNAPPY}
                  onClick={() => send(s)}
                  className="surface-elevated rounded-xl border border-border/70 bg-card/90 px-4 py-3 text-left text-sm font-medium text-foreground/90 transition-colors hover:border-primary/40 hover:bg-accent/50"
                >
                  {s}
                </motion.button>
              ))}
            </motion.div>
          </motion.div>
        ) : (
          <div className="space-y-5">
            {messages.map((m, i) => (
              <motion.div
                key={i}
                variants={messageEnter}
                initial="hidden"
                animate="visible"
                className={cn("flex gap-3", m.role === "user" ? "justify-end" : "justify-start")}
              >
                {m.role === "assistant" && (
                  <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary ring-1 ring-primary/15">
                    <Bot className="size-4" />
                  </div>
                )}
                <div
                  className={cn(
                    "flex max-w-[82%] flex-col gap-1",
                    m.role === "user" ? "items-end" : "items-start",
                  )}
                >
                  <div
                    className={cn(
                      "rounded-2xl px-4 py-2.5 text-sm leading-relaxed",
                      m.role === "user"
                        ? "bg-primary text-primary-foreground shadow-sm shadow-primary/20"
                        : "border border-border/60 bg-card/90 text-foreground shadow-xs",
                    )}
                  >
                    {m.role === "assistant" && !m.content && streaming && i === messages.length - 1 ? (
                      <WaitingStatus steps={m.steps} />
                    ) : m.role === "assistant" ? (
                      <RichMessage
                        content={m.content || t("assistant.emptyFallback")}
                        streaming={streaming && i === messages.length - 1}
                        onAction={(text) => send(text)}
                      />
                    ) : (
                      m.content
                    )}
                  </div>
                </div>
                {m.role === "user" && (
                  <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-xs">
                    <UserIcon className="size-4" />
                  </div>
                )}
              </motion.div>
            ))}
          </div>
        )}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
        className="mb-5"
      >
        <div className="surface-elevated flex items-end gap-2 rounded-2xl border border-border/80 bg-card/95 p-2 backdrop-blur-md transition-all focus-within:border-primary/50 focus-within:ring-2 focus-within:ring-primary/15">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
            rows={1}
            placeholder={t("assistant.placeholder")}
            className="max-h-32 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none placeholder:text-muted-foreground"
          />
          <button
            type="submit"
            disabled={!input.trim() || streaming}
            aria-label={t("assistant.sendAria")}
            className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground transition-opacity hover:opacity-90 disabled:opacity-40"
          >
            {streaming ? <Loader2 className="size-4 animate-spin" /> : <ArrowUp className="size-4" />}
          </button>
        </div>
        <p className="mt-2 text-center text-xs text-muted-foreground">
          {t("assistant.footerPrefix")}{" "}
          <Link href="/login" className="text-primary hover:underline">{t("common.signIn")}</Link>{" "}
          {t("assistant.footerSuffix")}
        </p>
      </form>
    </div>
  );
}

export default function AssistantPage() {
  return (
    <Suspense fallback={<div className="mx-auto max-w-3xl px-4 py-8" />}>
      <Assistant />
    </Suspense>
  );
}
