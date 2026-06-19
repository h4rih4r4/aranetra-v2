import React, { useState } from 'react';
import PanelCard from '../../components/PanelCard';
import type { InvestigationStoryResponse } from '../../api/types';

interface Props {
  data: InvestigationStoryResponse | undefined;
  isLoading: boolean;
  isError: boolean;
  error: Error | null;
  onRetry: () => void;
}

const StoryPanel: React.FC<Props> = ({ data, isLoading, isError, error, onRetry }) => {
  const [reasoningOpen, setReasoningOpen] = useState(false);

  return (
    <PanelCard
      title="Attack Story"
      isLoading={isLoading}
      isError={isError}
      errorMessage={error?.message}
      onRetry={onRetry}
    >
      {data && (
        <div className="space-y-6">
          {/* Narrative */}
          <div className="prose prose-sm max-w-none text-gray-700 leading-relaxed">
            <p className="whitespace-pre-wrap">{data.narrative}</p>
          </div>

          {/* Severity / Confidence row */}
          <div className="flex items-center gap-4 pt-2 border-t border-gray-100">
            <div className="text-xs text-gray-500">
              Confidence:{' '}
              <span className="font-semibold text-gray-800">
                {Math.round(data.confidence * 100)}%
              </span>
            </div>
            <div className="text-xs text-gray-500">
              Status:{' '}
              <span className="font-semibold text-gray-800 capitalize">{data.status}</span>
            </div>
          </div>

          {/* Reasoning chains */}
          {data.reasonings && data.reasonings.length > 0 && (
            <div>
              <button
                onClick={() => setReasoningOpen((o) => !o)}
                className="flex items-center gap-2 text-sm font-medium text-indigo-600 hover:text-indigo-800 transition-colors"
              >
                <svg
                  className={`w-4 h-4 transition-transform ${reasoningOpen ? 'rotate-90' : ''}`}
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                </svg>
                AI Reasoning Chains ({data.reasonings.length})
              </button>

              {reasoningOpen && (
                <div className="mt-3 space-y-3">
                  {data.reasonings.map((r) => (
                    <div key={r.id} className="border-l-4 border-indigo-200 bg-indigo-50 rounded-r-lg p-4">
                      <p className="text-sm text-indigo-900 font-medium leading-snug">{r.claim}</p>
                      <div className="mt-2 flex items-center gap-3">
                        <span className="text-xs bg-indigo-100 text-indigo-700 font-semibold px-2 py-0.5 rounded-full border border-indigo-200">
                          {Math.round(r.confidence * 100)}% confidence
                        </span>
                        {r.supporting_evidence_ids && r.supporting_evidence_ids.length > 0 && (
                          <div className="flex flex-wrap gap-1">
                            {r.supporting_evidence_ids.map((eid) => (
                              <a
                                key={eid}
                                href={`#evidence-${eid}`}
                                className="text-xs bg-gray-100 text-gray-600 font-mono px-2 py-0.5 rounded border border-gray-200 hover:bg-indigo-100 hover:text-indigo-700 transition-colors"
                                title="Jump to evidence"
                              >
                                {eid.slice(0, 8)}…
                              </a>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </PanelCard>
  );
};

export default StoryPanel;
