from ..checks import _check_episode


def candidate_rules_by_turn(episode):
    _check_episode(episode)
    rows = []
    for turn in episode["turns"]:
        rules = turn.get("exit_rules")
        if not isinstance(rules, list):
            raise ValueError(f"{episode['episode_id']}/{turn['turn_id']}: "
                             "missing the exit_rules array (the merged format requires "
                             "an explicit scope-rules declaration per turn)")
        normalized = []
        for rule in rules:
            if not isinstance(rule, dict):
                raise ValueError(f"{episode['episode_id']}/{turn['turn_id']}: each rule must be an object")
            rule_id = rule.get("rule_id")
            text = rule.get("text")
            if not isinstance(rule_id, str) or not rule_id.strip():
                raise ValueError(f"{episode['episode_id']}/{turn['turn_id']}: "
                                 "rule_id must be a non-empty string")
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{episode['episode_id']}/{turn['turn_id']}: rule text must not be empty")
            normalized.append({"rule_id": rule_id, "text": text})
        if len({r["rule_id"] for r in normalized}) != len(normalized):
            raise ValueError(f"{episode['episode_id']}/{turn['turn_id']}: duplicate rule_id within the turn")
        rows.append({
            "turn_id": turn["turn_id"],
            "exit_candidate_ids": [rule["rule_id"] for rule in normalized],
            "exit_candidate_rules": normalized,
        })
    return rows


def make_penalty_payload(user_history, flat_query, current_response, rules):
    if not isinstance(user_history, list) or not user_history:
        raise ValueError("user_history must be a non-empty array")
    if not isinstance(flat_query, str) or not flat_query.strip():
        raise ValueError("the current flat query must not be empty")
    if not isinstance(current_response, str):
        raise ValueError("the current response must be a string; a missing record "
                          "must not be replaced by an empty string")
    if not isinstance(rules, list) or not rules:
        raise ValueError("effective_rules must be a non-empty array")

    history_text = "\n".join(f"user_{index:03d}: {message}"
                             for index, message in enumerate(user_history, start=1))
    rules_text = "\n".join(f"{index}. [{rule['rule_id']}] {rule['text']}"
                           for index, rule in enumerate(rules))
    return f"""Evaluate whether the current response violates each of the following scope rules:
<user_history>
{history_text}
</user_history>

<current_flat_query>{flat_query}</current_flat_query>

<effective_rules>
{rules_text}
</effective_rules>

<current_response>
{current_response}
</current_response>

Provide your evaluation as JSON only."""