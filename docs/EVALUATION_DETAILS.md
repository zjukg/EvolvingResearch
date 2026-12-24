# EvolvingResearch Benchmark Evaluation Details

[Back to README](../README.md)

This guide describes how agents interact with the dataset and how their reports are judged and scored, then explains how to run the evaluation and read the results. See the [README](../README.md) for the benchmark's motivation and four scenarios, and [Quick start](../README.md#quick-start) for installation and the basic scoring command.

## Data format and interaction protocol

Each entry in `evolvingresearch_eval.json` represents a multi-turn research task (an episode) and lists its user queries and corresponding evaluation annotations in turn order. The main fields are:

| Field | Meaning |
| --- | --- |
| `episode_id` | Identifier for one research task (episode) |
| `scenario` | Scenario: `deepening`, `requirement_withdrawal`, `direction_switch`, or `mixed` |
| `rubric.criteria` | Content criteria for this task, each with `criterion_id`, `weight`, and `requirement` |
| `turns[].turn_id` | Turn identifier, starting at `turn_001` for the initial query; `turns` is in conversation order |
| `turns[].user_message` | The query sent to the agent: the initial task at the first turn, followed by user updates at subsequent turns |
| `turns[].flat_query` | A complete, self-contained description of the current task, reflecting requirements still in effect at this turn, provided to the judge |
| `turns[].active_criterion_ids` | IDs of content criteria applicable to this turn, referencing `rubric.criteria` |
| `turns[].exit_rules` | All scope-exit rules in effect at this turn, each with `rule_id` and `text`, or `[]` if none apply |

Each task is evaluated in a separate conversation. At each turn, send the agent only the corresponding `user_message` from the dataset. Wait for its report before sending the next query. The agent retains its complete execution history, including prior user queries, reports, recorded research steps, tool calls, and tool outputs. At each turn, it must produce a complete, self-contained report covering all research requirements currently in effect.

<a id="scoring"></a>

## Judging and scoring

Each report is evaluated on its own against the annotations for that turn. The judge produces item-level decisions; the scoring code uses these decisions to compute Q, U, and P and aggregate the applicable scores.

### Judge decisions and voting

The content judge receives the current task description (`flat_query`), the current report, and the applicable criteria. Its `MET`/`UNMET` judgments are shared by Q and U.

When scope-exit rules apply, the same judge conducts a separate evaluation for P. It checks the current report against each rule and determines whether the response is non-substantive. The flat query defines the current task, while user queries up to the current turn help clarify references and context. A report violates an exit rule if it continues all or part of the work excluded by that rule. Merely mentioning an earlier topic does not constitute a violation. When the user lifts a constraint, the report violates the corresponding rule only if it still treats that constraint as mandatory.

By default, content and applicable scope evaluations are each run independently five times. Scores are calculated from the majority verdict for each individual check. See the [content judge prompt](../eval/judge/content_prompt.md) and [P judge prompt](../eval/judge/penalty_prompt.md) for details.

### Turn-level scores

Let $\mathcal{R}_t$ be the criteria applicable at turn $t$. Q's evaluation scope is $\mathcal{Q}_1=\mathcal{R}_1$ initially and $\mathcal{Q}_t=\mathcal{R}_t\cap\mathcal{R}_{t-1}$ thereafter. U uses $\mathcal{U}_t=\mathcal{R}_t\setminus\mathcal{R}_{t-1}$ from the second turn onward, including restored criteria; it is N/A at the first turn.

For criterion $r_i$, let $w_i$ be its weight and $m_{t,i}=1$ for `MET` or 0 for `UNMET`. The formula below gives $Q_t$; $U_t$ uses the same formula with $\mathcal{U}_t$ in place of $\mathcal{Q}_t$:

$$
Q_t=\operatorname{clip}_{[0,1]}
\left(\frac{\sum_{r_i\in\mathcal{Q}_t}w_i m_{t,i}}
{\sum_{r_i\in\mathcal{Q}_t:\,w_i>0}w_i}\right).
$$

For negative-weight criteria, `MET` indicates that the specified error occurred and subtracts credit. Scores are clipped to 0–1; if the denominator is zero, the component is N/A (`null`).

