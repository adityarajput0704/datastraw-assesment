import React from 'react';
import PropTypes from 'prop-types';
import Modal from './Modal.jsx';

const EIGHT_STEPS = [
  'Check who is on leave and make sure every client work type has someone assigned.',
  'Build a draft schedule from Home — the system sets shifts, weekly offs, and backups.',
  'Open Schedule to scan each person across the month; click any day box to adjust it.',
  'Open Client Coverage to spot any red days where nobody is working for a client.',
  'Open Problems to see Setup and Schedule problem groups explained in plain words.',
  'Click Apply this fix to use the best backup, swap, or call-in option.',
  'For gaps you cannot avoid, click Leave as is and write a short reason.',
  'Click Publish to make the draft the official live schedule for everyone.',
];

const GLOSSARY = [
  { term: 'Client', desc: 'A customer account your teams look after each day.' },
  { term: 'Process', desc: 'A type of work for a client, such as Customer Support or Accounts.' },
  { term: 'Coverage', desc: 'Whether enough people are working to cover a client on a given day.' },
  { term: 'Weekly off', desc: 'A scheduled rest day during the week so staff get proper breaks.' },
  { term: 'Comp-off', desc: 'An extra rest day earned when someone is called in on their day off.' },
  { term: 'Backup', desc: 'A cross-trained team member or floater who fills in when the main person is off.' },
  { term: 'Draft', desc: 'A working schedule you can edit, test, and fix before making it official.' },
  { term: 'Published', desc: 'The official schedule shared with the team. To change it later, start a revised draft.' },
  { term: 'Problem', desc: 'A missing client shift or team setup gap that needs fixing or a reason before publishing.' },
];

export function PageHelp({ title, text }) {
  const [open, setOpen] = React.useState(false);
  return (
    <span className="relative inline-block">
      <button
        type="button"
        aria-label={title || 'Page help'}
        onClick={() => setOpen((v) => !v)}
        className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-[#A5A79B] bg-white text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/40"
      >
        ?
      </button>
      {open && (
        <div className="absolute left-0 z-30 mt-1 w-72 rounded-lg border border-[#A5A79B] bg-white p-3 text-xs text-[#2A1A19] shadow-lg">
          <div className="font-bold text-[#590907]">{title}</div>
          <p className="mt-1 text-[#2A1A19]/80">{text}</p>
        </div>
      )}
    </span>
  );
}

export default function HowItWorksModal({ open, onClose }) {
  return (
    <Modal open={open} title="How Smart Roster works" onClose={onClose}>
      <div className="space-y-5 text-xs text-[#2A1A19]">
        <div>
          <h4 className="text-sm font-bold text-[#590907] mb-2">
            From setup to published schedule in 8 steps
          </h4>
          <ol className="space-y-1.5 list-decimal pl-5 text-[#2A1A19]/90">
            {EIGHT_STEPS.map((step, i) => (
              <li key={i}>{step}</li>
            ))}
          </ol>
        </div>

        <div className="border-t border-[#A5A79B]/40 pt-4">
          <h4 className="text-sm font-bold text-[#590907] mb-2">Quick glossary</h4>
          <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {GLOSSARY.map((item) => (
              <div
                key={item.term}
                className="rounded-lg border border-[#A5A79B]/40 bg-[#F8F5F0] px-3 py-2"
              >
                <dt className="font-bold text-[#590907]">{item.term}</dt>
                <dd className="text-[#2A1A19]/80 mt-0.5">{item.desc}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </Modal>
  );
}

HowItWorksModal.propTypes = {
  open: PropTypes.bool.isRequired,
  onClose: PropTypes.func.isRequired,
};
