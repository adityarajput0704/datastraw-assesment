import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from './client.js';

export function useDashboard(month) {
  const qs = month ? `?month=${encodeURIComponent(month)}` : '';
  return useQuery({
    queryKey: ['dashboard', month || 'current'],
    queryFn: () => apiFetch(`/dashboard${qs}`),
  });
}

export function useStartupStatus() {
  return useQuery({
    queryKey: ['startup-status'],
    queryFn: () => apiFetch('/startup'),
    refetchInterval: (query) => {
      const state = query.state.data?.status;
      return state === 'preparing' || query.state.error ? 1000 : false;
    },
  });
}

export function usePlans(month) {
  const qs = month ? `?month=${encodeURIComponent(month)}` : '';
  return useQuery({
    queryKey: ['plans', month || 'all'],
    queryFn: () => apiFetch(`/plans${qs}`),
  });
}

export function usePlan(planId) {
  return useQuery({
    queryKey: ['plan', planId],
    queryFn: () => apiFetch(`/plans/${planId}`),
    enabled: Boolean(planId),
  });
}

export function useRoster(planId, params = {}) {
  const qs = new URLSearchParams();
  if (params.view) qs.set('view', params.view);
  if (params.pod) qs.set('pod', params.pod);
  if (params.brand) qs.set('brand', params.brand);
  if (params.process) qs.set('process', params.process);
  if (params.employee) qs.set('employee', params.employee);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';

  return useQuery({
    queryKey: ['roster', planId, params],
    queryFn: () => apiFetch(`/plans/${planId}/roster${suffix}`),
    enabled: Boolean(planId),
  });
}

export function useCoverage(planId, params = {}) {
  const qs = new URLSearchParams();
  if (params.brand) qs.set('brand', params.brand);
  if (params.process) qs.set('process', params.process);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';

  return useQuery({
    queryKey: ['coverage', planId, params],
    queryFn: () => apiFetch(`/plans/${planId}/coverage${suffix}`),
    enabled: Boolean(planId),
  });
}

export function useGeneratePlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body) =>
      apiFetch('/plans', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['plans'] });
    },
  });
}

export function useJobStatus(jobId) {
  return useQuery({
    queryKey: ['job', jobId],
    queryFn: () => apiFetch(`/jobs/${jobId}`),
    enabled: Boolean(jobId),
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      if (st === 'DONE' || st === 'FAILED') return false;
      return 1000;
    },
  });
}

export function useEditEntries(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body) =>
      apiFetch(`/plans/${planId}/entries`, {
        method: 'PUT',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['roster', planId] });
      qc.invalidateQueries({ queryKey: ['coverage', planId] });
      qc.invalidateQueries({ queryKey: ['issues', planId] });
      qc.invalidateQueries({ queryKey: ['grouped-issues', planId] });
      qc.invalidateQueries({ queryKey: ['plan', planId] });
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export function useLockCells(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body) =>
      apiFetch(`/plans/${planId}/entries/lock`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['roster', planId] });
    },
  });
}

export function useIssues(planId, filters = {}) {
  const qs = new URLSearchParams();
  if (filters.severity) qs.set('severity', filters.severity);
  if (filters.state) qs.set('state', filters.state);
  if (filters.brand) qs.set('brand', filters.brand);
  if (filters.process) qs.set('process', filters.process);
  if (filters.pod) qs.set('pod', filters.pod);
  if (filters.level) qs.set('level', filters.level);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return useQuery({
    queryKey: ['issues', planId, filters],
    queryFn: () => apiFetch(`/plans/${planId}/issues${suffix}`),
    enabled: Boolean(planId),
  });
}

export function useGroupedIssues(planId, filters = {}) {
  const qs = new URLSearchParams();
  if (filters.kind) qs.set('kind', filters.kind);
  if (filters.state) qs.set('state', filters.state);
  if (filters.brand) qs.set('brand', filters.brand);
  if (filters.pod) qs.set('pod', filters.pod);
  if (filters.include_info) qs.set('include_info', 'true');
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return useQuery({
    queryKey: ['grouped-issues', planId, filters],
    queryFn: () => apiFetch(`/plans/${planId}/issues/grouped${suffix}`),
    enabled: Boolean(planId),
  });
}

