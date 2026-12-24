import argparse
import asyncio
import json
import os
import pathlib
import sys
import time

from .inputs import (
    load_dataset,
    load_rollout_responses,
)

from .judge.runner import (
    load_content_prompt,
    load_penalty_prompt,
    run_all_tasks,
)
from .judge.normalization import normalize_judgment
from .judge.tasks import (
    collect_evaluation,
    evaluation_key,
    make_evaluation_tasks,
)
from .reporting import REPORTING_RULE
from .resume_log import prepare_jsonl_append
from .scoring import (
    AGGREGATION_RULE,
    SCORING_RULE,
)


def cmd_inspect(args):
    episodes = load_dataset(args.dataset)
    responses = load_rollout_responses(args.rollout, episodes)
    tasks = make_evaluation_tasks(episodes, responses)

    content_requests = sum(1 for task in tasks if task["kind"] == "content")
    exit_requests = sum(1 for task in tasks if task["kind"] == "exit")
    print(json.dumps({
        "episodes": len(episodes),
        "episodes_with_rollout": len({row["episode_id"] for row in responses}),
        "turns": sum(len(ep["turns"]) for ep in episodes),
        "content_requests": content_requests,
        "content_criteria": sum(len(task["criterion_ids"]) for task in tasks
                                if task["kind"] == "content"),
        "exit_requests": exit_requests,
        "exit_rules": sum(len(task["criterion_ids"]) for task in tasks
                          if task["kind"] == "exit"),
        "actual_tasks": len(tasks),
        "scoring_rule": SCORING_RULE,
    }, ensure_ascii=False, indent=2))
    return 0


def load_prev_run_meta(out_dir):
    try:
        with (pathlib.Path(out_dir) / "run_meta.json").open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def judge_inputs_match(prev_meta, dataset, rollout, judge_model, task_count):
    return prev_meta is not None and (
        prev_meta.get("dataset") == dataset
        and prev_meta.get("rollout") == rollout
        and prev_meta.get("judge_model") == judge_model
        and prev_meta.get("task_count") == task_count
    )


def scoring_rules_match(prev_meta):
    return prev_meta is not None and (
        prev_meta.get("scoring_rule") == SCORING_RULE
        and prev_meta.get("aggregation_rule") == AGGREGATION_RULE
        and prev_meta.get("reporting_rule") == REPORTING_RULE
    )


def task_matches_row(row, task):
    return all(row.get(k) == v for k, v in task.items())


def build_resume_cache(jsonl_path, num_run, task_by_key):
    cache, bad_lines = {}, 0
    if not jsonl_path.exists():
        return cache, bad_lines
    with jsonl_path.open("r", encoding="utf-8") as f:
        for line_number, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                bad_lines += 1
                continue
            run_idx = row.get("run")
            if not isinstance(run_idx, int) or not 0 <= run_idx < num_run:
                continue
            if row.get("result") is None or row.get("input_review_required"):
                continue
            try:
                key = evaluation_key(row)
            except (ValueError, KeyError, TypeError):
                continue
            task = task_by_key.get(key)
            if task is None or not task_matches_row(row, task):
                continue
            try:
                normalized = normalize_judgment(row["result"], row["kind"], row["criterion_ids"])
            except (ValueError, TypeError) as exc:
                raise ValueError(
                    f"invalid cached judgment at {jsonl_path}:{line_number}; "
                    "refusing to reuse it or silently request a replacement. "
                    "P judgments require non_delivery and non_delivery_reason; "
                    "use a new --out directory for judgments from the earlier prompt"
                ) from exc
            cache[(run_idx, key)] = {
                **row,
                "result": normalized,
                "raw_result": row.get("raw_result", row["result"]),
            }
    return cache, bad_lines


