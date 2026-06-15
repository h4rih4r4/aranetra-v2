import pytest
from datetime import datetime, timedelta, timezone
from app.models.evidence import EvidenceType
from app.engine.investigation.correlator import CorrelationEngine
from app.schemas.correlation import CorrelationType

@pytest.fixture
def sample_evidence():
    now = datetime.now(timezone.utc)
    
    import uuid
    return [
        {
            "source_alert_id": uuid.uuid4(),
            "type": EvidenceType.process,
            "timestamp": now,
            "host_id": "host-a",
            "user_id": "jsmith",
            "ip_address": None,
            "hash": "badhash123",
            "data": {}
        },
        {
            "source_alert_id": uuid.uuid4(),
            "type": EvidenceType.network,
            "timestamp": now + timedelta(minutes=1),
            "host_id": "host-a",
            "user_id": "jsmith",
            "ip_address": "8.8.8.8",
            "hash": None,
            "data": {}
        },
        {
            "source_alert_id": uuid.uuid4(),
            "type": EvidenceType.file,
            "timestamp": now + timedelta(minutes=2),
            "host_id": "host-b",
            "user_id": "jsmith",
            "ip_address": None,
            "hash": "badhash123",
            "data": {}
        },
        {
            "source_alert_id": uuid.uuid4(),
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

import json
import tempfile
from app.engine.investigation.correlation.chain import AttackChainCorrelator

def test_chain_rules_load_correctly():
    correlator = AttackChainCorrelator()
    assert len(correlator.rules) >= 4
    rule_names = [r.get("name") for r in correlator.rules]
    assert "Process->Network" in rule_names

def test_new_chains_can_be_added(sample_evidence):
    # Create a custom rule file
    custom_rules = [
        {
            "name": "Custom->Chain",
            "stages": ["process", "process"]
        }
    ]
    with tempfile.NamedTemporaryFile("w", delete=False) as f:
        json.dump(custom_rules, f)
        temp_path = f.name
        
    try:
        # We need evidence that matches "process" -> "process"
        ev1 = sample_evidence[0] # process
        ev2 = sample_evidence[3] # process
        ev2["host_id"] = ev1["host_id"] # must be same host
        ev2["timestamp"] = ev1["timestamp"] + timedelta(seconds=1)
        
        from app.schemas.correlation import EvidenceItem
        test_evidence = [EvidenceItem(**ev1), EvidenceItem(**ev2)]
        
        correlator = AttackChainCorrelator(rules_path=temp_path)
        clusters = correlator.correlate(test_evidence)
        assert len(clusters) == 1
        assert clusters[0].correlation_key == "Custom->Chain"
    finally:
        import os
        os.unlink(temp_path)
