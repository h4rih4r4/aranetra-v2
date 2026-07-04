import React from 'react';
import PanelCard from '../../components/PanelCard';
import type { InvestigationMitreResponse } from '../../api/types';

interface Props {
  data: InvestigationMitreResponse | undefined;
  isLoading: boolean;
  isError: boolean;
  error: Error | null;
  onRetry: () => void;
}

const MitrePanel: React.FC<Props> = ({ data, isLoading, isError, error, onRetry }) => {
  return (
    <PanelCard
      title="MITRE ATT&CK Mappings"
      isLoading={isLoading}
      isError={isError}
      errorMessage={error?.message}
      onRetry={onRetry}
    >
      {data && (
        <>
          {data.mitre_mappings && data.mitre_mappings.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
              {data.mitre_mappings.map((mapping) => {
                const pct = Math.round(mapping.confidence * 100);
                return (
                  <div
                    key={mapping.id}
                    className="border-l-4 border-orange-600 bg-orange-900/20 rounded-r-xl p-4 flex flex-col gap-3"
                  >
                    {/* Technique ID */}
                    <div>
                      <a
                        href={`https://attack.mitre.org/techniques/${mapping.technique_id.replace('.', '/')}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="font-mono text-lg font-bold text-orange-300 hover:text-orange-200 hover:underline transition-colors"
                      >
                        {mapping.technique_id}
                      </a>
                    </div>

                    {/* Confidence bar */}
                    <div>
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-xs text-gray-500 font-medium">Confidence</span>
                        <span className="text-xs font-semibold text-gray-300">{pct}%</span>
                      </div>
                      <div className="w-full bg-gray-700 rounded-full h-2 overflow-hidden">
                        <div
                          className="bg-orange-500 h-2 rounded-full transition-all"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>

                    {/* Evidence count */}
                    {mapping.evidence_ids && mapping.evidence_ids.length > 0 && (
                      <p className="text-xs text-gray-500">
                        Supported by{' '}
                        <span className="font-semibold text-gray-300">
                          {mapping.evidence_ids.length}
                        </span>{' '}
                        evidence item{mapping.evidence_ids.length !== 1 ? 's' : ''}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="text-sm text-gray-500">No MITRE mappings available for this investigation.</p>
          )}
        </>
      )}
    </PanelCard>
  );
};

export default MitrePanel;
