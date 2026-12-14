import { useMutation, useQuery, useQueryClient, useInfiniteQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { RuleHistory, RuleProposal, RuleSummary, Activity, Checklist, Trace, WorkQueue, Fix, AuditEvent, Change, DraftSummary, ImpactPage, ItemDetail, LabelField, Page, Progress, ReleasePackage, ReleaseSummary, ReleaseVerify, Review, ReviewBrief, Verify } from "../api/types";

export const useChanges = (status?: string) =>
  useInfiniteQuery({
    queryKey: ["changes", status ?? "all"],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => api<Page<Change>>("/changes", { params: { limit: 25, cursor: pageParam, status } }),
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });

export const useChange = (id: string) => useQuery({ queryKey: ["change", id], enabled: !!id, queryFn: () => api<Change>(`/changes/${id}`) });
export const useProgress = (id: string, enabled = true) =>
  useQuery({ queryKey: ["progress", id], queryFn: () => api<Progress>(`/changes/${id}/progress`), enabled });
export const useImpact = (id: string, filters: { market?: string; language?: string; stage?: string }, enabled = true) =>
  useInfiniteQuery({
    queryKey: ["impact", id, filters], enabled, initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => api<ImpactPage>(`/changes/${id}/impact`, { params: { limit: 50, cursor: pageParam, ...filters } }),
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });
export const useImpactIds = (id: string, enabled = true) =>
  useQuery({ queryKey: ["impact-ids", id], enabled, queryFn: () => api<{ label_ids: string[] }>(`/changes/${id}/impact/ids`) });
export interface Dismissed { id: string; label_id: string; market: string; language: string; packaging_level: string; reason: string | null; occurred_at: string | null; by: string | null }
export const useDismissed = (id: string, enabled = true) =>
  useQuery({ queryKey: ["dismissed", id], enabled, queryFn: () => api<Dismissed[]>(`/changes/${id}/impact/dismissed`) });
export const useLabelField = () =>
  useQuery({ queryKey: ["label-field"], staleTime: Infinity, queryFn: () => api<LabelField>("/labels/field") });
export const useReviewsFor = (changeId: string) =>
  useQuery({ queryKey: ["reviews-for", changeId], queryFn: () => api<ReviewBrief[]>("/reviews", { params: { change_event_id: changeId } }) });
export async function fetchReview(id: string): Promise<Review> {
  let review = await api<Review>(`/reviews/${id}`, { params: { limit: 500 } });
  while (review.next_cursor) {
    const more = await api<Review>(`/reviews/${id}`, { params: { limit: 500, cursor: review.next_cursor } });
    review = { ...review, ...more, items: [...review.items, ...more.items] };
  }
  return review;
}
export const useReview = (id: string) => useQuery({ queryKey: ["review", id], queryFn: () => fetchReview(id) });

/** Version ids of every draft for a change, read page by page (a change can reach more labels than one page holds). */
export async function fetchDraftVersionIds(changeId: string): Promise<string[]> {
  const ids: string[] = [];
  let cursor: string | undefined;
  do {
    const page = await api<ImpactPage>(`/changes/${changeId}/impact`, { params: { limit: 1000, cursor, stage: "drafted" } });
    ids.push(...page.items.flatMap((r) => (r.work ? [r.work.version_id] : [])));
    cursor = page.next_cursor ?? undefined;
  } while (cursor);
  return ids;
}
export const useItem = (reviewId: string, itemId: string | undefined) =>
  useQuery({ queryKey: ["item", reviewId, itemId], enabled: !!itemId, queryFn: () => api<ItemDetail>(`/reviews/${reviewId}/items/${itemId}`) });
export const useRelease = (id: string) => useQuery({ queryKey: ["release", id], queryFn: () => api<ReleasePackage>(`/releases/${id}`) });
export const useReleaseVerify = (id: string) => useQuery({ queryKey: ["release-verify", id], queryFn: () => api<ReleaseVerify>(`/releases/${id}/verify`) });
export const useChainHead = () =>
  useQuery({ queryKey: ["chain-head"], refetchInterval: 20000, queryFn: async () => (await api<Page<AuditEvent>>("/audit", { params: { limit: 1 } })).items[0] ?? null });
export const useAudit = (filters: { action?: string; object_type?: string }) =>
  useInfiniteQuery({
    queryKey: ["audit", filters], initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => api<Page<AuditEvent>>("/audit", { params: { limit: 50, cursor: pageParam, ...filters } }),
    getNextPageParam: (p) => p.next_cursor ?? undefined,
  });
export const useVerifyChain = () => useMutation({ mutationFn: () => api<Verify>("/audit/verify") });

/** Everything that shows where a change, its drafts or its review stand. Refresh all of it after anything that moves a
 *  label along (analysis, drafts, fixes, decisions); one list, so no screen is left showing the old state. */
export const CHANGE_STATE_KEYS: string[][] = ["change", "changes", "progress", "impact", "impact-stages", "impact-ids", "reviews-for",
  "activity", "work", "review", "item", "fixes", "dismissed"].map((k) => [k]);

/** Anything that writes also moves the audit chain, so refresh the chain head and the screens that show state. */
export function useAct<A, R>(fn: (a: A) => Promise<R>, invalidate: (string | undefined)[][] = []) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: async () => {
      await Promise.all([["chain-head"], ["audit"], ...invalidate].map((k) => qc.invalidateQueries({ queryKey: k as string[] })));
    },
  });
}
export const post = <R,>(path: string, body?: unknown, params?: Record<string, string | number>) =>
  api<R>(path, { method: "POST", body: body ?? {}, params });
export type { DraftSummary, ReleaseSummary };

export const useFixes = (versionId: string | undefined, enabled = true) => useQuery({
  queryKey: ["fixes", versionId], enabled: enabled && !!versionId,
  queryFn: () => api<{ version_id: string; fixes: Fix[] }>(`/label-versions/${versionId}/fixes`),
});

export const useWork = () => useQuery({ queryKey: ["work"], refetchInterval: 30000, queryFn: () => api<WorkQueue>("/work") });
export const useActivity = (changeId: string, enabled = true) =>
  useQuery({ queryKey: ["activity", changeId], enabled: enabled && !!changeId, queryFn: () => api<Activity>(`/changes/${changeId}/activity`) });
export const useChecklist = (versionId: string | undefined) =>
  useQuery({ queryKey: ["checklist", versionId], enabled: !!versionId, queryFn: () => api<Checklist>(`/label-versions/${versionId}/checklist`) });
export const useTrace = (versionId: string) =>
  useQuery({ queryKey: ["trace", versionId], enabled: !!versionId, queryFn: () => api<Trace>(`/label-versions/${versionId}/trace`) });

export const useRules = () => useQuery({ queryKey: ["rules"], queryFn: () => api<RuleSummary[]>("/rules") });
export const useRuleHistory = (code: string | null) =>
  useQuery({ queryKey: ["rule", code], enabled: !!code, queryFn: () => api<RuleHistory>(`/rules/${encodeURIComponent(code ?? "")}`) });
export const useProposals = () => useQuery({ queryKey: ["rule-proposals"], queryFn: () => api<RuleProposal[]>("/rules/proposals") });
