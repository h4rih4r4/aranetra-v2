import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import Home from './pages/Home';
import InvestigationDetail from './pages/InvestigationDetail';
import Login from './pages/Login';
import { TOKEN_KEY } from './api/client';

const PrivateRoute: React.FC<{ element: React.ReactElement }> = ({ element }) => {
  const token = localStorage.getItem(TOKEN_KEY);
  return token ? element : <Navigate to="/login" replace />;
};

const App: React.FC = () => {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/"
        element={
          <PrivateRoute
            element={
              <div className="min-h-screen bg-gray-950">
                {/* ── Top Nav ─────────────────────────────────── */}
                <nav className="bg-gray-900 border-b border-gray-800 px-6 py-3 flex items-center justify-between shadow-sm">
                  <div className="flex items-center gap-3">
                    <div className="w-7 h-7 rounded-lg bg-indigo-600 flex items-center justify-center">
                      <svg className="w-4 h-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                          d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                      </svg>
                    </div>
                    <span className="text-white font-semibold tracking-tight">Aranetra</span>
                    <span className="hidden sm:block text-gray-500 text-xs">AI-Augmented SOC</span>
                  </div>
                  <button
                    onClick={() => { localStorage.removeItem(TOKEN_KEY); window.location.href = '/login'; }}
                    className="text-xs text-gray-400 hover:text-white transition-colors"
                  >
                    Sign out
                  </button>
                </nav>
                <main>
                  <Home />
                </main>
              </div>
            }
          />
        }
      />
      <Route
        path="/investigations/:id"
        element={
          <PrivateRoute
            element={
              <div className="min-h-screen bg-gray-950">
                <nav className="bg-gray-900 border-b border-gray-800 px-6 py-3 flex items-center justify-between shadow-sm">
                  <div className="flex items-center gap-3">
                    <div className="w-7 h-7 rounded-lg bg-indigo-600 flex items-center justify-center">
                      <svg className="w-4 h-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                          d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                      </svg>
                    </div>
                    <span className="text-white font-semibold tracking-tight">Aranetra</span>
                    <span className="hidden sm:block text-gray-500 text-xs">AI-Augmented SOC</span>
                  </div>
                  <button
                    onClick={() => { localStorage.removeItem(TOKEN_KEY); window.location.href = '/login'; }}
                    className="text-xs text-gray-400 hover:text-white transition-colors"
                  >
                    Sign out
                  </button>
                </nav>
                <main>
                  <InvestigationDetail />
                </main>
              </div>
            }
          />
        }
      />
    </Routes>
  );
};

export default App;
