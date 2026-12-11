import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from './client.js';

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
