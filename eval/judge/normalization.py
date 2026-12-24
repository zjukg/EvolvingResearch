from .content_judge import validate_content
from .penalty_judge import validate_penalty


def normalize_judgment(result, kind, criterion_ids):
    """Return the existing validators' values without changing scoring policy.

    The input is retained separately as raw_result by callers. This function
    does not deduplicate, fill missing criteria, or change semantic judgments.
    """
    if kind == "content":
        return validate_content(result).model_dump()
    if kind == "exit":
        return validate_penalty(result, criterion_ids)
    raise ValueError(f"unknown judgment kind: {kind}")
