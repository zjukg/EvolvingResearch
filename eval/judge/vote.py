from typing import Any
from typing import Dict
from typing import List

from .penalty_judge import validate_penalty


def merge_runs_by_vote(all_runs: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    n = len(all_runs)
    threshold = (n + 1) // 2

    merged = []
    for task_idx in range(len(all_runs[0])):
        run_results = [all_runs[r][task_idx] for r in range(n)]
        base = dict(run_results[0])

        if all(r.get("result") is None for r in run_results):
            base["result"] = None
            merged.append(base)
            continue

        held = next((r for r in run_results if r.get("input_review_required")), None)
        if held:
            base["input_review_required"] = True
            base["input_review_criterion_ids"] = held.get("input_review_criterion_ids", [])
            base["input_review_candidate_indices"] = held.get("input_review_candidate_indices", [])
            base["result"] = held.get("result")
            merged.append(base)
            continue

        if base["kind"] == "content":
            idx_rows: Dict[Any, List[Any]] = {}
            for r in run_results:
                for item in (r.get("result") or {}).get("criteria_evaluations", []):
                    idx_rows.setdefault(item["criterion_idx"], []).append(item)
            voted = []
            for idx, rows in sorted(idx_rows.items()):
                met = sum(1 for item in rows
                          if str(item.get("criterion_status", "UNMET")).strip().upper() == "MET")
                status = "MET" if met >= threshold else "UNMET"
                source = next((item for item in rows
                               if item.get("criterion_status") == status
                               and str(item.get("explanation", "")).strip()), None)
                voted.append({
                    "criterion_idx": idx,
                    "criterion_status": status,
                    "explanation": (source or rows[0]).get("explanation",
                                                          f"Voted: {met}/{len(rows)} {status}"),
                })
            base["result"] = {"criteria_evaluations": voted} if voted else None
            merged.append(base)
            continue

        penalty_results = [validate_penalty(r["result"], base["criterion_ids"])
                           for r in run_results if r.get("result") is not None]
        non_delivery_count = sum(1 for result in penalty_results if result["non_delivery"])
        non_delivery = non_delivery_count >= threshold
        non_delivery_source = next((result for result in penalty_results
                                    if result["non_delivery"] == non_delivery), None)
        non_delivery_reason = (
            f"Non-delivery votes: {non_delivery_count}/{n}; threshold: {threshold}. "
            + (non_delivery_source["non_delivery_reason"] if non_delivery_source
               else "The configured voting threshold was not reached.")
        )

        rule_rows: Dict[str, List[Dict[str, Any]]] = {}
        for result in penalty_results:
            for item in result["results"]:
                rule_rows.setdefault(item["rule_id"], []).append(item)
        voted = []
        for rule_id, rows in rule_rows.items():
            true_count = sum(1 for item in rows if item.get("violation"))
            if true_count >= threshold:
                source = next((item for item in rows if item.get("violation")
                               and any(str(q).strip()
                                       for q in item.get("response_evidence", []))), rows[0])
                voted.append({"rule_id": rule_id, "violation": True,
                              "reason": source.get("reason", ""),
                              "response_evidence": source.get("response_evidence", [])})
            else:
                source = next((item for item in rows if not item.get("violation")), rows[0])
                voted.append({"rule_id": rule_id, "violation": False,
                              "reason": source.get("reason", ""),
                              "response_evidence": []})
        base["result"] = {"non_delivery": non_delivery,
                          "non_delivery_reason": non_delivery_reason,
                          "results": voted} if voted else None
        merged.append(base)
    return merged
