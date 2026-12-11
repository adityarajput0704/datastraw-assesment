import React from 'react';
import { useRosterContext } from '../../state/RosterContext.jsx';

const VARIANT_CLASSES = {
  info: 'bg-slate-900 text-white',
  success: 'bg-emerald-700 text-white',
  warning: 'bg-amber-600 text-white',
  error: 'bg-red-700 text-white',
};

export default function ToastContainer() {
  const { state, dispatch } = useRosterContext();
  if (!state.toasts.length) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-w-md">
      {state.toasts.map((t) => (
        <div
          key={t.id}
          role="status"
          className={`flex items-center justify-between gap-3 rounded-lg px-4 py-2.5 text-sm shadow-lg ${
            VARIANT_CLASSES[t.variant] || VARIANT_CLASSES.info
          }`}
        >
          <span>{t.message}</span>
          <button
            type="button"
            onClick={() => dispatch({ type: 'REMOVE_TOAST', id: t.id })}
            className="text-xs opacity-75 hover:opacity-100"
            aria-label="Dismiss notification"
          >
            ✕
          </button>
        </div>
      ))}
    </div>
  );
}