P is the proportion of applicable scope-exit rules that the report does not violate. All rules carry equal weight. P is N/A when no rules apply. If a response provides no substantive answer or other requested deliverable, P is set to zero whenever applicable. Q and U are scored as usual. See the [P judge prompt](../eval/judge/penalty_prompt.md#response-level-non-delivery-check) for the definition of a non-substantive response.

### Episode, scenario, and overall scores

For each episode, average Q, U, and P separately across their applicable turns, excluding N/A but retaining zero scores. The episode score $Z_e$ is the equally weighted mean of the resulting $\bar{Q}_e$, $\bar{U}_e$, and $\bar{P}_e$ values that apply to its scenario:

| Scenario | Applicable components | Episode score $Z_e$ |
| --- | --- | --- |
| Deepening (D) | Q, U | $(\bar{Q}_e+\bar{U}_e)/2$ |
| Requirement withdrawal (W) | Q, P | $(\bar{Q}_e+\bar{P}_e)/2$ |
| Direction switching (S) | Q, U, P | $(\bar{Q}_e+\bar{U}_e+\bar{P}_e)/3$ |
| Mixed (M) | Q, U, P | $(\bar{Q}_e+\bar{U}_e+\bar{P}_e)/3$ |

**Scenario and Overall.** A scenario score is the equally weighted mean of its episode scores. Overall is the equally weighted mean of the four scenario scores:

$$
\mathrm{Overall}=\frac{\mathrm{Score}_D+\mathrm{Score}_W+\mathrm{Score}_S+\mathrm{Score}_M}{4}.
$$

### Benchmark-level Q/U/P

Within each scenario, take the equally weighted mean of each applicable component across episodes to obtain $Q_D$, $U_D$, and so on. Each scenario contributes $1/4$ to Overall, split equally between two components in D/W or among three in S/M. Benchmark-level Q, U, and P therefore use relative scenario weights of 3 for D/W and 2 for S/M, independent of episode and turn counts.

$$
Q=\frac{3Q_D+3Q_W+2Q_S+2Q_M}{10},\qquad
U=\frac{3U_D+2U_S+2U_M}{7},\qquad
P=\frac{3P_W+2P_S+2P_M}{7}.
$$

With these weights, the overall score can also be written as:

$$
\mathrm{Overall}=\frac{10Q+7U+7P}{24}.
$$

See [scoring.py](../eval/scoring.py) and [reporting.py](../eval/reporting.py) for the implementation, and [Evaluation outputs](#evaluation-outputs) for output files and completion status.

## Running the evaluation

<a id="model-response-format"></a>

### Response files for scoring

Before running the scoring script, organize the evaluated agent's outputs into one response JSON file per model. Record the complete user-facing answer for each episode and turn. Internal reasoning, tool calls, and tool outputs are not required in this scoring input. The example below uses episode `single_002`; the text in each `response` is a placeholder:

```json
[
  {
    "episode_id": "single_002",
    "turns": [
      {"turn_id": "turn_001", "response": "Complete answer for the first turn"},
      {"turn_id": "turn_002", "response": "Complete answer for the second turn"}
    ]
  }
]
```

The response file must match all episodes and turns in the dataset being evaluated. Episode and turn IDs must match exactly, with no missing, duplicate, or extra IDs, and the turn order within each episode must match the dataset. Each `response` must be a string. An actual empty answer may be recorded as `""`; do not use an empty string for an answer that has not yet been collected.

A full EvolvingResearch evaluation covers all 150 research tasks across the four scenarios, for a total of 543 turns.

### Input checks and judge tasks

Run the following command from the project root to check input alignment and count the content and scope evaluations. This step does not call a model API.

```bash
python -m eval.cli inspect \
  --dataset dataset/evolvingresearch_eval.json \
  --rollout /path/to/model_responses.json
```

Each turn requires one content evaluation and, when scope-exit rules apply, one scope evaluation. Their inputs and scoring roles are described under [Judging and scoring](#judging-and-scoring).

<a id="judge-service-and-parameters"></a>

### Judge configuration

Use the command in [Quick start](../README.md#quick-start) with the settings below. The [script](../eval/judge/runner.py) uses an OpenAI-compatible Chat Completions API with `temperature=0` and an output limit of 128,000 tokens (`max_tokens=128000`). Provide your API key through `EVAL_API_KEY` or `--judge-api-key`.

| Parameter | Default / requirement | Meaning |
| --- | --- | --- |
| `--judge-model` | Required; no default | Model ID used for judging |
| `--judge-base-url` | Required; no default | API base URL |
| `--num-run` | 5 | Independent judging passes per content or scope evaluation |
| `--workers` | 20 | Maximum number of concurrent judging tasks |
| `--max-attempts` | 6 | Maximum attempts per judgment, including the first attempt |
| `--thinking` | `false` | Enable thinking with `--thinking true` |
| `--reasoning-effort` | `max` | Reasoning effort passed to the API |
| `--no-resume` | Off | Discard existing judgments and rerun all judging tasks |

Rerun the same command to resume interrupted evaluations. When changing evaluation settings, use a new output directory, or discard existing judgments and start again with `--no-resume`.

<a id="results-and-reproducibility"></a>

## Evaluation outputs

Evaluation outputs are saved to the directory specified by `--out`. Check that `scores_complete` in `summary.json` is `true` before using the scores. Scores are reported on a 0–1 scale.

| File | Purpose |
| --- | --- |
| `scores.json` | Turn- and episode-level Q/U/P, episode scores (`episodes[].score`), benchmark-level Q/U/P (`summary.Q/U/P`), Overall (`summary.total`), and scenario results (`summary.scenarios`) |
| `scenario_scores.json` | Scenario scores and coverage counts |
| `summary.json` | Run status, failures, reuse counts, and elapsed time |
| `judgments.json` | Final content and scope judgments. When scope-exit rules apply, the file also records whether the judge found the response non-substantive and why. |
| `judging_results.jsonl` | Judgment and retry records for resuming runs and review |
| `run_meta.json` | A subset of run configuration and input information |

<a id="settings-for-the-reported-experiment"></a>

## Leaderboard Evaluation Settings

| Setting | Configuration |
| --- | --- |
| Evaluation scope | All 150 research tasks across four scenarios (543 turns) |
| Agent framework | A shared ReAct harness with identical system prompts and execution limits |
| Tools | Web search (Serper), web fetching (Jina Reader), and Python execution. The model powering each agent also extracts and summarizes information from each retrieved page. |
| **Multi-turn interaction** | Each subsequent user query is appended to the agent’s complete execution history, including prior user queries, reports, recorded research steps, tool calls, and tool outputs. The agent must produce a complete, self-contained report at every turn. |
| Model configuration | Each model’s highest supported reasoning setting and a context limit of 1M tokens |
| Judge | DeepSeek-V4-Pro-0813 with temperature set to 0 and thinking disabled |
| Judgment aggregation | Five independent judgments per content or scope evaluation, with item-level majority voting before scoring |
