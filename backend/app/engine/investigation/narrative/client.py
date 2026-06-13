from __future__ import annotations

from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Dict, List, Set

from app.models.attack_story import IncidentSeverity
from app.models.evidence import EvidenceType
from app.schemas.narrative import ClaimResult, NarrativeResult
from app.schemas.timeline import InvestigationTimelineSchema


class BaseAIClient(ABC):
    """Abstract interface for all AI narrative generation clients.

    Concrete implementations must override generate() and return a
    NarrativeResult. They must not perform any database operations,
    import SQLAlchemy, or modify the InvestigationTimelineSchema.

    The contract:
    - Accepts an InvestigationTimelineSchema as the sole input.
    - Returns a NarrativeResult as the sole output.
    - Must raise ValueError if timeline.entry_count == 0.
    - Must be stateless: the same input must always produce the same
      output (or, for stochastic clients, the seed/parameters must be
      logged for audit purposes per OQ-03).
    - Must not commit, flush, or touch any database session.
    - Must not modify the InvestigationTimelineSchema or any of its entries.
    """

    @abstractmethod
    def generate(self, timeline: InvestigationTimelineSchema) -> NarrativeResult:
        """Generate a NarrativeResult from an InvestigationTimelineSchema.

        Args:
            timeline: Ordered, de-duplicated evidence timeline produced by
                      TimelineEngine.build(). Must not be modified.

        Returns:
            NarrativeResult containing title, narrative, severity, confidence,
            and a non-empty list of ClaimResult objects.

        Raises:
            ValueError: If timeline.entry_count == 0. An empty timeline
                        cannot produce a valid, explainable AttackStory.
        """


class RuleBasedAIClient(BaseAIClient):
    """Deterministic, rule-based AI narrative generation client."""

    def generate(self, timeline: InvestigationTimelineSchema) -> NarrativeResult:
        if timeline.entry_count == 0 or not timeline.entries:
            raise ValueError("An empty timeline cannot produce a valid, explainable AttackStory.")

        claims: List[ClaimResult] = []
        processed_entry_ids = set()

        # Group entries by cluster_id
        # Note (TD-09 limitation): cluster_ids do not preserve correlation type,
        # therefore grouping operates on shared cluster_ids only.
        cluster_to_entries = defaultdict(list)
        for entry in timeline.entries:
            for cluster_id in entry.cluster_ids:
                cluster_to_entries[cluster_id].append(entry)

        # Generate multi-evidence claims for grouped attack-chains
        has_high_chain = False
        for cluster_id in sorted(cluster_to_entries.keys()):
            group = cluster_to_entries[cluster_id]
            if len(group) > 1:
                group_types = {e.type for e in group}
                if group_types != {EvidenceType.auth, EvidenceType.process}:
                    has_high_chain = True
                    
                evidence_ids = [e.evidence_id for e in group]
                
                claim_text = f"An attack chain involving {len(group)} correlated events was detected."
                hosts = list(dict.fromkeys([e.host_id for e in group if e.host_id]))
                if hosts:
                    claim_text += f" Affected hosts: {', '.join(hosts)}."

                claims.append(ClaimResult(
                    claim=claim_text,
                    confidence=0.9,
                    supporting_evidence_ids=evidence_ids
                ))
                for e in group:
                    processed_entry_ids.add(e.evidence_id)

        # Generate single-evidence claims for ungrouped entries
        # Note (Determinism assumption): TimelineAssembler provides stable
        # chronological ordering, which stabilizes claim iteration order.
        for entry in timeline.entries:
            if entry.evidence_id not in processed_entry_ids:
                if entry.type == EvidenceType.process:
                    process_name = entry.process_name or "unknown_process"
                    claim_text = f"Process '{process_name}' executed on host '{entry.host_id}' at {entry.timestamp}."
                    conf = 0.7
                elif entry.type == EvidenceType.network:
                    ip_address = entry.ip_address or "unknown_ip"
                    claim_text = f"Network connection to {ip_address} observed from host '{entry.host_id}'."
                    conf = 0.8
                elif entry.type == EvidenceType.file:
                    file_path = entry.file_path or "unknown_file"
                    claim_text = f"File '{file_path}' was modified on host '{entry.host_id}'."
                    conf = 0.6
                elif entry.type == EvidenceType.registry:
                    file_path = entry.file_path or "unknown_key"
                    process_name = entry.process_name or "unknown_process"
                    claim_text = f"Registry key '{file_path}' was modified by '{process_name}'."
                    conf = 0.6
                elif entry.type == EvidenceType.auth:
                    status = entry.data.get("status", "unknown")
                    user = entry.user_id if entry.user_id else "unknown_user"
                    ip = entry.ip_address or "unknown_ip"
                    if status == "success":
                        claim_text = f"Successful authentication by user '{user}' from {ip}."
                    else:
                        claim_text = f"Failed authentication attempt by user '{user}' from {ip}."
                    conf = 0.8
                elif entry.type == EvidenceType.dns:
                    query = entry.data.get("query", "unknown_domain")
                    ip = entry.data.get("query_results", "unknown_ip")
                    claim_text = f"DNS lookup for '{query}' resolving to {ip}."
                    conf = 0.7
                else:
                    claim_text = f"Suspicious activity of type {entry.type.value} observed on host '{entry.host_id}'."
                    conf = 0.5
                    
                claims.append(ClaimResult(
                    claim=claim_text,
                    confidence=conf,
                    supporting_evidence_ids=[entry.evidence_id]
                ))

        # Severity derivation
        types_present = {e.type for e in timeline.entries}
        failed_auth_count = sum(1 for e in timeline.entries if e.type == EvidenceType.auth and e.data.get("status") != "success")
        
        if has_high_chain:
            severity = IncidentSeverity.high
        elif EvidenceType.network in types_present:
            severity = IncidentSeverity.medium
        elif EvidenceType.process in types_present:
            severity = IncidentSeverity.medium
        elif failed_auth_count > 1:
            severity = IncidentSeverity.medium
        else:
            severity = IncidentSeverity.low

        # Confidence calculation
        overall_confidence = sum(c.confidence for c in claims) / len(claims) if claims else 0.0

        # Title generation
        primary_host_id = timeline.entries[0].host_id if timeline.entries and timeline.entries[0].host_id else "unknown_host"
        first_timestamp = timeline.entries[0].timestamp if timeline.entries else "unknown_time"
        title = f"{severity.value.capitalize()} Attack Detected on {primary_host_id} at {first_timestamp}"

        # Narrative generation
        narrative_lines = [
            f"Investigation timeline analysis revealed a {severity.value} severity incident.",
            "The following key activities were observed:"
        ]
        for c in claims:
            narrative_lines.append(f"- {c.claim}")
        narrative = "\n".join(narrative_lines)

        return NarrativeResult(
            title=title,
            narrative=narrative,
            severity=severity,
            confidence=overall_confidence,
            claims=claims
        )
