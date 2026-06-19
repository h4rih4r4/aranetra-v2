import axios from 'axios';
import type {
  HealthResponse,
  InvestigationListResponse,
  InvestigationSummaryResponse,
  InvestigationStoryResponse,
  InvestigationMitreResponse,
  InvestigationTimelineResponse,
  EvidenceResponse
} from './types';

// In production, this should come from environment variables.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const API_KEY = import.meta.env.VITE_API_KEY || 'SECRET_API_KEY';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
});

// Inject API key into all requests
apiClient.interceptors.request.use((config) => {
  config.headers['X-API-Key'] = API_KEY;
  return config;
});

export const api = {
  getHealth: async (): Promise<HealthResponse> => {
    const { data } = await apiClient.get<HealthResponse>('/health');
    return data;
  },
  
  getInvestigations: async (limit: number = 50): Promise<InvestigationListResponse[]> => {
    const { data } = await apiClient.get<InvestigationListResponse[]>('/investigations', {
      params: { limit }
    });
    return data;
  },

  getInvestigation: async (id: string): Promise<InvestigationSummaryResponse> => {
    const { data } = await apiClient.get<InvestigationSummaryResponse>(`/investigations/${id}`);
    return data;
  },

  getInvestigationStory: async (id: string): Promise<InvestigationStoryResponse> => {
    const { data } = await apiClient.get<InvestigationStoryResponse>(`/investigations/${id}/story`);
    return data;
  },

  getInvestigationMitre: async (id: string): Promise<InvestigationMitreResponse> => {
    const { data } = await apiClient.get<InvestigationMitreResponse>(`/investigations/${id}/story/mitre`);
    return data;
  },

  getInvestigationTimeline: async (id: string): Promise<InvestigationTimelineResponse> => {
    const { data } = await apiClient.get<InvestigationTimelineResponse>(`/investigations/${id}/timeline`);
    return data;
  },

  getInvestigationEvidence: async (id: string): Promise<EvidenceResponse[]> => {
    const { data } = await apiClient.get<EvidenceResponse[]>(`/investigations/${id}/evidence`);
    return data;
  }
};
