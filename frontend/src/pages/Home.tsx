import React from 'react';
import InvestigationTable from '../features/queue/InvestigationTable';

const Home: React.FC = () => {
  return (
    <div className="p-8 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-end mb-8 gap-4">
        <div>
          <h1 className="text-3xl font-bold text-gray-900 tracking-tight">Investigation Queue</h1>
          <p className="text-gray-500 mt-2 text-sm">Prioritized list of automated security investigations pending analyst review.</p>
        </div>
      </div>
      
      <InvestigationTable />
    </div>
  );
};

export default Home;
