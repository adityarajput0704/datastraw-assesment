import React, { createContext, useCallback, useContext, useMemo, useReducer } from 'react';
import PropTypes from 'prop-types';
import { setClientIdentity } from '../api/client.js';
import { getCurrentMonth } from '../utils/dateHelpers.js';

const RosterContext = createContext(null);

const initialState = {
  month: getCurrentMonth(),
  selectedPlanId: null,
  role: 'OPS_MANAGER',
  employeeId: null,
  podId: null,
  view: 'company',
  filters: {
    podId: '',
    brandId: '',
    processId: '',
    employeeId: '',
  },
  highlightedCells: [],
  toasts: [],
};

function reducer(state, action) {
  switch (action.type) {
    case 'SET_MONTH':
      return { ...state, month: action.month, selectedPlanId: null };
    case 'SET_PLAN_ID':
      return { ...state, selectedPlanId: action.planId };
    case 'SET_ROLE':
    case 'SET_VIEWING_AS': {
      const role = action.role || state.role;
      const employeeId = action.employeeId !== undefined ? action.employeeId : state.employeeId;
      const podId = action.podId !== undefined ? action.podId : state.podId;
      setClientIdentity({ role, employeeId, podId });

      let nextView = state.view;
      const nextFilters = { ...state.filters };
      if (role === 'TEAM_MEMBER') {
        nextView = 'employee';
        if (employeeId) nextFilters.employeeId = String(employeeId);
      } else if (role === 'POD_LEAD') {
        if (nextView === 'company') nextView = 'pod';
        if (podId) nextFilters.podId = String(podId);
      } else if (role === 'OPS_MANAGER') {
        if (nextView === 'employee' && state.role === 'TEAM_MEMBER') {
          nextView = 'company';
        }
      }

      return {
        ...state,
        role,
        employeeId,
        podId,
        view: nextView,
        filters: nextFilters,
      };
    }
    case 'SET_VIEW':
      return { ...state, view: action.view };
    case 'SET_FILTERS':
      return { ...state, filters: { ...state.filters, ...action.filters } };
    case 'SET_HIGHLIGHT':
      return { ...state, highlightedCells: action.cells || [] };
    case 'ADD_TOAST':
      return { ...state, toasts: [...state.toasts, action.toast] };
    case 'REMOVE_TOAST':
      return { ...state, toasts: state.toasts.filter((t) => t.id !== action.id) };
    default:
      return state;
  }
}

export function RosterProvider({ children }) {
  const [state, dispatch] = useReducer(reducer, initialState);

  const pushToast = useCallback((message, variant = 'info') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    dispatch({ type: 'ADD_TOAST', toast: { id, message, variant } });
    setTimeout(() => {
      dispatch({ type: 'REMOVE_TOAST', id });
    }, 5000);
  }, []);

  const value = useMemo(
    () => ({ state, dispatch, pushToast }),
    [state, pushToast],
  );

  return <RosterContext.Provider value={value}>{children}</RosterContext.Provider>;
}

RosterProvider.propTypes = {
  children: PropTypes.node.isRequired,
};

export function useRosterContext() {
  const ctx = useContext(RosterContext);
  if (!ctx) throw new Error('useRosterContext must be used inside RosterProvider');
  return ctx;
}
