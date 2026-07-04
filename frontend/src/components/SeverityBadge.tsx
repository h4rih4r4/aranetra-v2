import React from 'react';

interface Props {
  severity: string;
  size?: 'sm' | 'md';
}

const colorMap: Record<string, string> = {
  critical:      'bg-red-900/40 text-red-300 border-red-700',
  high:          'bg-orange-900/40 text-orange-300 border-orange-700',
  medium:        'bg-yellow-900/40 text-yellow-300 border-yellow-700',
  low:           'bg-green-900/40 text-green-300 border-green-700',
  informational: 'bg-blue-900/40 text-blue-300 border-blue-700',
};

const SeverityBadge: React.FC<Props> = ({ severity, size = 'sm' }) => {
  const key = severity.toLowerCase();
  const colors = colorMap[key] ?? 'bg-gray-800 text-gray-300 border-gray-600';
  const padding = size === 'md' ? 'px-4 py-1.5 text-sm' : 'px-3 py-1 text-xs';
  return (
    <span className={`${padding} rounded-full font-semibold border ${colors}`}>
      {severity.toUpperCase()}
    </span>
  );
};

export default SeverityBadge;
