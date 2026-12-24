import math

from .scoring import episode_average


REPORTING_RULE = "four-scenario-mean-with-score-aligned-components"


_SCENARIO_COMPONENTS = {
    "deepening": {"Q", "U"},
    "requirement_withdrawal": {"Q", "P"},
    "direction_switch": {"Q", "U", "P"},
    "mixed": {"Q", "U", "P"},
}


_COUNT_FIELDS = ("turn_count", "q_turn_count", "u_turn_count", "p_turn_count")


def _counts(episodes, episode_scores):
    scores_by_id = {row["episode_id"]: row for row in episode_scores}
    counts = {field: 0 for field in _COUNT_FIELDS}
    for episode in episodes:
        row = scores_by_id[episode["episode_id"]]
        for field in _COUNT_FIELDS:
            value = row.get(field)
            if type(value) is not int or value < 0:
                raise ValueError(f"report field {field} must be a non-negative integer")
            counts[field] += value
    return counts


def build_score_report(episodes, episode_scores):
    summary = episode_average(episodes, episode_scores)
    summary.update(_counts(episodes, episode_scores))

    scores_by_id = {row["episode_id"]: row for row in episode_scores}
    by_scenario = {}
    for episode in episodes:
        scenario = episode.get("scenario")
        if not isinstance(scenario, str) or not scenario.strip():
            raise ValueError("scenario must be a non-empty string: scenario scores "
                             "and the total are aggregated per scenario")
        by_scenario.setdefault(scenario, []).append(episode)

    if set(by_scenario) != set(_SCENARIO_COMPONENTS):
        raise ValueError("fixed global Q/U/P requires exactly the four benchmark scenarios: "
                         "deepening, requirement_withdrawal, direction_switch, mixed")

    scenario_blocks = []
    for scenario, group in by_scenario.items():
        group_scores = [scores_by_id[ep["episode_id"]] for ep in group]
        for row in group_scores:
            applicable = {name for name in ("Q", "U", "P") if row.get(name) is not None}
            if applicable != _SCENARIO_COMPONENTS[scenario]:
                raise ValueError(f"{row['episode_id']}: component applicability does not match "
                                 f"the fixed {scenario} pattern")
            if row.get("score") is None:
                raise ValueError(f"{row['episode_id']}: episode score is missing; "
                                 "the scenario denominator must not change")
        block = {"scenario": scenario,
                 **episode_average(group, group_scores),
                 **_counts(group, group_scores)}
        composed = [row["score"] for row in group_scores
                    if row.get("score") is not None]
        if not composed:
            raise ValueError(f"{scenario}: no episode score in this scenario "
                             "(Q line absent throughout); cannot compose a scenario score")
        block["scenario_score"] = math.fsum(composed) / len(composed)
        scenario_blocks.append(block)
    summary["scenarios"] = scenario_blocks

    summary["total"] = math.fsum(block["scenario_score"] for block in scenario_blocks) / 4

    # Fixed benchmark policy: each scenario contributes 1/4. Splitting its
    # share over two or three components gives 3/24 or 2/24 per component.
    blocks = {block["scenario"]: block for block in scenario_blocks}
    d, w = blocks["deepening"], blocks["requirement_withdrawal"]
    c, x = blocks["direction_switch"], blocks["mixed"]
    summary["Q"] = math.fsum((3 * d["Q"], 3 * w["Q"], 2 * c["Q"], 2 * x["Q"])) / 10
    summary["U"] = math.fsum((3 * d["U"], 2 * c["U"], 2 * x["U"])) / 7
    summary["P"] = math.fsum((3 * w["P"], 2 * c["P"], 2 * x["P"])) / 7
    summary["reporting_rule"] = REPORTING_RULE
    return summary
