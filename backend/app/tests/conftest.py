import pytest
import uuid
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from app.models.stubs import Alert
from app.models.evidence import Evidence, EvidenceType
from app.schemas.timeline import InvestigationTimelineSchema, TimelineEntrySchema

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

@pytest.fixture
def db_session():
    """Provide a real SQLAlchemy session, rolled back after each test.
    
    If TEST_DATABASE_URL is not set, this fixture calls pytest.skip()
    to gracefully skip the integration test.
    """
    db_url = os.getenv("TEST_DATABASE_URL")
    if not db_url:
        pytest.skip("TEST_DATABASE_URL environment variable is not defined. Skipping integration test.")
    
    engine = create_engine(db_url)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()

@pytest.fixture

def make_timeline_schema():
    def _make(
        entries_config: List[Dict[str, Any]],
        db_session: Optional[Session] = None
    ) -> InvestigationTimelineSchema:
        """Shared fixture to build a valid InvestigationTimelineSchema.
        
        If db_session is provided, it also creates and persists the corresponding
        Alert and Evidence ORM models to the database directly, avoiding 
        upstream EvidenceCluster or EvidencePersister construction.
        """
        entries = []
        now = datetime.now(timezone.utc)
        
        for idx, cfg in enumerate(entries_config):
            # Parse configuration
            ev_type = cfg.get("type", EvidenceType.process)
            data = cfg.get("data", {})
            host_id = cfg.get("host_id", "host-1")
            user_id = cfg.get("user_id", "user-1")
            ip_address = cfg.get("ip_address", None)
            process_name = cfg.get("process_name", None)
            file_path = cfg.get("file_path", None)
            hash_val = cfg.get("hash", None)
            timestamp = cfg.get("timestamp", now)
            
            # Setup IDs
            evidence_id = cfg.get("evidence_id") or uuid.uuid4()
            source_alert_id = cfg.get("source_alert_id") or uuid.uuid4()
            cluster_ids = cfg.get("cluster_ids") or ["cluster-1"]
            
            if db_session:
                # Ensure parent Alert exists
                alert = db_session.get(Alert, source_alert_id)
                if not alert:
                    alert = Alert(id=source_alert_id, raw_data={})
                    db_session.add(alert)
                    db_session.flush()
                
                # Persist Evidence directly
                evidence = Evidence(
                    id=evidence_id,
                    source_alert_id=source_alert_id,
                    type=ev_type,
                    timestamp=timestamp,
                    host_id=host_id,
                    user_id=user_id,
                    process_name=process_name,
                    ip_address=ip_address,
                    file_path=file_path,
                    hash=hash_val,
                    data=data
                )
                db_session.add(evidence)
                db_session.flush()
                
            entry = TimelineEntrySchema(
                sequence_order=idx + 1,
                evidence_id=evidence_id,
                source_alert_id=source_alert_id,
                timestamp=timestamp,
                type=ev_type,
                host_id=host_id,
                user_id=user_id,
                cluster_ids=cluster_ids,
                ip_address=ip_address,
                process_name=process_name,
                file_path=file_path,
                hash=hash_val,
                data=data
            )
            entries.append(entry)
            
        return InvestigationTimelineSchema(entry_count=len(entries), entries=entries)
        
    return _make
