from ..checks import (
    _aligned_turns,
    _check_episode,
    _id_set,
)
from .candidates import (
    candidate_rules_by_turn,
    make_penalty_payload,
)
from .content_judge import (
    content_evaluations,
    make_content_payload,
)
from .penalty_judge import validate_penalty
from ..reporting import build_score_report
from ..scoring import score_episode


def _by_episode(episodes, records, label):
    if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
        raise ValueError(f"{label} must be a complete episode array")
    expected = _id_set([ep.get("episode_id") for ep in episodes], "dataset episode IDs")
    actual = _id_set([row.get("episode_id") for row in records], f"{label} episode IDs")
    if expected != actual:
        raise ValueError(f"{label} misses episodes or contains extra IDs")
    return {row["episode_id"]: row for row in records}


def evaluation_key(row):
    if row["kind"] not in ("content", "exit"):
        raise ValueError("unknown task kind")
    ids = row.get("criterion_ids")
    if not isinstance(ids, list):
        label = "Q" if row["kind"] == "content" else "P"
        raise ValueError(f"per-item {label} records cannot resume one-shot runs; "
                         "use a new --out directory")
    _id_set(ids, "one-shot criterion IDs")
    return row["episode_id"], row["turn_id"], row["kind"], tuple(ids)


def make_evaluation_tasks(episodes, responses):
    if not isinstance(episodes, list) or not episodes:
        raise ValueError("episodes must be a non-empty array")
    responses_by_id = _by_episode(episodes, responses, "responses")
    tasks = []
    for episode in episodes:
        _check_episode(episode)
        eid = episode["episode_id"]
        answer_turns = _aligned_turns(episode, responses_by_id[eid], "responses")
        criteria = {row["criterion_id"]: row for row in episode["rubric"]["criteria"]}
        candidate_turns = candidate_rules_by_turn(episode)

        for index, (turn, answer) in enumerate(zip(episode["turns"], answer_turns)):
            tid = turn["turn_id"]
            for field in ("flat_query", "user_message"):
                if not isinstance(turn.get(field), str) or not turn[field].strip():
                    raise ValueError(f"{eid}/{tid}: missing a complete {field}")
            if not isinstance(answer.get("response"), str):
                raise ValueError(f"{eid}/{tid}: the current response string must be provided explicitly")
            active_ids = list(turn["active_criterion_ids"])
            identity = {"episode_id": eid, "turn_id": tid}
            tasks.append({**identity, "kind": "content", "criterion_ids": active_ids,
                          "payload": make_content_payload(
                              turn["flat_query"], answer["response"],
                              [criteria[cid] for cid in active_ids])})
            candidate = candidate_turns[index]
            rules = candidate["exit_candidate_rules"]
            if rules:
                user_history = [t["user_message"] for t in episode["turns"][:index + 1]]
                tasks.append({
                    **identity, "kind": "exit",
                    "criterion_ids": candidate["exit_candidate_ids"],
                    "payload": make_penalty_payload(
                        user_history, turn["flat_query"], answer["response"], rules)})
    return tasks


def collect_evaluation(episodes, responses, results):
    expected = make_evaluation_tasks(episodes, responses)
    if not isinstance(results, list):
        raise ValueError("results must be an array")
    by_key = {evaluation_key(row): row for row in results}
    if len(by_key) != len(results) or set(by_key) != {evaluation_key(row) for row in expected}:
        raise ValueError("results miss items, contain duplicates or extra entries")

    judgments = [{"episode_id": ep["episode_id"],
                  "turns": [{"turn_id": t["turn_id"], "content_statuses": {},
                             "content_evaluations": [], "exit_violations": {},
                             "exit_candidate_ids": [], "penalty_evaluations": [],
                             "non_delivery": None, "non_delivery_reason": None}
                            for t in ep["turns"]]} for ep in episodes]
    turns_by_key = {(ep["episode_id"], t["turn_id"]): t
                    for ep in judgments for t in ep["turns"]}

    for ep, judgment in zip(episodes, judgments):
        for row, turn in zip(candidate_rules_by_turn(ep), judgment["turns"]):
            turn["exit_candidate_ids"] = list(row["exit_candidate_ids"])

    for task in expected:
        row = by_key[evaluation_key(task)]
        if any(row.get(key) != value for key, value in task.items()):
            raise ValueError("the source episode, task or response behind a result row has changed")
        if row.get("input_review_required"):
            raise ValueError("inputs pending review exist; complete scores cannot be computed")
        result = row.get("result")
        if result is None:
            raise ValueError("technical failures exist; complete scores cannot be computed")
        target = turns_by_key[(task["episode_id"], task["turn_id"])]
        if task["kind"] == "content":
            reports = content_evaluations(result, task["criterion_ids"])
            target["content_evaluations"] = reports
            target["content_statuses"] = {
                report["criterion_id"]: report["criterion_status"] for report in reports}
        else:
            penalty = validate_penalty(result, task["criterion_ids"])
            reports = penalty["results"]
            target["non_delivery"] = penalty["non_delivery"]
            target["non_delivery_reason"] = penalty["non_delivery_reason"]
            target["penalty_evaluations"] = reports
            target["exit_violations"] = {
                report["rule_id"]: report["violation"] for report in reports}

    episode_scores = [score_episode(ep, judgment)
                      for ep, judgment in zip(episodes, judgments)]
    return {"judgments": judgments, "episodes": episode_scores,
            "summary": build_score_report(episodes, episode_scores)}
