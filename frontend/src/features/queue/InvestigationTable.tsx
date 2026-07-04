import React from 'react';
import { useInvestigationsList } from '../../api/hooks';
import InvestigationRow from './InvestigationRow';

const InvestigationTable: React.FC = () => {
  const { data: investigations, isLoading, isError, error } = useInvestigationsList(50);

  if (isLoading) {
    return (
      <div className="bg-gray-900 border border-gray-800 p-12 rounded-xl flex flex-col justify-center items-center h-64">
        <div className="w-8 h-8 border-4 border-indigo-800 border-t-indigo-400 rounded-full animate-spin mb-4" />
        <div className="text-gray-400 font-medium">Loading investigations…</div>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="bg-red-900/20 border border-red-800 p-8 rounded-xl text-red-400">
        <h3 className="text-lg font-bold mb-2">Failed to load investigations</h3>
        <p className="text-red-500 text-sm">{error?.message || 'Unable to connect to backend.'}</p>
      </div>
    );
  }

  if (!investigations || investigations.length === 0) {
    return (
      <div className="bg-gray-900 border border-gray-800 p-12 rounded-xl flex flex-col justify-center items-center h-64">
        <svg className="w-12 h-12 text-gray-600 mb-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
            d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
        </svg>
        <div className="text-gray-400 font-medium text-lg">No investigations found</div>
        <p className="text-gray-600 text-sm mt-1">Alerts will appear here once ingested.</p>
      </div>
    );
  }

  return (
    <div className="bg-gray-900 border border-gray-800 rounded-xl overflow-hidden shadow-xl">
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-gray-800 text-gray-500 uppercase text-xs tracking-wider">
              <th className="py-3.5 px-5 font-semibold">Severity</th>
              <th className="py-3.5 px-5 font-semibold">Confidence</th>
              <th className="py-3.5 px-5 font-semibold">Status</th>
              <th className="py-3.5 px-5 font-semibold">Title</th>
              <th className="py-3.5 px-5 font-semibold">Created</th>
            </tr>
          </thead>
          <tbody>
            {investigations.map((inv) => (
              <InvestigationRow key={inv.id} investigation={inv} />
            ))}
          </tbody>
        </table>
      </div>
      <div className="bg-gray-900/50 px-5 py-3 border-t border-gray-800 text-xs text-gray-500 text-right">
        {investigations.length} investigations
      </div>
    </div>
  );
};

export default InvestigationTable;
