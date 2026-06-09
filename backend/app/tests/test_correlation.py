import pytest
from datetime import datetime, timedelta, timezone
from app.models.evidence import EvidenceType
from app.engine.investigation.correlator import CorrelationEngine
from app.schemas.correlation import CorrelationType

@pytest.fixture
def sample_evidence():
    now = datetime.now(timezone.utc)
    
    return [
        {
            "id": "ev-1",
            "type": EvidenceType.process,
            "timestamp": now,
            "host_id": "host-a",
            "user_id": "jsmith",
            "ip_address": None,
            "hash": "badhash123",
            "data": {}
        },
        {
            "id": "ev-2",
            "type": EvidenceType.network,
            "timestamp": now + timedelta(minutes=1),
            "host_id": "host-a",
            "user_id": "jsmith",
            "ip_address": "8.8.8.8",
            "hash": None,
            "data": {}
        },
        {
            "id": "ev-3",
            "type": EvidenceType.file,
            "timestamp": now + timedelta(minutes=2),
            "host_id": "host-b",
            "user_id": "jsmith",
            "ip_address": None,
            "hash": "badhash123",
            "data": {}
        },
        {
            "id": "ev-4",
            "type": EvidenceType.process,
            "timestamp": now + timedelta(minutes=3),
            "host_id": "host-b",
            "user_id": "root",
            "ip_address": None,
            "hash": None,
            "data": {}
        }
    ]

def test_correlation_engine_host(sample_evidence):
    engine = CorrelationEngine()
    clusters = engine.run(sample_evidence)
    
    host_clusters = [c for c in clusters if c.correlation_type == CorrelationType.HOST]
    # host-a and host-b should each have 1 cluster (all items within 10 mins)
    assert len(host_clusters) == 2
    for hc in host_clusters:
        if hc.correlation_key == "host-a":
            assert len(hc.evidence_items) == 2
        elif hc.correlation_key == "host-b":
            assert len(hc.evidence_items) == 2

def test_correlation_engine_user(sample_evidence):
    engine = CorrelationEngine()
    clusters = engine.run(sample_evidence)
    
    user_clusters = [c for c in clusters if c.correlation_type == CorrelationType.USER]
    assert len(user_clusters) == 2 # jsmith and root
    
    jsmith_cluster = next(c for c in user_clusters if c.correlation_key == "jsmith")
    assert len(jsmith_cluster.evidence_items) == 3 # cross-host

def test_correlation_engine_ioc(sample_evidence):
    engine = CorrelationEngine()
    clusters = engine.run(sample_evidence)
    
    ioc_clusters = [c for c in clusters if c.correlation_type == CorrelationType.IOC]
    # We expect 1 for 8.8.8.8 and 1 for badhash123
    assert len(ioc_clusters) == 2
    
    hash_cluster = next(c for c in ioc_clusters if "HASH:badhash123" in c.correlation_key)
    assert len(hash_cluster.evidence_items) == 2

def test_correlation_engine_chain(sample_evidence):
    engine = CorrelationEngine()
    clusters = engine.run(sample_evidence)
    
    chain_clusters = [c for c in clusters if c.correlation_type == CorrelationType.ATTACK_CHAIN]
    # Process (ev-1) -> Network (ev-2) on host-a
    # File (ev-3) -> Process (ev-4) on host-b
    assert len(chain_clusters) == 2
    keys = [c.correlation_key for c in chain_clusters]
    assert "Process->Network" in keys
    assert "File->Process" in keys
