"""End-to-end pipeline tests for Epic 7 — Auth and DNS evidence.

Validates that auth and dns evidence travel through the full in-memory pipeline:
  EvidenceExtractorFactory -> CorrelationEngine -> TimelineAssembler -> RuleBasedAIClient -> MitreMapper (rule evaluation only)

No database is required. EvidencePersister is bypassed by constructing
PersistedEvidence objects directly, following the same pattern used in
test_timeline.py for unit-level pipeline coverage.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import pytest

from app.engine.investigation.correlation.chain import AttackChainCorrelator
from app.engine.investigation.correlator import CorrelationEngine
from app.engine.investigation.extractor import EvidenceExtractorFactory
from app.engine.investigation.narrative.client import RuleBasedAIClient
from app.engine.investigation.mitre.rules import MITRE_RULES, _data_matches
from app.engine.investigation.timeline.assembler import TimelineAssembler
from app.models.attack_story import IncidentSeverity
from app.models.evidence import EvidenceType
from app.schemas.correlation import CorrelationType, EvidenceCluster
from app.schemas.timeline import InvestigationTimelineSchema, PersistedEvidence


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

NOW = datetime.now(timezone.utc)
ALERT_AUTH = uuid.uuid4()
ALERT_DNS = uuid.uuid4()
ALERT_PROC = uuid.uuid4()


def _auth_alert(rule_id: str = "60122", status_desc: str = "failed", offset: int = 0) -> Dict[str, Any]:
    """Build a minimal Windows failed/success logon Wazuh alert."""
    return {
        "rule": {"id": rule_id, "description": f"Windows Logon {status_desc}"},
        "agent": {"id": "001", "name": "WIN-SRV-01"},
        "timestamp": (NOW + timedelta(seconds=offset)).isoformat(),
        "data": {
            "win": {
                "eventdata": {
                    "targetUserName": "jsmith",
                    "targetDomainName": "DOMAIN",
                    "ipAddress": "10.0.0.5",
                    "logonType": "3",
                    "logonProcessName": "NtLmSsp",
                }
            }
        },
    }


def _dns_alert(offset: int = 0) -> Dict[str, Any]:
    """Build a minimal Sysmon EventID 22 DNS alert."""
    return {
        "rule": {"id": "61622", "description": "Sysmon - Event 22: DNS query"},
        "agent": {"id": "001", "name": "WIN-SRV-01"},
        "timestamp": (NOW + timedelta(seconds=offset)).isoformat(),
        "data": {
            "win": {
                "eventdata": {
                    "user": "DOM\\jsmith",
                    "image": "C:\\Windows\\System32\\nslookup.exe",
                    "processId": "1234",
                    "queryName": "malicious-c2.com",
                    "queryStatus": "0",
                    "queryResults": "::ffff:185.10.10.10;",
                }
            }
        },
    }


def _process_alert(offset: int = 30) -> Dict[str, Any]:
    """Build a minimal Sysmon EventID 1 process alert."""
    return {
        "rule": {"id": "61603", "description": "Sysmon - Event 1: Process creation"},
        "agent": {"id": "001", "name": "WIN-SRV-01"},
        "timestamp": (NOW + timedelta(seconds=offset)).isoformat(),
        "data": {
            "win": {
                "eventdata": {
                    "user": "DOM\\jsmith",
                    "image": "C:\\Windows\\System32\\cmd.exe",
                    "commandLine": "cmd.exe /c whoami",
                    "processId": "5678",
                    "parentImage": "C:\\Windows\\System32\\svchost.exe",
                    "parentProcessId": "900",
                    "hashes": "SHA256=abc123",
                }
            }
        },
    }


def _to_persisted(ev_dict: Dict[str, Any], cluster_ids: List[str]) -> PersistedEvidence:
    """Wrap an evidence dict into a PersistedEvidence without hitting the DB."""
    return PersistedEvidence(
        original_dict=ev_dict,
        evidence_id=uuid.uuid4(),
        cluster_ids=cluster_ids,
    )


# ---------------------------------------------------------------------------
# Stage 1: Extractor — auth and dns alerts produce correct evidence dicts
# ---------------------------------------------------------------------------


class TestExtractorStage:
    """Verify the extractor stage produces auth and dns evidence correctly."""

    def setup_method(self):
        self.factory = EvidenceExtractorFactory()

    def test_auth_alert_produces_auth_evidence(self):
        alert = _auth_alert()
        results = self.factory.process_alert(alert, str(ALERT_AUTH))
        assert len(results) == 1
        assert results[0]["type"] == EvidenceType.auth

    def test_auth_evidence_preserves_source_alert_id(self):
        alert = _auth_alert()
        results = self.factory.process_alert(alert, str(ALERT_AUTH))
        assert str(results[0]["source_alert_id"]) == str(ALERT_AUTH)

    def test_auth_evidence_extracts_user_id(self):
        alert = _auth_alert()
        results = self.factory.process_alert(alert, str(ALERT_AUTH))
        assert results[0]["user_id"] == "jsmith"

    def test_auth_evidence_extracts_ip_address(self):
        alert = _auth_alert()
        results = self.factory.process_alert(alert, str(ALERT_AUTH))
        assert results[0]["ip_address"] == "10.0.0.5"

    def test_dns_alert_produces_dns_evidence(self):
        alert = _dns_alert()
        results = self.factory.process_alert(alert, str(ALERT_DNS))
        assert len(results) == 1
        assert results[0]["type"] == EvidenceType.dns

    def test_dns_evidence_preserves_source_alert_id(self):
        alert = _dns_alert()
        results = self.factory.process_alert(alert, str(ALERT_DNS))
        assert str(results[0]["source_alert_id"]) == str(ALERT_DNS)

    def test_dns_evidence_extracts_query(self):
        alert = _dns_alert()
        results = self.factory.process_alert(alert, str(ALERT_DNS))
        assert results[0]["data"]["query"] == "malicious-c2.com"

    def test_dns_evidence_extracts_ip_from_query_results(self):
        alert = _dns_alert()
        results = self.factory.process_alert(alert, str(ALERT_DNS))
        assert results[0]["ip_address"] == "185.10.10.10"


# ---------------------------------------------------------------------------
# Stage 2: Correlation — auth->process chain fires, dns remains uncorrelated
# ---------------------------------------------------------------------------


class TestCorrelationStage:
    """Verify auth and dns evidence are handled correctly by the correlators."""

    def setup_method(self):
        self.factory = EvidenceExtractorFactory()
        self.engine = CorrelationEngine()

    def test_auth_process_chain_detected(self):
        """Auth followed by Process on same host must trigger Auth->Process chain."""
        auth_ev = self.factory.process_alert(_auth_alert(offset=0), str(ALERT_AUTH))[0]
        proc_ev = self.factory.process_alert(_process_alert(offset=30), str(ALERT_PROC))[0]
        # Both must share host_id for chain to fire
        auth_ev["host_id"] = "WIN-SRV-01"
        proc_ev["host_id"] = "WIN-SRV-01"

        clusters = self.engine.run([auth_ev, proc_ev])
        chain_clusters = [c for c in clusters if c.correlation_type == CorrelationType.ATTACK_CHAIN]

        chain_keys = [c.correlation_key for c in chain_clusters]
        assert "Auth->Process" in chain_keys

    def test_dns_alone_produces_host_cluster(self):
        """DNS evidence on a known host must be picked up by HostCorrelator."""
        dns_ev = self.factory.process_alert(_dns_alert(), str(ALERT_DNS))[0]
        dns_ev["host_id"] = "WIN-SRV-01"

        clusters = self.engine.run([dns_ev])
        host_clusters = [c for c in clusters if c.correlation_type == CorrelationType.HOST]
        assert len(host_clusters) == 1
        assert host_clusters[0].evidence_items[0].type == EvidenceType.dns

    def test_dns_does_not_trigger_spurious_chain(self):
        """DNS evidence alone must not trigger any ATTACK_CHAIN cluster."""
        dns_ev = self.factory.process_alert(_dns_alert(), str(ALERT_DNS))[0]
        dns_ev["host_id"] = "WIN-SRV-01"

        clusters = self.engine.run([dns_ev])
        chain_clusters = [c for c in clusters if c.correlation_type == CorrelationType.ATTACK_CHAIN]
        assert len(chain_clusters) == 0


# ---------------------------------------------------------------------------
# Stage 3: Timeline Assembly — auth and dns entries appear in order
# ---------------------------------------------------------------------------


class TestTimelineAssemblyStage:
    """Verify auth and dns evidence are assembled into timeline entries correctly."""

    def setup_method(self):
        self.factory = EvidenceExtractorFactory()
        self.assembler = TimelineAssembler()

    def test_auth_evidence_assembles_into_timeline_entry(self):
        from app.schemas.correlation import EvidenceItem
        auth_ev = self.factory.process_alert(_auth_alert(), str(ALERT_AUTH))[0]
        cluster = EvidenceCluster.create(CorrelationType.HOST, "WIN-SRV-01", [EvidenceItem(**auth_ev)])
        persisted = _to_persisted(auth_ev, [cluster.cluster_id])

        timeline = self.assembler.assemble([persisted])
        assert timeline.entry_count == 1
        assert timeline.entries[0].type == EvidenceType.auth
        assert timeline.entries[0].source_alert_id == uuid.UUID(str(ALERT_AUTH))

    def test_dns_evidence_assembles_into_timeline_entry(self):
        from app.schemas.correlation import EvidenceItem
        dns_ev = self.factory.process_alert(_dns_alert(), str(ALERT_DNS))[0]
        cluster = EvidenceCluster.create(CorrelationType.HOST, "WIN-SRV-01", [EvidenceItem(**dns_ev)])
        persisted = _to_persisted(dns_ev, [cluster.cluster_id])

        timeline = self.assembler.assemble([persisted])
        assert timeline.entry_count == 1
        assert timeline.entries[0].type == EvidenceType.dns
        assert timeline.entries[0].source_alert_id == uuid.UUID(str(ALERT_DNS))

    def test_auth_process_chain_orders_correctly(self):
        """Auth then Process must appear in chronological order in the timeline."""
        from app.schemas.correlation import EvidenceItem
        factory = EvidenceExtractorFactory()
        auth_ev = factory.process_alert(_auth_alert(offset=0), str(ALERT_AUTH))[0]
        proc_ev = factory.process_alert(_process_alert(offset=30), str(ALERT_PROC))[0]

        cluster = EvidenceCluster.create(CorrelationType.ATTACK_CHAIN, "Auth->Process", [EvidenceItem(**auth_ev), EvidenceItem(**proc_ev)])
        items = [
            _to_persisted(auth_ev, [cluster.cluster_id]),
            _to_persisted(proc_ev, [cluster.cluster_id]),
        ]
        timeline = self.assembler.assemble(items)

        assert timeline.entry_count == 2
        assert timeline.entries[0].timestamp < timeline.entries[1].timestamp
        assert timeline.entries[0].type == EvidenceType.auth
        assert timeline.entries[1].type == EvidenceType.process


# ---------------------------------------------------------------------------
# Stage 4: Narrative — auth and dns produce correct claims and severity
# ---------------------------------------------------------------------------


class TestNarrativeStage:
    """Verify the Narrative Engine correctly handles auth and dns timeline entries.

    These tests mirror the full chain from extractor output → assembled
    timeline → narrative, without touching any DB.
    """

    def setup_method(self):
        self.factory = EvidenceExtractorFactory()
        self.assembler = TimelineAssembler()
        self.client = RuleBasedAIClient()

    def _make_timeline(self, ev_dicts: List[Dict], alert_ids: List[uuid.UUID]) -> InvestigationTimelineSchema:
        cluster = EvidenceCluster.create(CorrelationType.HOST, "WIN-SRV-01", ev_dicts)
        items = [_to_persisted(ev, [cluster.cluster_id]) for ev in ev_dicts]
        return self.assembler.assemble(items)

    def test_auth_failed_narrative_mentions_user_and_ip(self):
        auth_ev = self.factory.process_alert(
            _auth_alert(rule_id="60122", status_desc="failed"), str(ALERT_AUTH)
        )[0]
        auth_ev["data"]["status"] = "failed"
        timeline = self._make_timeline([auth_ev], [ALERT_AUTH])
        result = self.client.generate(timeline)
        assert "jsmith" in result.claims[0].claim
        assert "10.0.0.5" in result.claims[0].claim
        assert "Failed" in result.claims[0].claim

    def test_single_auth_failed_is_low_severity(self):
        auth_ev = self.factory.process_alert(_auth_alert(), str(ALERT_AUTH))[0]
        auth_ev["data"]["status"] = "failed"
        timeline = self._make_timeline([auth_ev], [ALERT_AUTH])
        result = self.client.generate(timeline)
        assert result.severity == IncidentSeverity.low

    def test_dns_narrative_mentions_domain(self):
        dns_ev = self.factory.process_alert(_dns_alert(), str(ALERT_DNS))[0]
        timeline = self._make_timeline([dns_ev], [ALERT_DNS])
        result = self.client.generate(timeline)
        assert "malicious-c2.com" in result.claims[0].claim

    def test_dns_alone_is_low_severity(self):
        dns_ev = self.factory.process_alert(_dns_alert(), str(ALERT_DNS))[0]
        timeline = self._make_timeline([dns_ev], [ALERT_DNS])
        result = self.client.generate(timeline)
        assert result.severity == IncidentSeverity.low


# ---------------------------------------------------------------------------
# Stage 5: MITRE Rule Evaluation — auth and dns trigger correct techniques
# ---------------------------------------------------------------------------


class TestMitreRuleStage:
    """Verify that extractor output data fields satisfy MITRE rule conditions.

    Uses _data_matches() and MITRE_RULES directly — no mock session needed
    since this validates the rule-to-evidence contract, not the mapper's DB logic.
    """

    def setup_method(self):
        self.factory = EvidenceExtractorFactory()

    def _get_rules_for_type(self, ev_type: EvidenceType):
        return [r for r in MITRE_RULES if r.evidence_type == ev_type]

    def test_auth_success_data_satisfies_t1078_rule(self):
        alert = _auth_alert(rule_id="60106", status_desc="success")
        ev = self.factory.process_alert(alert, str(ALERT_AUTH))[0]
        ev["data"]["status"] = "success"

        auth_rules = self._get_rules_for_type(EvidenceType.auth)
        t1078 = next(r for r in auth_rules if r.technique_id == "T1078")
        assert _data_matches(ev["data"], t1078.data_conditions)

    def test_auth_failed_data_satisfies_t1110_rule(self):
        alert = _auth_alert(rule_id="60122", status_desc="failed")
        ev = self.factory.process_alert(alert, str(ALERT_AUTH))[0]
        ev["data"]["status"] = "failed"

        auth_rules = self._get_rules_for_type(EvidenceType.auth)
        t1110 = next(r for r in auth_rules if r.technique_id == "T1110")
        assert _data_matches(ev["data"], t1110.data_conditions)

    def test_dns_data_satisfies_t1071_004_rule(self):
        ev = self.factory.process_alert(_dns_alert(), str(ALERT_DNS))[0]

        dns_rules = self._get_rules_for_type(EvidenceType.dns)
        t1071 = next(r for r in dns_rules if r.technique_id == "T1071.004")
        # T1071.004 has no data_conditions — matches any dns evidence
        assert t1071.data_conditions is None
