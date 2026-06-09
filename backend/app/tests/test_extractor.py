import pytest
from app.engine.investigation.extractor import EvidenceExtractorFactory
from app.models.evidence import EvidenceType

@pytest.fixture
def factory():
    return EvidenceExtractorFactory()

def test_process_extractor(factory):
    # Mock Sysmon Event ID 1 alert
    alert = {
        "rule": {"id": "61603", "description": "Sysmon - Event 1: Process creation"},
        "agent": {"id": "001", "name": "WIN-SRV-01"},
        "timestamp": "2026-06-09T14:02:31Z",
        "data": {
            "win": {
                "eventdata": {
                    "user": "NT AUTHORITY\\SYSTEM",
                    "image": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
                    "commandLine": "powershell.exe -ExecutionPolicy Bypass -File C:\\malicious.ps1",
                    "processId": "4512",
                    "parentImage": "C:\\Windows\\explorer.exe",
                    "parentProcessId": "1024",
                    "hashes": "MD5=5A2B,SHA256=9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
                }
            }
        }
    }
    
    evidence_list = factory.process_alert(alert, "12345678-1234-5678-1234-567812345678")
    assert len(evidence_list) == 1
    ev = evidence_list[0]
    
    assert ev["type"] == EvidenceType.process
    assert ev["host_id"] == "001"
    assert ev["user_id"] == "NT AUTHORITY\\SYSTEM"
    assert ev["process_name"] == "powershell.exe"
    assert ev["file_path"] == "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
    assert ev["hash"] == "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
    assert ev["data"]["command_line"] == "powershell.exe -ExecutionPolicy Bypass -File C:\\malicious.ps1"
    assert ev["data"]["parent_process"] == "C:\\Windows\\explorer.exe"

def test_network_extractor(factory):
    # Mock Sysmon Event ID 3 alert
    alert = {
        "rule": {"id": "61605", "description": "Sysmon - Event 3: Network connection"},
        "agent": {"name": "WIN-SRV-01"},
        "timestamp": "2026-06-09T14:05:00Z",
        "data": {
            "win": {
                "eventdata": {
                    "user": "DOM\\jsmith",
                    "image": "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe",
                    "sourceIp": "192.168.1.10",
                    "destinationIp": "185.10.10.10",
                    "sourcePort": "54321",
                    "destinationPort": "443",
                    "protocol": "tcp",
                    "processId": "4512"
                }
            }
        }
    }
    
    evidence_list = factory.process_alert(alert, "12345678-1234-5678-1234-567812345678")
    assert len(evidence_list) == 1
    ev = evidence_list[0]
    
    assert ev["type"] == EvidenceType.network
    assert ev["host_id"] == "WIN-SRV-01"
    assert ev["user_id"] == "DOM\\jsmith"
    assert ev["process_name"] == "powershell.exe"
    assert ev["ip_address"] == "185.10.10.10" # Prefers destination
    assert ev["data"]["source_ip"] == "192.168.1.10"
    assert ev["data"]["destination_port"] == "443"

def test_file_extractor(factory):
    # Mock FIM syscheck alert
    alert = {
        "rule": {"id": "550", "description": "Integrity checksum changed."},
        "agent": {"id": "002"},
        "timestamp": "2026-06-09T14:10:00Z",
        "syscheck": {
            "path": "/etc/shadow",
            "event": "modified",
            "sha256_before": "abc123old",
            "sha256_after": "def456new",
            "uname_after": "root"
        }
    }
    
    evidence_list = factory.process_alert(alert, "12345678-1234-5678-1234-567812345678")
    assert len(evidence_list) == 1
    ev = evidence_list[0]
    
    assert ev["type"] == EvidenceType.file
    assert ev["host_id"] == "002"
    assert ev["user_id"] == "root"
    assert ev["file_path"] == "/etc/shadow"
    assert ev["hash"] == "def456new"
    assert ev["data"]["action"] == "modified"

def test_registry_extractor(factory):
    # Mock Sysmon Event ID 13 alert
    alert = {
        "rule": {"id": "61615", "description": "Sysmon - Event 13: Registry value set"},
        "agent": {"id": "001"},
        "timestamp": "2026-06-09T14:12:00Z",
        "data": {
            "win": {
                "eventdata": {
                    "user": "NT AUTHORITY\\SYSTEM",
                    "image": "C:\\Windows\\regedit.exe",
                    "eventType": "SetValue",
                    "targetObject": "HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\\Malware",
                    "details": "C:\\malware.exe",
                    "processId": "999"
                }
            }
        }
    }
    
    evidence_list = factory.process_alert(alert, "12345678-1234-5678-1234-567812345678")
    assert len(evidence_list) == 1
    ev = evidence_list[0]
    
    assert ev["type"] == EvidenceType.registry
    assert ev["user_id"] == "NT AUTHORITY\\SYSTEM"
    assert ev["process_name"] == "regedit.exe"
    assert ev["file_path"] == "HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\\Malware"
    assert ev["data"]["details"] == "C:\\malware.exe"
    assert ev["data"]["event_type"] == "SetValue"

def test_unknown_alert(factory):
    alert = {"rule": {"id": "999999"}}
    assert len(factory.process_alert(alert, "12345678-1234-5678-1234-567812345678")) == 0

from app.models.evidence import Evidence
import uuid

def test_sqlalchemy_evidence_compatibility(factory):
    alert_id = uuid.uuid4()
    alert = {
        "rule": {"id": "61603", "description": "Sysmon - Event 1: Process creation"},
        "agent": {"id": "001", "name": "WIN-SRV-01"},
        "timestamp": "2026-06-09T14:02:31Z",
        "data": {
            "win": {
                "eventdata": {
                    "user": "NT AUTHORITY\\SYSTEM",
                    "image": "C:\\Windows\\System32\\cmd.exe",
                }
            }
        }
    }
    
    evidence_list = factory.process_alert(alert, str(alert_id))
    evidence_dict = evidence_list[0]
    
    # Verify we can instantiate the SQLAlchemy model directly
    evidence_model = Evidence(**evidence_dict)
    
    assert str(evidence_model.source_alert_id) == str(alert_id)
    assert evidence_model.process_name == "cmd.exe"
    assert evidence_model.type == EvidenceType.process
