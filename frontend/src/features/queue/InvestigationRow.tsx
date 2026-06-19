import React from 'react';
import { useNavigate } from 'react-router-dom';
import type { InvestigationListResponse } from '../../api/types';

interface Props {
  investigation: InvestigationListResponse;
}

const getSeverityColor = (severity: string) => {
  switch (severity.toLowerCase()) {
    case 'critical': return 'bg-red-100 text-red-800 border-red-200';
    case 'high': return 'bg-orange-100 text-orange-800 border-orange-200';
    case 'medium': return 'bg-yellow-100 text-yellow-800 border-yellow-200';
    case 'low': return 'bg-green-100 text-green-800 border-green-200';
    case 'informational': return 'bg-blue-100 text-blue-800 border-blue-200';
    default: return 'bg-gray-100 text-gray-800 border-gray-200';
  }
};

const InvestigationRow: React.FC<Props> = ({ investigation }) => {
  const navigate = useNavigate();

  const handleRowClick = () => {
    navigate(`/investigations/${investigation.id}`);
  };

  const formattedDate = investigation.created_at 
    ? new Date(investigation.created_at).toLocaleString() 
    : 'N/A';

  return (
    <tr 
      onClick={handleRowClick}
      className="border-b border-gray-200 hover:bg-gray-50 cursor-pointer transition-colors"
    >
      <td className="py-4 px-6 whitespace-nowrap">
        <span className={`px-3 py-1 rounded-full text-xs font-semibold border ${getSeverityColor(investigation.severity)}`}>
          {investigation.severity.toUpperCase()}
        </span>
      </td>
      <td className="py-4 px-6 whitespace-nowrap">
        <div className="flex items-center">
          <div className="w-16 bg-gray-200 rounded-full h-2 mr-3 overflow-hidden">
            <div 
              className="bg-indigo-600 h-2 rounded-full" 
              style={{ width: `${Math.round(investigation.confidence * 100)}%` }}
            ></div>
          </div>
          <span className="text-sm font-medium text-gray-700">
            {Math.round(investigation.confidence * 100)}%
          </span>
        </div>
      </td>
      <td className="py-4 px-6 whitespace-nowrap text-sm text-gray-700 capitalize font-medium">
        {investigation.status}
      </td>
      <td className="py-4 px-6 text-sm text-gray-900 font-semibold max-w-md truncate">
        {investigation.title}
      </td>
      <td className="py-4 px-6 whitespace-nowrap text-sm text-gray-500">
        {formattedDate}
      </td>
    </tr>
  );
};

export default InvestigationRow;
