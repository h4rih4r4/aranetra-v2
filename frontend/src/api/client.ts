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

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export const TOKEN_KEY = 'aranetra_access_token';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
});

// Inject JWT Bearer token from localStorage
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) {
    config.headers['Authorization'] = `Bearer ${token}`;
  }
  return config;
});

// On 401, clear token and redirect to login
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem(TOKEN_KEY);
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export const authApi = {
  login: async (username: string, password: string): Promise<string> => {
    const form = new FormData();
    form.append('username', username);
    form.append('password', password);
    const { data } = await axios.post<{ access_token: string }>(
      `${API_BASE_URL}/auth/token`,
      form,
    );
    return data.access_token;
  },
};

export const api = {
  getHealth: async (): Promise<HealthResponse> => {
    const { data } = await apiClient.get<HealthResponse>('/health');
    return data;
  },

  getInvestigations: async (limit: number = 50): Promise<InvestigationListResponse[]> => {
    const { data } = await apiClient.get<InvestigationListResponse[]>('/investigations/', {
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