export function useGroupAcknowledgeIssue(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ issueIds, reason }) =>
      apiFetch(`/plans/${planId}/issues/group-acknowledge`, {
        method: 'POST',
        body: JSON.stringify({ issue_ids: issueIds, reason }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['grouped-issues', planId] });
      qc.invalidateQueries({ queryKey: ['issues', planId] });
      qc.invalidateQueries({ queryKey: ['plan', planId] });
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export function useLeaveImpact() {
  return useMutation({
    mutationFn: (leaveId) =>
      apiFetch(`/leaves/${leaveId}/impact`, { method: 'POST' }),
  });
}

export function useAcknowledgeIssue(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ issueId, reason }) =>
      apiFetch(`/issues/${issueId}/acknowledge`, {
        method: 'POST',
        body: JSON.stringify({ reason }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['grouped-issues', planId] });
      qc.invalidateQueries({ queryKey: ['issues', planId] });
      qc.invalidateQueries({ queryKey: ['plan', planId] });
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export function useValidatePlan(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch(`/plans/${planId}/validate`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['grouped-issues', planId] });
      qc.invalidateQueries({ queryKey: ['issues', planId] });
      qc.invalidateQueries({ queryKey: ['plan', planId] });
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['roster', planId] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export function usePublishPlan(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch(`/plans/${planId}/publish`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['plan', planId] });
      qc.invalidateQueries({ queryKey: ['roster', planId] });
      qc.invalidateQueries({ queryKey: ['issues', planId] });
      qc.invalidateQueries({ queryKey: ['grouped-issues', planId] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export function useImpactPreview(planId) {
  return useMutation({
    mutationFn: (body) =>
      apiFetch(`/plans/${planId}/impact`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
  });
}

export function useRecheckPlan(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch(`/plans/${planId}/recheck`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['plan', planId] });
      qc.invalidateQueries({ queryKey: ['issues', planId] });
      qc.invalidateQueries({ queryKey: ['grouped-issues', planId] });
      qc.invalidateQueries({ queryKey: ['roster', planId] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export function useRevisePlan(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch(`/plans/${planId}/revise`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['plans'] });
    },
  });
}

export function useSuggestions(issueId, enabled = false) {
  return useQuery({
    queryKey: ['suggestions', issueId],
    queryFn: () => apiFetch(`/issues/${issueId}/suggestions`),
    enabled: Boolean(issueId) && enabled,
  });
}

export function useApplySuggestion(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body) =>
      apiFetch(`/plans/${planId}/suggestions/apply`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['plan', planId] });
      qc.invalidateQueries({ queryKey: ['roster', planId] });
      qc.invalidateQueries({ queryKey: ['coverage', planId] });
      qc.invalidateQueries({ queryKey: ['issues', planId] });
      qc.invalidateQueries({ queryKey: ['grouped-issues', planId] });
      qc.invalidateQueries({ queryKey: ['leaves'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export function useRepairPreview(planId) {
  return useMutation({
    mutationFn: (body) =>
      apiFetch(`/plans/${planId}/repair`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
  });
}

export function useApplyRepair(planId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body) =>
      apiFetch(`/plans/${planId}/repair/apply`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['plan', planId] });
      qc.invalidateQueries({ queryKey: ['roster', planId] });
      qc.invalidateQueries({ queryKey: ['coverage', planId] });
      qc.invalidateQueries({ queryKey: ['issues', planId] });
      qc.invalidateQueries({ queryKey: ['grouped-issues', planId] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
    },
  });
}

export function useAuditLogs(planId) {
  const qs = planId ? `?plan_id=${planId}&limit=100` : '?limit=100';
  return useQuery({
    queryKey: ['audit', planId || 'all'],
    queryFn: () => apiFetch(`/audit${qs}`),
  });
}

export function usePlanSummary(planId) {
  return useQuery({
    queryKey: ['plan-summary', planId],
    queryFn: () => apiFetch(`/plans/${planId}/summary`),
    enabled: Boolean(planId),
  });
}

export function useInbox(month, enabled = true) {
  return useQuery({
    queryKey: ['inbox', month],
    queryFn: () => apiFetch(`/inbox?month=${encodeURIComponent(month)}`),
    enabled: Boolean(month) && enabled,
  });
}

export function useInboxDecide() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body) =>
      apiFetch('/inbox/decide', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['inbox'] });
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['roster'] });
      qc.invalidateQueries({ queryKey: ['coverage'] });
      qc.invalidateQueries({ queryKey: ['issues'] });
      qc.invalidateQueries({ queryKey: ['grouped-issues'] });
      qc.invalidateQueries({ queryKey: ['leaves'] });
      qc.invalidateQueries({ queryKey: ['dashboard'] });
      qc.invalidateQueries({ queryKey: ['notifications'] });
      qc.invalidateQueries({ queryKey: ['audit'] });
    },
  });
}

export function useNotifications() {
  return useQuery({
    queryKey: ['notifications'],
    queryFn: () => apiFetch('/notifications'),
    refetchInterval: 30000,
  });
}

export function useMarkNotificationsRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (notificationIds = null) =>
      apiFetch('/notifications/read', {
        method: 'POST',
        body: JSON.stringify({ notification_ids: notificationIds }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['notifications'] });
      qc.invalidateQueries({ queryKey: ['inbox'] });
    },
  });
}
