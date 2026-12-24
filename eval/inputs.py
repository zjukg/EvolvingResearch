import json


def load_dataset(json_path: str) -> list:
    with open(json_path, "r", encoding="utf-8") as f:
        episodes = json.load(f)
    if not isinstance(episodes, list) or not episodes:
        raise ValueError("the dataset must be a non-empty array of episodes")
    return episodes


def load_rollout_responses(rollout_json: str, episodes: list) -> list:
    with open(rollout_json, "r", encoding="utf-8") as f:
        rows = json.load(f)
    if not isinstance(rows, list) or not rows:
        raise ValueError("the rollout file must be a non-empty array of episodes")

    expected = [ep["episode_id"] for ep in episodes]
    by_id = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("each rollout item must be an object (episode_id + turns)")
        eid = row.get("episode_id")
        if not isinstance(eid, str) or not eid.strip():
            raise ValueError("rollout item is missing a non-empty string episode_id")
        if eid in by_id:
            raise ValueError(f"duplicate episode_id in rollout: {eid}")
        turns = row.get("turns")
        if not isinstance(turns, list) or not turns:
            raise ValueError(f"{eid}: missing a non-empty turns array")
        for turn in turns:
            if not isinstance(turn, dict):
                raise ValueError(f"{eid}: each rollout turn must be an object (turn_id + response)")
            tid = turn.get("turn_id")
            if not isinstance(tid, str) or not tid.strip():
                raise ValueError(f"{eid}: missing a non-empty string turn_id")
            if not isinstance(turn.get("response"), str):
                raise ValueError(f"{eid}/{tid}: a response string must be provided explicitly "
                                 "(a missing record must not be replaced by an empty string)")
        by_id[eid] = {
            "episode_id": eid,
            "turns": [{"turn_id": t["turn_id"], "response": t["response"]}
                      for t in turns],
        }

    missing = [eid for eid in expected if eid not in by_id]
    if missing:
        raise ValueError(
            f"rollout misses {len(missing)} dataset episodes: {missing[:3]}...")
    extra = [eid for eid in by_id if eid not in set(expected)]
    if extra:
        raise ValueError(
            f"rollout contains {len(extra)} episodes outside the dataset: {extra[:3]}...")

    return [by_id[eid] for eid in expected]