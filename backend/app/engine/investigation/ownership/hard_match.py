from __future__ import annotations

import json
import os
from typing import List, Dict, Any

from sqlalchemy.orm import Session

from app.models.attack_story import AttackStory, StoryEvidence
from app.models.evidence import Evidence
from app.engine.investigation.ownership.types import CandidateStory
from app.schemas.correlation import EvidenceCluster


class HardMatchEvaluator:
    """
    ADR-012 Stage 2

    Evaluates Hard Match rules for candidate investigations:
    - HM-01: IOC Match (hash or ip_address match)
    - HM-02: Attack Chain Match (next sequential stage on same host)
    - HM-03: Direct Process Lineage (parent process matches candidate process)
    """

    def __init__(self, rules_path: str | None = None):
        if not rules_path:
            rules_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                "investigation",
                "correlation",
                "chain_rules.json",
            )
        # Handle cases where path calculation above might be off (e.g. nested dirs)
        if not os.path.exists(rules_path):
            # Fallback path finding relative to this file
            rules_path = os.path.join(
                os.path.dirname(__file__),
                "..",
                "correlation",
                "chain_rules.json",
            )
            rules_path = os.path.abspath(rules_path)

        with open(rules_path, "r") as f:
            self.rules = json.load(f)

    def evaluate(
        self,
        candidates: List[AttackStory],
        incoming: EvidenceCluster,
        session: Session,
    ) -> List[CandidateStory]:
        """
        Evaluates candidate stories. Only candidates that satisfy at least
        one Hard Match rule are returned, mapped to CandidateStory.
        """
        results: List[CandidateStory] = []

        for story in candidates:
            # Query all evidence currently mapped to the candidate story
            story_evidence = (
                session.query(Evidence)
                .join(StoryEvidence, Evidence.id == StoryEvidence.evidence_id)
                .filter(StoryEvidence.story_id == story.id)
                .order_by(StoryEvidence.sequence_order.asc())
                .all()
            )

            fired_rules: List[str] = []

            # HM-01: IOC Match
            fired_rules.extend(self._evaluate_hm01(incoming, story_evidence))

            # HM-02: Attack Chain Match
            fired_rules.extend(self._evaluate_hm02(incoming, story_evidence))

            # HM-03: Direct Process Lineage
            fired_rules.extend(self._evaluate_hm03(incoming, story_evidence))

            if fired_rules:
                results.append(
                    CandidateStory(
                        story=story,
                        hard_match_rules=fired_rules,
                    )
                )

        return results

    def _evaluate_hm01(
        self,
        incoming: EvidenceCluster,
        story_evidence: List[Evidence],
    ) -> List[str]:
        fired = set()
        for item in incoming.evidence_items:
            if item.hash:
                for e in story_evidence:
                    if e.hash == item.hash:
                        fired.add("HM-01:hash")
            if item.ip_address:
                for e in story_evidence:
                    if e.ip_address == item.ip_address:
                        fired.add("HM-01:ip")
        return sorted(list(fired))

    def _evaluate_hm02(
        self,
        incoming: EvidenceCluster,
        story_evidence: List[Evidence],
    ) -> List[str]:
        if not story_evidence:
            return []

        # Most recent evidence is the last element because of sequence_order sorting
        most_recent = story_evidence[-1]
        most_recent_type_val = (
            most_recent.type.value if hasattr(most_recent.type, "value") else str(most_recent.type)
        )

        for item in incoming.evidence_items:
            # Must share the same host_id
            if not item.host_id or item.host_id != most_recent.host_id:
                continue

            incoming_type_val = (
                item.type.value if hasattr(item.type, "value") else str(item.type)
            )

            for rule in self.rules:
                stages = rule.get("stages", [])
                for i in range(len(stages) - 1):
                    if stages[i] == most_recent_type_val and stages[i + 1] == incoming_type_val:
                        return ["HM-02"]
        return []

    def _evaluate_hm03(
        self,
        incoming: EvidenceCluster,
        story_evidence: List[Evidence],
    ) -> List[str]:
        for item in incoming.evidence_items:
            incoming_type_val = (
                item.type.value if hasattr(item.type, "value") else str(item.type)
            )
            if incoming_type_val != "process":
                continue

            parent_process = item.data.get("parent_process") if item.data else None
            if not parent_process:
                continue

            for e in story_evidence:
                e_type_val = (
                    e.type.value if hasattr(e.type, "value") else str(e.type)
                )
                if e_type_val == "process" and e.data:
                    image = e.data.get("image")
                    cmd_line = e.data.get("command_line")
                    if parent_process == image or parent_process == cmd_line:
                        return ["HM-03"]
        return []
