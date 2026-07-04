import React, { useState } from 'react';
import PanelCard from '../../components/PanelCard';
import type { EvidenceResponse } from '../../api/types';

interface Props {
  data: EvidenceResponse[] | undefined;
  isLoading: boolean;
  isError: boolean;
  error: Error | null;
  onRetry: () => void;
}

const typeBadgeColor: Record<string, string> = {
  process:  'bg-purple-900/50 text-purple-300 border-purple-700',
  network:  'bg-blue-900/50 text-blue-300 border-blue-700',
  file:     'bg-orange-900/50 text-orange-300 border-orange-700',
  auth:     'bg-red-900/50 text-red-300 border-red-700',
  dns:      'bg-teal-900/50 text-teal-300 border-teal-700',
  registry: 'bg-yellow-900/50 text-yellow-300 border-yellow-700',
};

const getPrimary = (ev: EvidenceResponse): string =>
  ev.process_name ?? ev.ip_address ?? ev.file_path ?? ev.hash ?? '—';

const EvidenceRow: React.FC<{ ev: EvidenceResponse; index: number }> = ({ ev, index }) => {
  const [open, setOpen] = useState(false);
  const badgeColor = typeBadgeColor[ev.type?.toLowerCase()] ?? 'bg-gray-800 text-gray-300 border-gray-600';

  return (
    <>
      <tr
        id={`evidence-${ev.id}`}
        onClick={() => setOpen((o) => !o)}
        className={`border-b border-gray-800 cursor-pointer transition-colors ${
          open
            ? 'bg-indigo-900/20'
            : index % 2 === 0
            ? 'bg-gray-900 hover:bg-gray-800/60'
            : 'bg-gray-900/50 hover:bg-gray-800/60'
        }`}
      >
        <td className="px-4 py-3 text-xs text-gray-600 font-mono w-8">{index + 1}</td>
        <td className="px-4 py-3">
          <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${badgeColor}`}>
            {ev.type?.toUpperCase()}
          </span>
        </td>
        <td className="px-4 py-3 text-xs text-gray-400 font-mono">{ev.host_id ?? '—'}</td>
        <td className="px-4 py-3 text-xs text-gray-400">{ev.user_id ?? '—'}</td>
        <td className="px-4 py-3 text-sm text-gray-200 font-mono font-semibold max-w-xs truncate">
          {getPrimary(ev)}
        </td>
        <td className="px-4 py-3 text-xs text-gray-500 whitespace-nowrap">
          {ev.timestamp ? new Date(ev.timestamp).toLocaleString() : '—'}
        </td>
        <td className="px-4 py-3 text-xs text-indigo-500">
          {open ? '▲' : '▼'}
        </td>
      </tr>
      {open && (
        <tr className="bg-gray-950 border-b border-gray-800">
          <td colSpan={7} className="px-6 py-4">
            <pre className="text-green-400 text-xs leading-relaxed overflow-x-auto whitespace-pre-wrap break-all">
              {JSON.stringify(
                {
                  id: ev.id,
                  source_alert_id: ev.source_alert_id,
                  type: ev.type,
                  host_id: ev.host_id,
                  user_id: ev.user_id,
                  process_name: ev.process_name,
                  ip_address: ev.ip_address,
                  file_path: ev.file_path,
                  hash: ev.hash,
                  timestamp: ev.timestamp,
                  created_at: ev.created_at,
                  data: ev.data,
                },
                null,
                2
              )}
            </pre>
          </td>
        </tr>
      )}
    </>
  );
};

const EvidencePanel: React.FC<Props> = ({ data, isLoading, isError, error, onRetry }) => {
  return (
    <PanelCard
      title="Supporting Evidence"
      isLoading={isLoading}
      isError={isError}
      errorMessage={error?.message}
      onRetry={onRetry}
    >
      {data && (
        <>
          {data.length > 0 ? (
            <div className="overflow-x-auto -mx-6 -mb-6">
              <table className="w-full text-left">
                <thead>
                  <tr className="bg-gray-800/60 text-gray-500 text-xs uppercase tracking-wider border-b border-gray-800">
                    <th className="px-4 py-3">#</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Host</th>
                    <th className="px-4 py-3">User</th>
                    <th className="px-4 py-3">Primary Field</th>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3" />
                  </tr>
                </thead>
                <tbody>
                  {data.map((ev, idx) => (
                    <EvidenceRow key={ev.id} ev={ev} index={idx} />
                  ))}
                </tbody>
              </table>
              <div className="px-6 py-3 bg-gray-900/50 border-t border-gray-800 text-xs text-gray-500 text-right">
                {data.length} evidence item{data.length !== 1 ? 's' : ''} · Click any row to expand raw data
              </div>
            </div>
          ) : (
            <p className="text-sm text-gray-500">No evidence records found for this investigation.</p>
          )}
        </>
      )}
    </PanelCard>
  );
};

export default EvidencePanel;
