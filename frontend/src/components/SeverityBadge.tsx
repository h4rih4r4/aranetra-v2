import React from 'react';

interface Props {
  severity: string;
  size?: 'sm' | 'md';
}

const colorMap: Record<string, string> = {
  critical: 'bg-red-100 text-red-800 border-red-200',
  high: 'bg-orange-100 text-orange-800 border-orange-200',
  medium: 'bg-yellow-100 text-yellow-800 border-yellow-200',
  low: 'bg-green-100 text-green-800 border-green-200',
  informational: 'bg-blue-100 text-blue-800 border-blue-200',
};

const SeverityBadge: React.FC<Props> = ({ severity, size = 'sm' }) => {
  const key = severity.toLowerCase();
  const colors = colorMap[key] ?? 'bg-gray-100 text-gray-800 border-gray-200';
  const padding = size === 'md' ? 'px-4 py-1.5 text-sm' : 'px-3 py-1 text-xs';
  return (
    <span className={`${padding} rounded-full font-semibold border ${colors}`}>
      {severity.toUpperCase()}
    </span>
  );
};

export default SeverityBadge;
