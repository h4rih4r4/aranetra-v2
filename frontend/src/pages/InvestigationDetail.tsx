import React from 'react';
import { useParams, Link } from 'react-router-dom';

const InvestigationDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();

  return (
    <div className="p-8">
      <Link to="/" className="text-blue-500 hover:underline mb-4 inline-block">&larr; Back to Queue</Link>
      <h1 className="text-3xl font-bold text-gray-800 mb-2">Investigation Detail</h1>
      <p className="text-sm text-gray-500 mb-6 font-mono">ID: {id}</p>
      
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white p-6 rounded-lg shadow min-h-[200px]">
          <h2 className="text-xl font-semibold mb-2">Attack Story (Phase 4)</h2>
          <p className="text-gray-600 text-sm">Will consume GET /investigations/{id}/story</p>
        </div>
        <div className="bg-white p-6 rounded-lg shadow min-h-[200px]">
          <h2 className="text-xl font-semibold mb-2">MITRE Mappings (Phase 5)</h2>
          <p className="text-gray-600 text-sm">Will consume GET /investigations/{id}/story/mitre</p>
        </div>
        <div className="bg-white p-6 rounded-lg shadow min-h-[300px] lg:col-span-2">
          <h2 className="text-xl font-semibold mb-2">Timeline & Evidence (Phase 5)</h2>
          <p className="text-gray-600 text-sm">Will consume GET /investigations/{id}/timeline and /evidence</p>
        </div>
      </div>
    </div>
  );
};

export default InvestigationDetail;
