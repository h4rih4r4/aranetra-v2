import React from 'react';

interface Props {
  title: string;
  isLoading?: boolean;
  isError?: boolean;
  errorMessage?: string;
  onRetry?: () => void;
  children: React.ReactNode;
}

const PanelCard: React.FC<Props> = ({ title, isLoading, isError, errorMessage, onRetry, children }) => {
  return (
    <div className="bg-gray-900 rounded-xl border border-gray-800 overflow-hidden shadow-lg">
      <div className="px-6 py-4 border-b border-gray-800 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-gray-300 tracking-wide uppercase">{title}</h2>
      </div>
      <div className="p-6">
        {isLoading && (
          <div className="space-y-3 animate-pulse">
            <div className="h-4 bg-gray-800 rounded w-3/4" />
            <div className="h-4 bg-gray-800 rounded w-full" />
            <div className="h-4 bg-gray-800 rounded w-5/6" />
            <div className="h-4 bg-gray-800 rounded w-2/3" />
          </div>
        )}
        {isError && !isLoading && (
          <div className="flex flex-col items-start gap-3 text-red-400 bg-red-900/20 border border-red-800 rounded-lg p-4">
            <div className="flex items-center gap-2">
              <svg className="w-5 h-5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
              </svg>
              <span className="font-semibold text-sm">Failed to load {title}</span>
            </div>
            <p className="text-xs text-red-500">{errorMessage ?? 'An unknown error occurred.'}</p>
            {onRetry && (
              <button onClick={onRetry} className="text-xs font-medium text-red-400 underline hover:text-red-300">
                Retry
              </button>
            )}
          </div>
        )}
        {!isLoading && !isError && children}
      </div>
    </div>
  );
};

export default PanelCard;
