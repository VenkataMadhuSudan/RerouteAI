"use client";

import React, { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Loader2,
  MessageSquarePlus,
  Send,
  Sparkles,
  X,
  XCircle,
} from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import { formatMinorCurrency } from "@/lib/currency";
import type { ChatResponse, ProposalResponse, ToolExecutionSummary } from "@/lib/types";
import { useToast } from "@/components/providers/QueryProvider";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { DataProvenanceBadge, StatusBadge } from "@/components/ui/Badges";
import { ConfirmationDialog } from "@/components/ui/States";

const TOOL_LABELS: Record<string, string> = {
  get_trip_state: "Checked your trip details",
  get_budget: "Checked your budget",
  get_trip_health: "Checked trip readiness",
  get_day_schedule: "Checked day schedule",
  discover_activities: "Searched activity options",
  optimize_itinerary: "Generated schedule options",
  validate_itinerary: "Checked schedule constraints",
  analyze_disruption: "Identified affected activities",
  recover_itinerary: "Prepared a revised itinerary",
  simulate_scenario: "Simulated the requested change",
  compare_itineraries: "Compared original and revised plans",
  get_decision_history: "Checked decision history",
  get_weather_forecast: "Checked weather forecast",
  get_weather_risks: "Assessed weather risks",
  get_route_information: "Checked road routing & travel times",
  resolve_destination: "Resolved destination details",
  get_activity_alternatives: "Found backup activity alternatives",
  get_booking_summary: "Checked trip bookings",
};

const SUGGESTED_PROMPTS = [
  "How much can we still spend?",
  "What is scheduled on Day 2?",
  "What happens if our train is delayed by six hours?",
  "Can we reduce our budget by INR 5,000?",
  "Find an indoor alternative.",
];

interface LocalTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  tools?: ToolExecutionSummary[];
  provenance?: string[];
  proposalId?: string | null;
  aiAvailable?: boolean;
  warnings?: string[];
}

function ProposalCard({
  tripId,
  proposalId,
  onApproved,
}: {
  tripId: string;
  proposalId: string;
  onApproved: () => void;
}) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [showDiff, setShowDiff] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const { data: proposal, isLoading, isError, error } = useQuery<ProposalResponse>({
    queryKey: ["proposal", tripId, proposalId],
    queryFn: ({ signal }) => apiClient.getProposal(tripId, proposalId, signal),
  });

  const approveMutation = useMutation({
    mutationFn: () => apiClient.approveProposal(tripId, proposalId),
    onSuccess: (ver) => {
      setConfirmOpen(false);
      queryClient.invalidateQueries({ queryKey: ["proposal", tripId, proposalId] });
      queryClient.invalidateQueries({ queryKey: ["digital-twin", tripId] });
      queryClient.invalidateQueries({ queryKey: ["trips"] });
      pushToast({
        variant: "success",
        title: "Itinerary updated",
        description: `Version v${ver.version_number} is now active.`,
      });
      onApproved();
    },
    onError: (err) => {
      setConfirmOpen(false);
      queryClient.invalidateQueries({ queryKey: ["proposal", tripId, proposalId] });
      const msg =
        err instanceof ApiError && err.status === 409
          ? "Your trip changed since this proposal was created. Please ask the assistant for a fresh plan."
          : err instanceof ApiError
          ? err.message
          : "Could not approve changes.";
      pushToast({ variant: "error", title: "Approval could not complete", description: msg });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: () => apiClient.rejectProposal(tripId, proposalId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["proposal", tripId, proposalId] });
      pushToast({ variant: "info", title: "Proposal dismissed", description: "Your active itinerary was not changed." });
    },
  });

  if (isLoading) {
    return (
      <div className="mt-2 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-[#64748B]">
        Loading proposed changes...
      </div>
    );
  }

  if (isError || !proposal) {
    return (
      <div className="mt-2 rounded-xl border border-red-200 bg-[#FEF2F2] p-3 text-xs text-[#991B1B]">
        {error instanceof ApiError ? error.message : "Could not load proposal details."}
      </div>
    );
  }

  const diff = proposal.comparison;

  return (
    <div className="mt-3 rounded-2xl border border-[#087F8C]/35 bg-[#E6F4F5]/30 p-3.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-display font-bold text-[#102A43]">Proposed itinerary update</span>
        <StatusBadge
          label={proposal.status}
          tone={
            proposal.status === "approved"
              ? "success"
              : proposal.status === "rejected" || proposal.status === "stale"
              ? "danger"
              : "warning"
          }
        />
      </div>
      <p className="mt-1 text-[#102A43]">{proposal.summary}</p>

      {diff && (
        <div className="mt-2 grid grid-cols-3 gap-2 rounded-xl bg-white p-2.5 text-[11px]">
          <div>
            <span className="text-[#64748B]">Preserved</span>
            <p className="font-bold text-[#065F46]">{diff.activities_preserved.length}</p>
          </div>
          <div>
            <span className="text-[#64748B]">Rescheduled</span>
            <p className="font-bold text-[#92400E]">{diff.activities_rescheduled.length}</p>
          </div>
          <div>
            <span className="text-[#64748B]">Retained</span>
            <p className="font-bold text-[#087F8C]">{diff.retention_percentage}%</p>
          </div>
        </div>
      )}

      <button
        type="button"
        onClick={() => setShowDiff((s) => !s)}
        className="mt-2 inline-flex items-center gap-1 font-semibold text-[#087F8C] hover:underline"
      >
        {showDiff ? "Hide details" : "Review changes"}
      </button>

      {showDiff && diff && (
        <div className="mt-2 space-y-1.5 rounded-xl bg-white p-2.5 text-[11px] text-[#64748B]">
          <p>
            <strong className="text-[#102A43]">Budget impact:</strong>{" "}
            {formatMinorCurrency(diff.original_expenditure_minor)} →{" "}
            {formatMinorCurrency(diff.revised_expenditure_minor)}
          </p>
          {diff.explanation.map((line, i) => (
            <p key={i}>• {line}</p>
          ))}
        </div>
      )}

      {proposal.status === "pending" && (
        <div className="mt-3 flex flex-wrap gap-2">
          <PrimaryButton
            onClick={() => setConfirmOpen(true)}
            isLoading={approveMutation.isPending}
            disabled={rejectMutation.isPending}
            className="px-3 py-1.5 text-xs"
          >
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            Approve changes
          </PrimaryButton>
          <SecondaryButton
            onClick={() => rejectMutation.mutate()}
            isLoading={rejectMutation.isPending}
            disabled={approveMutation.isPending}
            className="px-3 py-1.5 text-xs"
          >
            <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
            Reject
          </SecondaryButton>
        </div>
      )}

      <ConfirmationDialog
        open={confirmOpen}
        title="Approve itinerary changes?"
        description="This will save a new itinerary version as your active plan while keeping your previous version in history."
        confirmLabel="Approve & apply"
        onConfirm={() => approveMutation.mutate()}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}

