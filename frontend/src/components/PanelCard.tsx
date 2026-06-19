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
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
      <div className="px-6 py-4 border-b border-gray-100 flex items-center justify-between">
        <h2 className="text-base font-semibold text-gray-800 tracking-tight">{title}</h2>
      </div>
      <div className="p-6">
        {isLoading && (
          <div className="space-y-3 animate-pulse">
            <div className="h-4 bg-gray-200 rounded w-3/4" />
            <div className="h-4 bg-gray-200 rounded w-full" />
            <div className="h-4 bg-gray-200 rounded w-5/6" />
            <div className="h-4 bg-gray-200 rounded w-2/3" />
          </div>
        )}
        {isError && !isLoading && (
          <div className="flex flex-col items-start gap-3 text-red-700 bg-red-50 border border-red-200 rounded-lg p-4">
            <div className="flex items-center gap-2">
              <svg className="w-5 h-5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
              </svg>
              <span className="font-semibold text-sm">Failed to load {title}</span>
            </div>
            <p className="text-xs text-red-600">{errorMessage ?? 'An unknown error occurred.'}</p>
            {onRetry && (
              <button onClick={onRetry} className="text-xs font-medium text-red-700 underline hover:text-red-900">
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
