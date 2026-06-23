import pytest
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.api.services.investigation_service import create_investigation
from app.models.investigation_audit import InvestigationOwnershipAssignment
from app.engine.investigation.ownership.types import OwnershipDecision

@pytest.fixture
def mock_db_session():
    session = MagicMock()
    return session

@pytest.fixture
def raw_alert():
    return {"rule": {"id": "1002", "level": 12}, "agent": {"id": "001"}}

def test_create_investigation_empty_cluster(mock_db_session, raw_alert):
    with patch('app.api.services.investigation_service.EvidenceExtractorFactory') as mock_factory, \
         patch('app.api.services.investigation_service.CorrelationEngine') as mock_correlator:
        
        mock_factory_instance = mock_factory.return_value
        mock_factory_instance.process_alert.return_value = []
        
        mock_correlator_instance = mock_correlator.return_value
        mock_correlator_instance.run.return_value = []
        
        with pytest.raises(ValueError, match="No correlation clusters could be created"):
            create_investigation(raw_alert, mock_db_session)
            
        mock_db_session.rollback.assert_called_once()
        mock_db_session.commit.assert_not_called()

def test_create_investigation_new_investigation_path(mock_db_session, raw_alert):
    with patch('app.api.services.investigation_service.EvidenceExtractorFactory') as mock_factory, \
         patch('app.api.services.investigation_service.CorrelationEngine') as mock_correlator, \
         patch('app.api.services.investigation_service.OwnershipEngine') as mock_ownership, \
         patch('app.api.services.investigation_service.TimelineEngine') as mock_timeline, \
         patch('app.api.services.investigation_service.NarrativeEngine') as mock_narrative, \
         patch('app.api.services.investigation_service.MitreMapper') as mock_mitre:
        
        # Mocks
        mock_cluster = MagicMock()
        mock_correlator.return_value.run.return_value = [mock_cluster]
        
        mock_decision = OwnershipDecision(
            cluster=mock_cluster,
            outcome="new_investigation",
            candidate_story_ids=[],
            hard_match_rules_fired=[],
            winning_score=0.0,
            winning_story_id=None,
            rejection_reason=None
        )
        mock_ownership.return_value.determine_ownership.return_value = mock_decision
        mock_ownership.return_value.correlation_window_hours = 24
        
        mock_timeline_instance = mock_timeline.return_value
        mock_timeline_result = MagicMock()
        
        # Setup entries for audit log check
        mock_entry = MagicMock()
        mock_entry.evidence_id = uuid4()
        mock_timeline_result.entries = [mock_entry]
        mock_timeline_instance.build.return_value = mock_timeline_result
        
        mock_narrative_instance = mock_narrative.return_value
        mock_story = MagicMock()
        story_id = uuid4()
        mock_story.id = story_id
        mock_narrative_instance.build.return_value = mock_story
        
        mock_mitre_instance = mock_mitre.return_value
        
        # Call
        result = create_investigation(raw_alert, mock_db_session)
        
        # Asserts
        assert result == story_id
        
        mock_timeline_instance.build.assert_called_once_with([mock_cluster], mock_db_session)
        mock_narrative_instance.build.assert_called_once_with(mock_timeline_result, mock_db_session)
        mock_mitre_instance.map_story.assert_called_once_with(mock_story)
        
        mock_narrative_instance.regenerate_story.assert_not_called()
        mock_timeline_instance.rebuild_story_timeline.assert_not_called()
        
        # Check audit rows
        add_calls = mock_db_session.add.mock_calls
        assignment_added = False
        for call in add_calls:
            name, args, kwargs = call
            if args and isinstance(args[0], InvestigationOwnershipAssignment):
                assignment = args[0]
                assert assignment.evidence_id == mock_entry.evidence_id
                assert assignment.story_id == story_id
                assert assignment.assignment_outcome == "new_investigation"
                assignment_added = True
        
        assert assignment_added
        mock_db_session.commit.assert_called_once()

def test_create_investigation_appended_path(mock_db_session, raw_alert):
    with patch('app.api.services.investigation_service.EvidenceExtractorFactory') as mock_factory, \
         patch('app.api.services.investigation_service.CorrelationEngine') as mock_correlator, \
         patch('app.api.services.investigation_service.OwnershipEngine') as mock_ownership, \
         patch('app.api.services.investigation_service.TimelineEngine') as mock_timeline, \
         patch('app.api.services.investigation_service.NarrativeEngine') as mock_narrative, \
         patch('app.api.services.investigation_service.MitreMapper') as mock_mitre:
        
        # Mocks
        mock_cluster = MagicMock()
        mock_correlator.return_value.run.return_value = [mock_cluster]
        
        story_id = uuid4()
        mock_decision = OwnershipDecision(
            cluster=mock_cluster,
            outcome="appended",
            candidate_story_ids=[story_id],
            hard_match_rules_fired=["same_host"],
            winning_score=100.0,
            winning_story_id=story_id,
            rejection_reason=None
        )
        mock_ownership.return_value.determine_ownership.return_value = mock_decision
        mock_ownership.return_value.correlation_window_hours = 24
        
        mock_timeline_instance = mock_timeline.return_value
        mock_evidence = MagicMock()
        mock_evidence.evidence_id = uuid4()
        
        mock_timeline_instance._persister.persist.return_value = [mock_evidence]
        mock_timeline_result = MagicMock()
        mock_timeline_instance.rebuild_story_timeline.return_value = mock_timeline_result
        
        mock_narrative_instance = mock_narrative.return_value
        mock_story = MagicMock()
        mock_story.id = story_id
        mock_narrative_instance.regenerate_story.return_value = mock_story
        
        mock_mitre_instance = mock_mitre.return_value
        
        # Call
        result = create_investigation(raw_alert, mock_db_session)
        
        # Asserts
        assert result == story_id
        
        mock_timeline_instance._persister.persist.assert_called_once_with([mock_cluster], mock_db_session)
        mock_timeline_instance.rebuild_story_timeline.assert_called_once_with(story_id, [mock_evidence], mock_db_session)
        mock_narrative_instance.regenerate_story.assert_called_once_with(story_id, mock_timeline_result, mock_db_session)
        mock_mitre_instance.refresh_mappings.assert_called_once_with(story_id, mock_db_session)
        
        mock_timeline_instance.build.assert_not_called()
        mock_narrative_instance.build.assert_not_called()
        mock_mitre_instance.map_story.assert_not_called()
        
        # Check audit rows
        add_calls = mock_db_session.add.mock_calls
        assignment_added = False
        for call in add_calls:
            name, args, kwargs = call
            if args and isinstance(args[0], InvestigationOwnershipAssignment):
                assignment = args[0]
                assert assignment.evidence_id == mock_evidence.evidence_id
                assert assignment.story_id == story_id
                assert assignment.assignment_outcome == "appended"
                assignment_added = True
        
        assert assignment_added
        mock_db_session.commit.assert_called_once()

def test_create_investigation_rollback_on_error(mock_db_session, raw_alert):
    with patch('app.api.services.investigation_service.EvidenceExtractorFactory') as mock_factory:
        
        mock_factory_instance = mock_factory.return_value
        mock_factory_instance.process_alert.side_effect = Exception("Downstream failure")
        
        with pytest.raises(Exception, match="Downstream failure"):
            create_investigation(raw_alert, mock_db_session)
            
        mock_db_session.rollback.assert_called_once()
        mock_db_session.commit.assert_not_called()
