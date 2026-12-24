import math


def _id_set(ids, label):
    if not isinstance(ids, list) or any(not isinstance(cid, str) or not cid.strip() for cid in ids):
        raise ValueError(f"{label} must be an explicit list of IDs")
    if len(ids) != len(set(ids)):
        raise ValueError(f"{label} contains duplicate IDs; duplicates must not be scored twice")
    return set(ids)


def _check_episode(episode):
    for key in ("episode_id",):
        if not isinstance(episode.get(key), str) or not episode[key].strip():
            raise ValueError(f"missing a valid {key}")
    criteria = episode["rubric"]["criteria"]
    _id_set([row.get("criterion_id") for row in criteria], "Rubric ID")
    weights = {}
    for row in criteria:
        weight = row.get("weight")
        if type(weight) not in (int, float) or not math.isfinite(weight):
            raise ValueError("rubric weights must be finite numbers; booleans or strings are not accepted")
        weights[row["criterion_id"]] = weight
    turns = episode["turns"]
    if not isinstance(turns, list) or len(turns) < 2:
        raise ValueError("a full multi-turn episode requires at least two turns")
    _id_set([turn.get("turn_id") for turn in turns], "Turn ID")
    for turn in turns:
        active = _id_set(turn.get("active_criterion_ids"), "active ID")
        if not active <= set(weights):
            raise ValueError("active contains unknown rubric IDs")
    return weights


def _aligned_turns(episode, record, label):
    if not isinstance(record, dict) or record.get("episode_id") != episode["episode_id"]:
        raise ValueError(f"{label}: episode ID does not match the dataset")
    rows = record.get("turns")
    if not isinstance(rows, list) or [row.get("turn_id") for row in rows] != [
            turn["turn_id"] for turn in episode["turns"]]:
        raise ValueError(f"{label} must cover all turn IDs in the original order; "
                         "no missing, duplicate or reordered items")
    return rows