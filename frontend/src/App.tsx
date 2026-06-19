import React from 'react';
import { Routes, Route } from 'react-router-dom';
import Home from './pages/Home';
import InvestigationDetail from './pages/InvestigationDetail';

const App: React.FC = () => {
  return (
    <div className="min-h-screen bg-gray-50">
      <nav className="bg-gray-800 text-white p-4 shadow-md">
        <div className="container mx-auto font-semibold text-lg">Aranetra Analyst UI</div>
      </nav>
      <main className="container mx-auto">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/investigations/:id" element={<InvestigationDetail />} />
        </Routes>
      </main>
    </div>
  );
};

export default App;
