from typing import List

from pydantic import BaseModel
from pydantic import Field


class _RuleEvaluation(BaseModel):
    rule_id: str = Field(description="The identifier copied exactly from the input rule.")
    response_evidence: List[str] = Field(description="Exact, contiguous quotations from current_response.")
    reason: str = Field(description="Brief explanation of how the response does or does not breach this rule.")
    violation: bool = Field(description="Whether the current response breaches this rule.")


class ScopeViolationOutput(BaseModel):
    non_delivery_reason: str = Field(description="Brief explanation of the response-level non-delivery judgment.")
    non_delivery: bool = Field(description="Whether the entire response meets the prompt's narrow non-delivery definition.")
    results: List[_RuleEvaluation] = Field(description="List of judgments, exactly one per input rule.")


PENALTY_GRADER = "ScopeRuleViolationGrader"
PENALTY_SCHEMA = ScopeViolationOutput.model_json_schema()


def validate_penalty(result, rule_ids):
    output = ScopeViolationOutput.model_validate(result)
    if not output.non_delivery_reason.strip():
        raise ValueError("non_delivery_reason must not be empty")
    reports = [{
        "rule_id": item.rule_id,
        "violation": item.violation,
        "reason": item.reason,
        "response_evidence": list(item.response_evidence),
    } for item in output.results]

    if len(reports) != len(rule_ids):
        raise ValueError(f"result count {len(reports)} does not match the candidate count {len(rule_ids)}")
    if sorted(report["rule_id"] for report in reports) != sorted(rule_ids):
        raise ValueError("rule_ids in the results do not match the candidates exactly")
    for report in reports:
        if report["violation"] and not any(
                isinstance(q, str) and q.strip() for q in report["response_evidence"]):
            raise ValueError(f"rule {report['rule_id']} judged as violation but missing non-empty evidence quotations")
    return {"non_delivery": output.non_delivery,
            "non_delivery_reason": output.non_delivery_reason,
            "results": reports}
