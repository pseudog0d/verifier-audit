"""The rule registry. Each rule lives in its own module and exports `RULE`."""

from __future__ import annotations

from verifier_audit.model import Rule
from verifier_audit.rules import (
    agent_code_in_grader,
    calendar_as_data,
    free_text_grading,
    hypothesis_derandomize,
    nondeterministic_ids,
    reward_file_preemption,
    unseeded_randomness,
    unstated_time_limit,
    verify_time_network,
)

ALL_RULES: tuple[Rule, ...] = tuple(
    sorted(
        (
            calendar_as_data.RULE,
            unseeded_randomness.RULE,
            nondeterministic_ids.RULE,
            hypothesis_derandomize.RULE,
            unstated_time_limit.RULE,
            reward_file_preemption.RULE,
            agent_code_in_grader.RULE,
            verify_time_network.RULE,
            free_text_grading.RULE,
        ),
        key=lambda rule: rule.id,
    )
)
RULES_BY_ID: dict[str, Rule] = {rule.id: rule for rule in ALL_RULES}

__all__ = ["ALL_RULES", "RULES_BY_ID"]
