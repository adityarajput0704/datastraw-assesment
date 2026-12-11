import React from 'react';
import PropTypes from 'prop-types';

const COLOR_MAP = {
  gray: 'bg-[#A5A79B]/25 text-[#2A1A19] border-[#A5A79B]',
  green: 'bg-[#E8D2B5] text-[#590907] border-[#A5A79B]',
  red: 'bg-[#590907] text-[#E8D2B5] border-[#590907]',
  amber: 'bg-[#E8D2B5]/80 text-[#590907] border-[#590907]/40',
  blue: 'bg-[#A5A79B]/35 text-[#2A1A19] border-[#A5A79B]',
  purple: 'bg-[#590907]/15 text-[#590907] border-[#590907]/30',
};

export default function Badge({ children, color = 'gray' }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        COLOR_MAP[color] || COLOR_MAP.gray
      }`}
    >
      {children}
    </span>
  );
}

Badge.propTypes = {
  children: PropTypes.node.isRequired,
  color: PropTypes.oneOf(['gray', 'green', 'red', 'amber', 'blue', 'purple']),
};
