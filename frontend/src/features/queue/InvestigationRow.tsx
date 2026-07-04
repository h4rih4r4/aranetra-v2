import React from 'react';
import { useNavigate } from 'react-router-dom';
import type { InvestigationListResponse } from '../../api/types';

interface Props {
  investigation: InvestigationListResponse;
}

const getSeverityColor = (severity: string) => {
  switch (severity.toLowerCase()) {
    case 'critical':      return 'bg-red-900/40 text-red-300 border-red-700';
    case 'high':          return 'bg-orange-900/40 text-orange-300 border-orange-700';
    case 'medium':        return 'bg-yellow-900/40 text-yellow-300 border-yellow-700';
    case 'low':           return 'bg-green-900/40 text-green-300 border-green-700';
    case 'informational': return 'bg-blue-900/40 text-blue-300 border-blue-700';
    default:              return 'bg-gray-800 text-gray-300 border-gray-600';
  }
};

const InvestigationRow: React.FC<Props> = ({ investigation }) => {
  const navigate = useNavigate();

  const formattedDate = investigation.created_at
    ? new Date(investigation.created_at).toLocaleString()
    : 'N/A';

  return (
    <tr
      onClick={() => navigate(`/investigations/${investigation.id}`)}
      className="border-b border-gray-800 hover:bg-gray-800/50 cursor-pointer transition-colors"
    >
      <td className="py-3.5 px-5 whitespace-nowrap">
        <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${getSeverityColor(investigation.severity)}`}>
          {investigation.severity.toUpperCase()}
        </span>
      </td>
      <td className="py-3.5 px-5 whitespace-nowrap">
        <div className="flex items-center gap-2">
          <div className="w-14 bg-gray-700 rounded-full h-1.5 overflow-hidden">
            <div
              className="bg-indigo-500 h-1.5 rounded-full"
              style={{ width: `${Math.round(investigation.confidence * 100)}%` }}
            />
          </div>
          <span className="text-xs font-medium text-gray-300">
            {Math.round(investigation.confidence * 100)}%
          </span>
        </div>
      </td>
      <td className="py-3.5 px-5 whitespace-nowrap text-xs text-gray-400 capitalize font-medium">
        {investigation.status}
      </td>
      <td className="py-3.5 px-5 text-sm text-gray-200 font-medium max-w-md truncate">
        {investigation.title}
      </td>
      <td className="py-3.5 px-5 whitespace-nowrap text-xs text-gray-500">
        {formattedDate}
      </td>
    </tr>
  );
};

export default InvestigationRow;