def cmd_run(args):
    episodes = load_dataset(args.dataset)
    responses = load_rollout_responses(args.rollout, episodes)

    api_key = args.judge_api_key or os.environ.get("EVAL_API_KEY", "")
    if not api_key:
        print("missing judge API key: --judge-api-key or the EVAL_API_KEY environment variable",
              file=sys.stderr)
        return 2

    tasks = make_evaluation_tasks(episodes, responses)
    content_count = sum(1 for task in tasks if task["kind"] == "content")
    exit_count = len(tasks) - content_count
    print(f"{len(tasks)} tasks (content {content_count} / exit {exit_count}, "
          f"{len(episodes)} episodes)", file=sys.stderr)

    content_prompt = load_content_prompt()
    penalty_prompt = load_penalty_prompt()

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    jsonl_path = out / "judging_results.jsonl"

    started = time.monotonic()

    num_run = max(1, args.num_run)
    task_by_key = {evaluation_key(task): task for task in tasks}

    resume_cache, total_reused = {}, 0
    resume_log_recovery = None
    if args.no_resume:
        print("--no-resume: clearing records, rerunning from scratch", file=sys.stderr)
        jsonl_path.write_text("", encoding="utf-8")
    else:
        prev_meta = load_prev_run_meta(out)
        if judge_inputs_match(prev_meta, args.dataset, args.rollout,
                              args.judge_model, len(tasks)):
            resume_log_recovery = prepare_jsonl_append(jsonl_path)
            if resume_log_recovery is not None:
                print(f"resume log recovery: {json.dumps(resume_log_recovery)}", file=sys.stderr)
            resume_cache, bad_lines = build_resume_cache(jsonl_path, num_run, task_by_key)
            if bad_lines:
                print(f"resume: skipped {bad_lines} bad lines "
                      "(partial JSON left by the previous interrupted run)", file=sys.stderr)
            if not scoring_rules_match(prev_meta):
                print("resume: scoring rules upgraded: judgments remain valid, "
                      "reusing them and re-aggregating only", file=sys.stderr)
            print(f"resume: {len(resume_cache)} existing judgments reusable, "
                  "the rest will call the judge again", file=sys.stderr)
        else:
            reason = ("no previous run_meta" if prev_meta is None
                      else "run_meta judge inputs mismatch "
                           "(dataset/rollout/model/task count changed)")
            print(f"resume: {reason}, clearing records and rerunning from scratch",
                  file=sys.stderr)
            jsonl_path.write_text("", encoding="utf-8")

    # Validate reusable judgments before removing any previous score artifacts.
    # In particular, old P records cannot supply the new non-delivery judgment.
    for stale in ("judgments.json", "scores.json", "scenario_scores.json",
                  "summary.json", "input_review_required.json"):
        (out / stale).unlink(missing_ok=True)

    with (out / "run_meta.json").open("w", encoding="utf-8") as f:
        json.dump({
            "dataset": args.dataset,
            "rollout": args.rollout,
            "judge_model": args.judge_model,
            "judge_base_url": args.judge_base_url,
            "task_count": len(tasks),
            "num_run": args.num_run,
            "scoring_rule": SCORING_RULE,
            "aggregation_rule": AGGREGATION_RULE,
            "reporting_rule": REPORTING_RULE,
            "resumable": True,
            "resumed_cached": len(resume_cache),
            "resume_log_recovery": resume_log_recovery,
        }, f, ensure_ascii=False, indent=2)

    all_runs = []

    for run_idx in range(num_run):
        reusable, missing = [], []
        for pos, task in enumerate(tasks):
            row = resume_cache.get((run_idx, evaluation_key(task)))
            if row is None:
                missing.append((pos, task))
            else:
                reusable.append((pos, row))
        total_reused += len(reusable)
        if num_run > 1:
            print(f"--- Run {run_idx + 1}/{num_run} --- "
                  f"reused {len(reusable)} / new {len(missing)}", file=sys.stderr)

        completed_count = 0
        missing_tasks = [task for _, task in missing]

        def on_result(row, _run=run_idx, _total=len(missing_tasks)):
            nonlocal completed_count
            completed_count += 1
            if completed_count % 20 == 0 or completed_count == _total:
                print(f"  {completed_count}/{_total} done", file=sys.stderr)
            with jsonl_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({**row, "run": _run}, ensure_ascii=False) + "\n")

        if missing_tasks:
            new_results = asyncio.run(run_all_tasks(
                missing_tasks,
                base_url=args.judge_base_url,
                api_key=api_key,
                model=args.judge_model,
                content_prompt=content_prompt,
                penalty_prompt=penalty_prompt,
                max_attempts=args.max_attempts,
                max_concurrency=args.workers,
                thinking=args.thinking,
                reasoning_effort=args.reasoning_effort,
                on_result=on_result,
            ))
        else:
            new_results = []
            print("  all tasks hit the cache, no new calls in this run", file=sys.stderr)

        merged = [None] * len(tasks)
        for pos, row in reusable:
            merged[pos] = row
        for (pos, _), row in zip(missing, new_results):
            merged[pos] = row
        if any(row is None for row in merged):
            raise RuntimeError("run results merged with gaps, internal error")
        all_runs.append(merged)

    elapsed = time.monotonic() - started
    print(f"judge finished: {num_run} runs x {len(tasks)} results "
          f"(reused {total_reused} / new {num_run * len(tasks) - total_reused}), "
          f"{elapsed:.0f}s elapsed", file=sys.stderr)

    if num_run > 1:
        from .judge.vote import merge_runs_by_vote
        results = merge_runs_by_vote(all_runs)
    else:
        results = all_runs[0]

    failures = [r for r in results if r.get("result") is None and not r.get("input_review_required")]
    held = [r for r in results if r.get("input_review_required")]

    if held:
        with (out / "input_review_required.json").open("w", encoding="utf-8") as f:
            json.dump(held, f, ensure_ascii=False, indent=2)

    summary = {
        "task_count": len(tasks),
        "completed": len(results),
        "technical_failures": len(failures),
        "input_review_required": len(held),
        "input_review_criteria": sum(len(r.get("input_review_criterion_ids", [])) for r in held),
        "elapsed_seconds": round(elapsed, 1),
        "reused_judgments": total_reused,
        "new_judgments": num_run * len(tasks) - total_reused,
        "scores_complete": False,
        "scoring_rule": SCORING_RULE,
        "aggregation_rule": AGGREGATION_RULE,
        "reporting_rule": REPORTING_RULE,
    }

    if failures or held:
        with (out / "summary.json").open("w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        print(f"{len(failures)} technical failures and {len(held)} inputs pending review; "
              "records kept, no complete scores emitted.", file=sys.stderr)
        return 2

    try:
        result = collect_evaluation(episodes, responses, results)
    except (ValueError, KeyError, TypeError) as e:
        summary["aggregation_error"] = str(e)
        with (out / "summary.json").open("w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        print(f"score aggregation failed: {e}", file=sys.stderr)
        return 2

    with (out / "judgments.json").open("w", encoding="utf-8") as f:
        json.dump({"episodes": result["judgments"]}, f, ensure_ascii=False, indent=2)

    with (out / "scores.json").open("w", encoding="utf-8") as f:
        json.dump({"episodes": result["episodes"], "summary": result["summary"]},
                  f, ensure_ascii=False, indent=2)

    with (out / "scenario_scores.json").open("w", encoding="utf-8") as f:
        json.dump({
            "scoring_rule": result["summary"]["scoring_rule"],
            "aggregation_rule": result["summary"]["aggregation_rule"],
            "reporting_rule": result["summary"]["reporting_rule"],
            "scenarios": result["summary"]["scenarios"],
        }, f, ensure_ascii=False, indent=2)

    summary["scores_complete"] = True
    with (out / "summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    return 0


def main():
    parser = argparse.ArgumentParser(description="Eval multi-turn scoring CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("inspect", "run"):
        p = sub.add_parser(name)
        p.add_argument("--dataset", required=True, type=str,
                       help="dataset JSON path")
        p.add_argument("--rollout", required=True, type=str,
                       help="rollout JSON file path (single-file episode array)")
        if name == "run":
            p.add_argument("--judge-model", required=True, type=str,
                           help="judge model name")
            p.add_argument("--judge-base-url", required=True, type=str,
                           help="judge API base URL")
            p.add_argument("--judge-api-key", default="", type=str,
                           help="judge API key (defaults to the EVAL_API_KEY environment variable)")
            p.add_argument("--out", required=True, type=str,
                           help="output directory")
            p.add_argument("--max-attempts", default=6, type=int,
                           help="maximum attempts per request (including the first)")
            p.add_argument("--workers", default=20, type=int,
                           help="maximum concurrency")
            p.add_argument("--num-run", default=5, type=int,
                           help="independent scoring passes; multiple passes vote by majority (default 5)")
            p.add_argument("--thinking", default=False, type=lambda x: x.lower() == "true",
                           help="enable judge thinking mode with true (default false)")
            p.add_argument("--reasoning-effort", default="max", type=str,
                           help="judge reasoning effort: low/medium/high/max (default max)")
            p.add_argument("--no-resume", action="store_true",
                           help="disable resume: clear existing judgment records and call "
                                "the judge for everything (by default resuming reuses "
                                "persisted successful judgments when the config matches)")

    args = parser.parse_args()

    if args.command == "inspect":
        return cmd_inspect(args)
    elif args.command == "run":
        return cmd_run(args)


if __name__ == "__main__":
    sys.exit(main())
