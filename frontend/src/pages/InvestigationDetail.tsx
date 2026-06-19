import React from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  useInvestigationSummary,
  useInvestigationStory,
  useInvestigationTimeline,
  useInvestigationEvidence,
  useInvestigationMitre,
} from '../api/hooks';
import SeverityBadge from '../components/SeverityBadge';
import StoryPanel from '../features/detail/StoryPanel';
import TimelinePanel from '../features/detail/TimelinePanel';
import MitrePanel from '../features/detail/MitrePanel';
import EvidencePanel from '../features/detail/EvidencePanel';

const InvestigationDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const safeId = id ?? '';

  const summary  = useInvestigationSummary(safeId);
  const story    = useInvestigationStory(safeId);
  const timeline = useInvestigationTimeline(safeId);
  const evidence = useInvestigationEvidence(safeId);
  const mitre    = useInvestigationMitre(safeId);

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">

      {/* ── Header ─────────────────────────────────────────────────── */}
      <div>
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-sm text-indigo-600 hover:text-indigo-800 font-medium mb-4 transition-colors"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
          </svg>
          Back to Queue
        </Link>

        {summary.isLoading && (
          <div className="animate-pulse space-y-2">
            <div className="h-8 bg-gray-200 rounded w-1/2" />
            <div className="h-4 bg-gray-100 rounded w-1/3" />
          </div>
        )}

        {summary.isError && !summary.isLoading && (
          <div className="text-red-600 text-sm">
            Failed to load investigation header.{' '}
            <button onClick={() => summary.refetch()} className="underline">Retry</button>
          </div>
        )}

        {summary.data && (
          <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold text-gray-900 tracking-tight leading-tight">
                {summary.data.title}
              </h1>
              <p className="mt-1 text-xs text-gray-400 font-mono">{safeId}</p>
            </div>
            <div className="flex items-center gap-3 shrink-0">
              <SeverityBadge severity={summary.data.severity} size="md" />
              <div className="flex items-center gap-2">
                <div className="w-20 bg-gray-200 rounded-full h-2 overflow-hidden">
                  <div
                    className="bg-indigo-500 h-2 rounded-full"
                    style={{ width: `${Math.round(summary.data.confidence * 100)}%` }}
                  />
                </div>
                <span className="text-sm font-semibold text-gray-700">
                  {Math.round(summary.data.confidence * 100)}%
                </span>
              </div>
              <span className="text-xs bg-gray-100 text-gray-700 border border-gray-200 px-3 py-1 rounded-full font-medium capitalize">
                {summary.data.status}
              </span>
            </div>
          </div>
        )}
      </div>

      {/* ── Story ──────────────────────────────────────────────────── */}
      <StoryPanel
        data={story.data}
        isLoading={story.isLoading}
        isError={story.isError}
        error={story.error}
        onRetry={() => story.refetch()}
      />

      {/* ── Timeline + Evidence side by side on large screens ──────── */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <TimelinePanel
          data={timeline.data}
          isLoading={timeline.isLoading}
          isError={timeline.isError}
          error={timeline.error}
          onRetry={() => timeline.refetch()}
        />
        <MitrePanel
          data={mitre.data}
          isLoading={mitre.isLoading}
          isError={mitre.isError}
          error={mitre.error}
          onRetry={() => mitre.refetch()}
        />
      </div>

      {/* ── Evidence (full width) ──────────────────────────────────── */}
      <EvidencePanel
        data={evidence.data}
        isLoading={evidence.isLoading}
        isError={evidence.isError}
        error={evidence.error}
        onRetry={() => evidence.refetch()}
      />
    </div>
  );
};

export default InvestigationDetail;
