import os
import json
from typing import List, Dict, Any
from collections import defaultdict
from app.schemas.correlation import EvidenceCluster, CorrelationType
from app.models.evidence import EvidenceType
from .base import BaseCorrelator

class AttackChainCorrelator(BaseCorrelator):
    """
    Detects specific evidence sequences indicating an attack chain.
    Loads configurable sequences from chain_rules.json.
    """
    
    def __init__(self, rules_path: str = None):
        if not rules_path:
            rules_path = os.path.join(os.path.dirname(__file__), "chain_rules.json")
        with open(rules_path, "r") as f:
            self.rules = json.load(f)

    def correlate(self, evidence_list: List[Dict[str, Any]]) -> List[EvidenceCluster]:
        by_host = defaultdict(list)
        for ev in evidence_list:
            if ev.get("host_id"):
                by_host[ev["host_id"]].append(ev)
                
        clusters = []
        for host_id, evs in by_host.items():
            evs_sorted = sorted(evs, key=lambda x: x["timestamp"])
            
            # Simple bounded lookahead window for small clusters
            n = len(evs_sorted)
            for i in range(n):
                ev1 = evs_sorted[i]
                for j in range(i+1, min(i+5, n)):  # Look ahead up to 4 events
                    ev2 = evs_sorted[j]
                    
                    chain_detected = False
                    chain_name = ""
                    
                    for rule in self.rules:
                        stages = rule.get("stages", [])
                        if len(stages) == 2:
                            # Evaluate 2-stage rules
                            if ev1["type"] == EvidenceType(stages[0]) and ev2["type"] == EvidenceType(stages[1]):
                                chain_detected = True
                                chain_name = rule["name"]
                                break
                                
                    if chain_detected:
                        clusters.append(
                            EvidenceCluster.create(
                                CorrelationType.ATTACK_CHAIN, 
                                chain_name, 
                                [ev1, ev2]
                            )
                        )
                        
        return clusters
