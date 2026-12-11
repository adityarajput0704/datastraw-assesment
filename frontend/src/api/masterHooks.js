import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from './client.js';

export function usePods() {
  return useQuery({ queryKey: ['pods'], queryFn: () => apiFetch('/pods') });
}

export function useEmployees(params = {}) {
  const qs = new URLSearchParams();
  if (params.pod_id) qs.set('pod_id', params.pod_id);
  if (params.active_only) qs.set('active_only', 'true');
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return useQuery({ queryKey: ['employees', params], queryFn: () => apiFetch(`/employees${suffix}`) });
}

export function useBrands() {
  return useQuery({ queryKey: ['brands'], queryFn: () => apiFetch('/brands') });
}

export function useProcessTypes() {
  return useQuery({ queryKey: ['process-types'], queryFn: () => apiFetch('/process-types') });
}

export function useProcesses() {
  return useQuery({ queryKey: ['processes'], queryFn: () => apiFetch('/processes') });
}

export function useCalendarProfiles() {
  return useQuery({ queryKey: ['calendar-profiles'], queryFn: () => apiFetch('/calendar-profiles') });
}

export function useCalendarOverrides() {
  return useQuery({ queryKey: ['calendar-overrides'], queryFn: () => apiFetch('/calendar-overrides') });
}

export function useCoverageRules() {
  return useQuery({ queryKey: ['coverage-rules'], queryFn: () => apiFetch('/coverage-rules') });
}

export function useAssignments() {
  return useQuery({ queryKey: ['assignments'], queryFn: () => apiFetch('/assignments') });
}

export function useHolidays() {
  return useQuery({ queryKey: ['holidays'], queryFn: () => apiFetch('/holidays') });
}

export function useLeaves(params = {}) {
  const qs = new URLSearchParams();
  if (params.employee_id) qs.set('employee_id', params.employee_id);
  if (params.status) qs.set('status', params.status);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return useQuery({ queryKey: ['leaves', params], queryFn: () => apiFetch(`/leaves${suffix}`) });
}

export function useSettings() {
  return useQuery({ queryKey: ['settings'], queryFn: () => apiFetch('/settings') });
}

export function useResourceMutation(resource, invalidateKeys = []) {
  const qc = useQueryClient();
  const keys = [resource, ...invalidateKeys];
  return useMutation({
    mutationFn: ({ method = 'POST', id, body, query = '' }) => {
      const target = id ? `/${resource}/${id}${query}` : `/${resource}${query}`;
      return apiFetch(target, {
        method,
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    },
    onSuccess: () => {
      keys.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
      qc.invalidateQueries({ queryKey: ['plans'] });
      qc.invalidateQueries({ queryKey: ['roster'] });
    },
  });
}
