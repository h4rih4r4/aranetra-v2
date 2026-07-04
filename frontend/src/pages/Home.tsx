import React from 'react';
import InvestigationTable from '../features/queue/InvestigationTable';

const Home: React.FC = () => {
  return (
    <div className="p-8 max-w-7xl mx-auto">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-white tracking-tight">Investigation Queue</h1>
        <p className="text-gray-500 mt-1 text-sm">
          Prioritized list of automated security investigations pending analyst review.
        </p>
      </div>
      <InvestigationTable />
    </div>
  );
};

export default Home;
