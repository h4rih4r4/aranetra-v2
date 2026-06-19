import React, { useState } from 'react';
import PanelCard from '../../components/PanelCard';
import type { InvestigationTimelineResponse, TimelineEntryReadResponse } from '../../api/types';

interface Props {
  data: InvestigationTimelineResponse | undefined;
  isLoading: boolean;
  isError: boolean;
  error: Error | null;
  onRetry: () => void;
}

const typeConfig: Record<string, { color: string; label: string }> = {
  process:  { color: 'bg-purple-500', label: 'Process' },
  network:  { color: 'bg-blue-500',   label: 'Network' },
  file:     { color: 'bg-orange-500', label: 'File' },
  auth:     { color: 'bg-red-500',    label: 'Auth' },
  dns:      { color: 'bg-teal-500',   label: 'DNS' },
  registry: { color: 'bg-yellow-500', label: 'Registry' },
};

const getPrimaryField = (entry: TimelineEntryReadResponse): string => {
  return entry.process_name ?? entry.ip_address ?? entry.file_path ?? entry.hash ?? '—';
};

const TimelineEntry: React.FC<{ entry: TimelineEntryReadResponse; isLast: boolean }> = ({ entry, isLast }) => {
  const [expanded, setExpanded] = useState(false);
  const cfg = typeConfig[entry.type?.toLowerCase()] ?? { color: 'bg-gray-400', label: entry.type };

  return (
    <div className="flex gap-4">
      {/* Connector */}
      <div className="flex flex-col items-center">
        <div className={`w-3 h-3 rounded-full shrink-0 mt-1 ${cfg.color}`} />
        {!isLast && <div className="w-0.5 bg-gray-200 flex-1 mt-1" />}
      </div>

      {/* Content */}
      <div className={`pb-6 flex-1 ${isLast ? '' : ''}`}>
        <div className="flex flex-wrap items-center gap-2 mb-1">
          <span className={`text-xs font-semibold px-2 py-0.5 rounded-full text-white ${cfg.color}`}>
            {cfg.label}
          </span>
          <span className="text-xs text-gray-400">
            {new Date(entry.timestamp).toLocaleString()}
          </span>
        </div>

        <p className="font-mono text-sm font-semibold text-gray-900 break-all">
          {getPrimaryField(entry)}
        </p>

        {(entry.host_id || entry.user_id) && (
          <p className="text-xs text-gray-400 mt-0.5">
            {entry.host_id && <span>host: {entry.host_id}</span>}
            {entry.host_id && entry.user_id && <span className="mx-1">·</span>}
            {entry.user_id && <span>user: {entry.user_id}</span>}
          </p>
        )}

        <button
          onClick={() => setExpanded((e) => !e)}
          className="mt-2 text-xs text-indigo-500 hover:text-indigo-700 font-medium"
        >
          {expanded ? 'Hide details' : 'Show details'}
        </button>

        {expanded && (
          <pre className="mt-2 p-3 bg-gray-900 text-green-300 text-xs rounded-lg overflow-x-auto leading-relaxed">
            {JSON.stringify(entry.data, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
};

const TimelinePanel: React.FC<Props> = ({ data, isLoading, isError, error, onRetry }) => {
  return (
    <PanelCard
      title="Investigation Timeline"
      isLoading={isLoading}
      isError={isError}
      errorMessage={error?.message}
      onRetry={onRetry}
    >
      {data && (
        <>
          {data.entries && data.entries.length > 0 ? (
            <>
              <div>
                {data.entries.map((entry, idx) => (
                  <TimelineEntry
                    key={`${entry.evidence_id}-${idx}`}
                    entry={entry}
                    isLast={idx === data.entries.length - 1}
                  />
                ))}
              </div>
              <div className="pt-2 border-t border-gray-100 text-xs text-gray-400 text-right">
                {data.entry_count} event{data.entry_count !== 1 ? 's' : ''} in timeline
              </div>
            </>
          ) : (
            <p className="text-sm text-gray-400">No timeline entries available.</p>
          )}
        </>
      )}
    </PanelCard>
  );
};

export default TimelinePanel;
