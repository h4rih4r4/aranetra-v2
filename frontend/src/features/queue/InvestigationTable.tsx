import React from 'react';
import { useInvestigationsList } from '../../api/hooks';
import InvestigationRow from './InvestigationRow';

const InvestigationTable: React.FC = () => {
  const { data: investigations, isLoading, isError, error } = useInvestigationsList(50);

  if (isLoading) {
    return (
      <div className="bg-white p-12 rounded-xl shadow-sm flex flex-col justify-center items-center h-64 border border-gray-100">
        <div className="w-8 h-8 border-4 border-indigo-200 border-t-indigo-600 rounded-full animate-spin mb-4"></div>
        <div className="text-gray-500 font-medium">Loading investigations...</div>
      </div>
    );
  }

  if (isError) {
    return (
      <div className="bg-red-50 border border-red-200 p-8 rounded-xl shadow-sm text-red-700">
        <h3 className="text-lg font-bold mb-2">Failed to load investigations</h3>
        <p className="text-red-600">{error?.message || 'An unknown error occurred while connecting to the backend.'}</p>
      </div>
    );
  }

  if (!investigations || investigations.length === 0) {
    return (
      <div className="bg-white p-12 rounded-xl shadow-sm flex flex-col justify-center items-center h-64 border border-gray-100">
        <div className="text-gray-400 mb-2">
          <svg className="w-12 h-12" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
        </div>
        <div className="text-gray-600 font-medium text-lg">No investigations found</div>
        <p className="text-gray-400 text-sm mt-1">Submit a raw alert payload to begin.</p>
      </div>
    );
  }

  return (
    <div className="bg-white shadow-sm rounded-xl border border-gray-200 overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="bg-gray-50 text-gray-500 uppercase text-xs leading-normal border-b border-gray-200 tracking-wider">
              <th className="py-4 px-6 font-semibold">Severity</th>
              <th className="py-4 px-6 font-semibold">Confidence</th>
              <th className="py-4 px-6 font-semibold">Status</th>
              <th className="py-4 px-6 font-semibold">Title</th>
              <th className="py-4 px-6 font-semibold">Created</th>
            </tr>
          </thead>
          <tbody className="text-gray-600 text-sm font-light">
            {investigations.map((inv) => (
              <InvestigationRow key={inv.id} investigation={inv} />
            ))}
          </tbody>
        </table>
      </div>
      <div className="bg-gray-50 px-6 py-3 border-t border-gray-200 text-xs text-gray-500 text-right">
        Showing {investigations.length} most recent investigations
      </div>
    </div>
  );
};

export default InvestigationTable;
