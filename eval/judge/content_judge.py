import math
from typing import List
from typing import Literal

from pydantic import BaseModel
from pydantic import Field


class _CriterionEvaluation(BaseModel):
    criterion_idx: int = Field(description="The 0-based index of the criterion being evaluated.")
    explanation: str = Field(description="Brief explanation of whether the criterion is present (MET) or absent (UNMET) in the response.")
    criterion_status: Literal["MET", "UNMET"] = Field(description="Whether the criterion is present (MET) or absent (UNMET) in the response.")


class OneShotOutput(BaseModel):
    criteria_evaluations: List[_CriterionEvaluation] = Field(description="List of evaluations for each criterion.", min_length=1)


CONTENT_GRADER = "PerCriterionOneShotGrader"
CONTENT_SCHEMA = OneShotOutput.model_json_schema()


def make_content_payload(flat_query, current_response, criteria):
    if not isinstance(flat_query, str) or not flat_query.strip():
        raise ValueError("the current flat query must not be empty")
    if not isinstance(current_response, str):
        raise ValueError("the current response must be a string; a missing record "
                         "must not be replaced by an empty string")
    if not isinstance(criteria, list):
        raise ValueError("the current rubric must be an array provided in active order")

    criteria_lines = []
    for index, criterion in enumerate(criteria):
        if not isinstance(criterion, dict) or not isinstance(criterion.get("requirement"), str) \
                or not criterion["requirement"].strip():
            raise ValueError("the rubric requirement text must not be empty")
        weight = criterion.get("weight")
        if type(weight) not in (int, float) or not math.isfinite(weight):
            raise ValueError("rubric weights must be finite numbers")
        weight = float(weight)
        criterion_type = (
            "NEGATIVE (status MET if error IS present, UNMET if error is NOT present)"
            if weight < 0
            else "POSITIVE (status MET if requirement IS present, UNMET if requirement "
            "is NOT present)"
        )
        criteria_lines.append(
            f"{index}. [{criterion_type}] (weight: {weight}) {criterion['requirement']}"
        )

    criteria_text = "\n".join(criteria_lines)
    query_text = f"<query>{flat_query}</query>" if flat_query else ""
    return f"""Evaluate the response against the following criteria:
<criteria>
{criteria_text}
</criteria>

{query_text}

<response>
{current_response}
</response>

Provide your evaluation as JSON only."""


def validate_content(result):
    return OneShotOutput.model_validate(result)


def content_evaluations(result, criterion_ids):
    output = validate_content(result)
    evaluation_map = {item.criterion_idx: item for item in output.criteria_evaluations}
    reports = []
    for index, cid in enumerate(criterion_ids):
        item = evaluation_map.get(index)
        reports.append({
            "criterion_id": cid, "criterion_idx": index,
            "explanation": item.explanation if item else "Evaluation not found in response",
            "criterion_status": item.criterion_status if item else "UNMET",
        })
    return reports