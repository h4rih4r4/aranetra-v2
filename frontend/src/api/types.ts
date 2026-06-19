export interface InvestigationListResponse {
  id: string;
  title: string;
  severity: string;
  confidence: number;
  status: string;
  created_at: string | null;
}

export interface InvestigationSummaryResponse {
  id: string;
  title: string;
  narrative: string;
  severity: string;
  confidence: number;
  status: string;
  incident_id: string | null;
}

export interface StoryReasoningResponse {
  id: string;
  claim: string;
  confidence: number;
  supporting_evidence_ids: string[];
}

export interface InvestigationStoryResponse {
  id: string;
  title: string;
  narrative: string;
  severity: string;
  confidence: number;
  status: string;
  incident_id: string | null;
  created_at: string | null;
  reasonings: StoryReasoningResponse[];
}

export interface StoryMitreMappingResponse {
  id: string;
  story_id: string;
  technique_id: string;
  confidence: number;
  evidence_ids: string[];
}

export interface InvestigationMitreResponse {
  id: string;
  mitre_mappings: StoryMitreMappingResponse[];
}

export interface EvidenceResponse {
  id: string;
  source_alert_id: string;
  type: string;
  timestamp: string;
  host_id: string | null;
  user_id: string | null;
  process_name: string | null;
  ip_address: string | null;
  file_path: string | null;
  hash: string | null;
  data: Record<string, any>;
  created_at: string | null;
}

export interface TimelineEntryReadResponse {
  sequence_order: number;
  evidence_id: string;
  source_alert_id: string;
  timestamp: string;
  type: string;
  host_id: string | null;
  user_id: string | null;
  process_name: string | null;
  ip_address: string | null;
  file_path: string | null;
  hash: string | null;
  data: Record<string, any>;
}

export interface InvestigationTimelineResponse {
  timeline_id: string;
  created_at: string | null;
  entry_count: number;
  entries: TimelineEntryReadResponse[];
}

export interface HealthResponse {
  status: string;
}
