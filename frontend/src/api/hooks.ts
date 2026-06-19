import { useQuery } from '@tanstack/react-query';
import type { UseQueryResult } from '@tanstack/react-query';
import { api } from './client';
import type {
  HealthResponse,
  InvestigationListResponse,
  InvestigationSummaryResponse,
  InvestigationStoryResponse,
  InvestigationMitreResponse,
  InvestigationTimelineResponse,
  EvidenceResponse
} from './types';

export const useHealth = (): UseQueryResult<HealthResponse, Error> => {
  return useQuery({
    queryKey: ['health'],
    queryFn: api.getHealth,
    staleTime: 60000, // 1 minute
  });
};

export const useInvestigationsList = (limit: number = 50): UseQueryResult<InvestigationListResponse[], Error> => {
  return useQuery({
    queryKey: ['investigations', limit],
    queryFn: () => api.getInvestigations(limit),
  });
};

export const useInvestigationSummary = (id: string): UseQueryResult<InvestigationSummaryResponse, Error> => {
  return useQuery({
    queryKey: ['investigation', id],
    queryFn: () => api.getInvestigation(id),
    enabled: !!id,
  });
};

export const useInvestigationStory = (id: string): UseQueryResult<InvestigationStoryResponse, Error> => {
  return useQuery({
    queryKey: ['investigation', id, 'story'],
    queryFn: () => api.getInvestigationStory(id),
    enabled: !!id,
  });
};

export const useInvestigationMitre = (id: string): UseQueryResult<InvestigationMitreResponse, Error> => {
  return useQuery({
    queryKey: ['investigation', id, 'mitre'],
    queryFn: () => api.getInvestigationMitre(id),
    enabled: !!id,
  });
};

export const useInvestigationTimeline = (id: string): UseQueryResult<InvestigationTimelineResponse, Error> => {
  return useQuery({
    queryKey: ['investigation', id, 'timeline'],
    queryFn: () => api.getInvestigationTimeline(id),
    enabled: !!id,
  });
};

export const useInvestigationEvidence = (id: string): UseQueryResult<EvidenceResponse[], Error> => {
  return useQuery({
    queryKey: ['investigation', id, 'evidence'],
    queryFn: () => api.getInvestigationEvidence(id),
    enabled: !!id,
  });
};
