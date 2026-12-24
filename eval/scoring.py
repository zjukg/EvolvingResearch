import math

from .checks import (
    _aligned_turns,
    _check_episode,
    _id_set,
)


AGGREGATION_RULE = "episode-applicable-component-mean-then-scenario-mean"
SCORING_RULE = "q-preserved-u-added-p-count-non-delivery-zero"


def _clamp01(value):
    return max(0.0, min(1.0, value))


def score_turn(episode, turn_index, content_statuses, exit_violations, exit_candidate_ids,
               non_delivery=None):
    weights = _check_episode(episode)
    turns = episode["turns"]
    if type(turn_index) is not int or not 0 <= turn_index < len(turns):
        raise ValueError("turn_index must be a valid zero-based turn index")
    turn = turns[turn_index]
    active_ids = list(turn["active_criterion_ids"])
    active = set(active_ids)
    previous = set(turns[turn_index - 1]["active_criterion_ids"]) if turn_index else None

    candidate_ids = list(exit_candidate_ids)
    if not isinstance(content_statuses, dict) or not isinstance(exit_violations, dict):
        raise ValueError("content judgments and exit violations must be dicts and cannot be missing")
    required = {cid for cid in active if weights[cid] != 0}
    if not required <= set(content_statuses) <= active:
        raise ValueError("content judgments miss items or include IDs outside the current active set")
    if any(value not in ("MET", "UNMET") for value in content_statuses.values()):
        raise ValueError("content judgments must be MET/UNMET; failed or REVIEW items must not enter scoring")
    if any(not isinstance(cid, str) or not cid.strip() for cid in candidate_ids):
        raise ValueError("exit candidates must be explicit string IDs")
    if len(candidate_ids) != len(set(candidate_ids)):
        raise ValueError("exit candidates contain duplicate IDs; duplicates must not be counted twice")
    if set(exit_violations) != set(candidate_ids):
        raise ValueError("exit violations must map exactly onto all candidates of this turn")
    if any(type(value) is not bool for value in exit_violations.values()):
        raise ValueError("exit violations must be True/False; missing values, 0/1 or MET/UNMET are not accepted")
    if candidate_ids:
        if type(non_delivery) is not bool:
            raise ValueError("applicable P requires an explicit Boolean non_delivery judgment")
    elif non_delivery is not None:
        raise ValueError("non_delivery must be absent or null when P is not applicable")

    met = {cid for cid, value in content_statuses.items() if value == "MET"}

    if turn_index == 0:
        q_scope_ids = active_ids
    else:
        q_scope_ids = [cid for cid in active_ids if cid in previous]
    q_positive_weight = math.fsum(max(0.0, float(weights[cid])) for cid in q_scope_ids)
    q_numerator = math.fsum(float(weights[cid]) for cid in q_scope_ids if cid in met)
    q = _clamp01(q_numerator / q_positive_weight) if q_positive_weight > 0 else None

    if turn_index == 0:
        u_added_ids = []
    else:
        u_added_ids = [cid for cid in active_ids if cid not in previous]
    u_positive_weight = math.fsum(max(0.0, float(weights[cid])) for cid in u_added_ids)
    u_numerator = math.fsum(float(weights[cid]) for cid in u_added_ids if cid in met)
    u = _clamp01(u_numerator / u_positive_weight) if u_positive_weight > 0 else None

    if candidate_ids:
        violation_count = sum(1 for cid in candidate_ids if exit_violations[cid])
        p = 0.0 if non_delivery else (len(candidate_ids) - violation_count) / len(candidate_ids)
    else:
        violation_count = None
        p = None

    return {
        "episode_id": episode["episode_id"],
        "turn_id": turn["turn_id"],
        "q_scope_criterion_ids": q_scope_ids,
        "q_positive_weight": q_positive_weight,
        "q_numerator": q_numerator,
        "Q": q,
        "u_added_criterion_ids": u_added_ids,
        "u_positive_weight": u_positive_weight,
        "u_numerator": u_numerator,
        "U": u,
        "exit_candidate_ids": candidate_ids,
        "p_violation_count": violation_count,
        "non_delivery": non_delivery,
        "p_zeroed_for_non_delivery": non_delivery is True,
        "P": p,
    }


def score_episode(episode, judgments):
    _check_episode(episode)
    judgment_turns = _aligned_turns(episode, judgments, "per-turn judgments")

    turn_scores = []
    for index, judgment in enumerate(judgment_turns):
        turn_scores.append(score_turn(
            episode, index,
            judgment.get("content_statuses"),
            judgment.get("exit_violations"),
            judgment.get("exit_candidate_ids"),
            judgment.get("non_delivery"),
        ))

    def metric_mean(name):
        values = [row[name] for row in turn_scores if row[name] is not None]
        return (math.fsum(values) / len(values)) if values else None

    q, u, p = metric_mean("Q"), metric_mean("U"), metric_mean("P")
    return {
        "episode_id": episode["episode_id"],
        "scenario": episode.get("scenario"),
        "turns": turn_scores,
        "turn_count": len(turn_scores),
        "Q": q, "U": u, "P": p,
        "score": episode_line_score((q, u, p)) if q is not None else None,
        "q_turn_count": sum(1 for row in turn_scores if row["Q"] is not None),
        "u_turn_count": sum(1 for row in turn_scores if row["U"] is not None),
        "p_turn_count": sum(1 for row in turn_scores if row["P"] is not None),
        "scoring_rule": SCORING_RULE,
    }


def episode_average(episodes, episode_scores):
    if not isinstance(episodes, list) or not episodes or not isinstance(episode_scores, list):
        raise ValueError("episodes and their scores must be complete non-empty arrays")
    _id_set([episode.get("episode_id") for episode in episodes], "dataset episode IDs")
    expected = {episode["episode_id"] for episode in episodes}
    actual_ids = _id_set([row.get("episode_id") for row in episode_scores], "result episode IDs")
    if actual_ids != expected:
        raise ValueError("episode scores miss items or contain extra rows; the denominator must not change")

    metric_values = {"Q": [], "U": [], "P": []}
    for row in episode_scores:
        if row.get("scoring_rule") != SCORING_RULE:
            raise ValueError("scoring_rule of the results does not match the current mechanism; refuse to mix aggregations")
        for name in metric_values:
            value = row.get(name)
            if value is not None:
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError(f"episode-level {name} must be a finite number or null")
                metric_values[name].append(value)

    def metric_mean(name):
        values = metric_values[name]
        return (math.fsum(values) / len(values)) if values else None

    return {
        "episode_count": len(episodes),
        "Q": metric_mean("Q"), "U": metric_mean("U"), "P": metric_mean("P"),
        "q_episode_count": len(metric_values["Q"]),
        "u_episode_count": len(metric_values["U"]),
        "p_episode_count": len(metric_values["P"]),
        "scoring_rule": SCORING_RULE,
        "aggregation_rule": AGGREGATION_RULE,
    }


def episode_line_score(lines):
    q, u, p = lines
    if q is None:
        raise ValueError("episode-level Q line is missing: Q covers all turns and must never be absent")
    applicable = [value for value in (q, u, p) if value is not None]
    return math.fsum(applicable) / len(applicable)