export function AIAssistantDrawer({
  tripId,
  open,
  onClose,
}: {
  tripId: string;
  open: boolean;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const storageKey = `reroute_conv_${tripId}`;

  const [conversationId, setConversationId] = useState<string | null>(() => {
    if (typeof window === "undefined") return null;
    return window.localStorage.getItem(storageKey);
  });
  const [input, setInput] = useState("");
  const [turns, setTurns] = useState<LocalTurn[]>([]);
  const [pendingRequestId, setPendingRequestId] = useState<string | null>(null);
  const [lastFailedMsg, setLastFailedMsg] = useState<{ text: string; reqId: string } | null>(null);
  const [expandedToolsFor, setExpandedToolsFor] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  // Reset local state when switching trips
  useEffect(() => {
    const saved = typeof window !== "undefined" ? window.localStorage.getItem(storageKey) : null;
    setConversationId(saved);
    setTurns([]);
    setLastFailedMsg(null);
  }, [tripId, storageKey]);

  // Load persisted messages when drawer opens with a saved conversationId
  const { data: persistedMsgs } = useQuery({
    queryKey: ["conv-messages", tripId, conversationId],
    queryFn: ({ signal }) => apiClient.getConversationMessages(tripId, conversationId!, signal),
    enabled: Boolean(open && conversationId && turns.length === 0),
  });

  useEffect(() => {
    if (persistedMsgs && persistedMsgs.length > 0 && turns.length === 0) {
      setTurns(
        persistedMsgs.map((m) => {
          const meta = (m.metadata && m.metadata[0]) || {};
          return {
            id: m.id,
            role: m.role === "user" ? "user" : "assistant",
            content: m.content,
            tools: (meta.tools_executed as ToolExecutionSummary[]) || [],
            provenance: (meta.provenance as string[]) || [],
            proposalId: (meta.proposal_id as string | null) || null,
            aiAvailable: (meta.ai_available as boolean | undefined) ?? true,
          };
        }),
      );
    }
  }, [persistedMsgs, turns.length]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [turns.length, open]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    const isModalViewport = typeof window !== "undefined" && window.innerWidth < 1024;
    const prevOverflow = document.body.style.overflow;
    if (isModalViewport) {
      document.body.style.overflow = "hidden";
    }
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      if (isModalViewport) {
        document.body.style.overflow = prevOverflow;
      }
    };
  }, [open, onClose]);

  const chatMutation = useMutation({
    mutationFn: ({ message, requestId }: { message: string; requestId: string }) =>
      apiClient.chatWithAgent(tripId, {
        message,
        conversation_id: conversationId,
        request_id: requestId,
      }),
    onSuccess: (res: ChatResponse) => {
      setPendingRequestId(null);
      setLastFailedMsg(null);
      if (res.conversation_id) {
        setConversationId(res.conversation_id);
        if (typeof window !== "undefined") {
          window.localStorage.setItem(storageKey, res.conversation_id);
        }
      }
      setTurns((prev) => [
        ...prev,
        {
          id: res.response_id,
          role: "assistant",
          content: res.answer,
          tools: res.tools_executed,
          provenance: res.provenance,
          proposalId: res.proposal_id,
          aiAvailable: res.ai_available,
          warnings: res.warnings,
        },
      ]);
      queryClient.invalidateQueries({ queryKey: ["conv-messages", tripId, res.conversation_id] });
    },
    onError: (_err, vars) => {
      setPendingRequestId(null);
      setLastFailedMsg({ text: vars.message, reqId: vars.requestId });
    },
  });

  const sendMessage = (textToSend: string, reuseReqId?: string) => {
    const trimmed = textToSend.trim();
    if (!trimmed || chatMutation.isPending) return;

    const reqId = reuseReqId || `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
    setPendingRequestId(reqId);
    if (!reuseReqId) {
      setTurns((prev) => [...prev, { id: `u-${reqId}`, role: "user", content: trimmed }]);
      setInput("");
    }
    chatMutation.mutate({ message: trimmed, requestId: reqId });
  };

  const startNewConversation = () => {
    if (chatMutation.isPending) return;
    setConversationId(null);
    setTurns([]);
    setLastFailedMsg(null);
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(storageKey);
    }
  };

  if (!open) return null;

  return (
    <>
      {/* Backdrop for tablet/mobile overlay drawer */}
      <div
        className="fixed inset-0 z-40 bg-slate-900/40 backdrop-blur-[1px] lg:hidden"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        aria-label="Travel AI Assistant"
        className="fixed inset-y-0 right-0 z-50 flex h-[100dvh] w-full flex-col bg-white shadow-xl sm:w-[400px] lg:sticky lg:top-20 lg:inset-auto lg:h-[calc(100vh-5.5rem)] lg:w-[380px] xl:w-[400px] lg:shrink-0 lg:rounded-3xl lg:border lg:border-slate-200 lg:shadow-sm"
      >
        {/* HEADER */}
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#087F8C] text-white">
              <Bot className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="font-display text-sm font-bold text-[#102A43]">Travel Assistant</h2>
              <p className="text-[11px] text-[#64748B]">Your personal travel companion</p>
            </div>
          </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={startNewConversation}
            title="New conversation"
            aria-label="Start new conversation"
            className="rounded-lg p-1.5 text-[#64748B] hover:bg-slate-100 hover:text-[#102A43]"
          >
            <MessageSquarePlus className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close assistant"
            className="rounded-lg p-1.5 text-[#64748B] hover:bg-slate-100 hover:text-[#102A43]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* MESSAGES */}
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {turns.length === 0 && (
          <div className="space-y-3">
            <div className="rounded-2xl bg-[#F8FAF9] p-4 text-xs text-[#64748B]">
              <p className="font-semibold text-[#102A43]">Ask about your trip, budget, or delays.</p>
              <p className="mt-1">
                I check your live itinerary and constraints before answering—and I never change
                confirmed plans without your approval.
              </p>
            </div>
            <p className="text-[11px] font-bold uppercase tracking-wider text-[#64748B]">
              Suggested questions
            </p>
            <div className="flex flex-col gap-2">
              {SUGGESTED_PROMPTS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => sendMessage(q)}
                  className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-left text-xs font-medium text-[#102A43] transition-colors hover:border-[#087F8C] hover:bg-[#E6F4F5]/40"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn, turnIdx) => {
          const successfulTools = (turn.tools || []).filter((t) => !t.error);
          const isFailedAssistant = turn.role === "assistant" && turn.aiAvailable === false;
          const prevUserTurn =
            isFailedAssistant && turnIdx > 0 && turns[turnIdx - 1]?.role === "user"
              ? turns[turnIdx - 1]
              : null;

          return (
            <div
              key={turn.id}
              className={`flex flex-col ${turn.role === "user" ? "items-end" : "items-start"}`}
            >
              <div
                className={`max-w-[90%] break-words rounded-2xl px-3.5 py-2.5 text-sm whitespace-pre-wrap ${
                  turn.role === "user"
                    ? "bg-[#102A43] text-white"
                    : isFailedAssistant
                    ? "border border-amber-200 bg-[#FFFBEB] text-[#92400E]"
                    : "border border-slate-200 bg-[#F8FAF9] text-[#102A43]"
                }`}
              >
                {turn.content}
              </div>

              {turn.role === "assistant" && (
                <div className="mt-1.5 w-full max-w-[92%] space-y-1.5">
                  {(!isFailedAssistant || successfulTools.length > 0) &&
                    turn.provenance &&
                    turn.provenance.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {turn.provenance.map((p) => (
                          <DataProvenanceBadge key={p} provenance={p} />
                        ))}
                      </div>
                    )}

                  {successfulTools.length > 0 && (
                    <div>
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedToolsFor(expandedToolsFor === turn.id ? null : turn.id)
                        }
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#087F8C]"
                      >
                        <Sparkles className="h-3 w-3" aria-hidden="true" />
                        How I checked this ({successfulTools.length})
                        {expandedToolsFor === turn.id ? (
                          <ChevronUp className="h-3 w-3" />
                        ) : (
                          <ChevronDown className="h-3 w-3" />
                        )}
                      </button>
                      {expandedToolsFor === turn.id && (
                        <ul className="mt-1.5 space-y-1 rounded-xl border border-slate-200 bg-white p-2.5 text-[11px] text-[#64748B]">
                          {successfulTools.map((t, idx) => (
                            <li key={idx} className="flex items-center justify-between gap-2">
                              <span className="font-medium text-[#102A43]">
                                {TOOL_LABELS[t.tool_name] || t.tool_name}
                              </span>
                              <span>{Math.round(t.duration_ms)} ms</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  )}

                  {isFailedAssistant && (
                    <div className="flex flex-wrap items-center gap-2 pt-0.5">
                      {prevUserTurn && (
                        <SecondaryButton
                          onClick={() => sendMessage(prevUserTurn.content)}
                          disabled={Boolean(pendingRequestId)}
                          className="px-2.5 py-1 text-xs"
                        >
                          Retry
                        </SecondaryButton>
                      )}
                      <button
                        type="button"
                        onClick={startNewConversation}
                        className="text-xs font-semibold text-[#087F8C] hover:underline"
                      >
                        New conversation
                      </button>
                    </div>
                  )}

                  {turn.proposalId && (
                    <ProposalCard
                      tripId={tripId}
                      proposalId={turn.proposalId}
                      onApproved={() => {}}
                    />
                  )}
                </div>
              )}
            </div>
          );
        })}

        {chatMutation.isPending && (
          <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-[#F8FAF9] px-3.5 py-2.5 text-xs text-[#64748B]">
            <Loader2 className="h-4 w-4 animate-spin text-[#087F8C]" aria-hidden="true" />
            <span>Checking your trip constraints and preparing an answer...</span>
          </div>
        )}

        {lastFailedMsg && (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-red-200 bg-[#FEF2F2] p-3 text-xs text-[#991B1B]">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Could not reach assistant.</span>
            </div>
            <SecondaryButton
              onClick={() => sendMessage(lastFailedMsg.text, lastFailedMsg.reqId)}
              className="px-2.5 py-1 text-xs"
            >
              Retry
            </SecondaryButton>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* INPUT */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input);
        }}
        className="border-t border-slate-200 p-3"
      >
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about budget, schedule, or delays..."
            aria-label="Message travel assistant"
            disabled={Boolean(pendingRequestId)}
            className="flex-1 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none disabled:opacity-60"
          />
          <PrimaryButton
            type="submit"
            disabled={!input.trim() || Boolean(pendingRequestId)}
            aria-label="Send message"
            className="px-3.5 py-2"
          >
            <Send className="h-4 w-4" aria-hidden="true" />
          </PrimaryButton>
        </div>
      </form>
    </aside>
    </>
  );
}

