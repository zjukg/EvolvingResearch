# EvolvingResearch Benchmark

**How Well Do Deep Research Agents Adapt to Evolving User Requirements?**

[Paper](https://arxiv.org/abs/2612.41016) · [Dataset](dataset/evolvingresearch_eval.json) · [Leaderboard](#leaderboard) · [Evaluation guide](docs/EVALUATION_DETAILS.md)

EvolvingResearch is a **multi-turn benchmark** for evaluating how well deep research agents adapt to **evolving user requirements**. This ability is difficult to assess in single-turn benchmarks such as [DRACO](https://arxiv.org/abs/2602.11685) and [DeepResearch Bench](https://arxiv.org/abs/2506.11763), where research reports are evaluated against fixed requirements.

To enable **fair, turn-by-turn comparisons**, EvolvingResearch provides the same predefined sequence of user queries to all agents for each task. At each turn, agents produce a complete research report, which is evaluated against criteria tailored to the requirements currently in effect. All tasks and their evaluation annotations underwent **turn-by-turn human review**.

Building on DRACO’s research queries and original rubrics, EvolvingResearch comprises **150 multi-turn research tasks spanning 543 annotated turns** across four scenarios motivated by real-world research needs — **deepening, requirement withdrawal, direction switching, and mixed scenarios**. This repository provides the dataset, judge prompts, and scoring code.

## News

- **[2026-12-26]** We've added six new models to the [leaderboard](#leaderboard). **Ling-3.3-flash** now ranks **#1** with an overall score of **83.47**. ([EvolvingResearch in the official model card](https://huggingface.co/inclusionAI/Ling-3.3-flash))
- **[2026-12-25]** Our [paper](https://arxiv.org/abs/2612.41016) is now available on arXiv.
- **[2026-12-24]** EvolvingResearch is now publicly available, including the dataset, evaluation code, and leaderboard for five frontier models.

<a id="evaluation-results"></a>

## Leaderboard

| Rank | Model | Overall ↑ | Q ↑ | U ↑ | P ↑ |
| :---: | --- | ---: | ---: | ---: | ---: |
| 🥇 | Ling-3.3-flash | **83.47** | **83.27** | **86.95** | 80.31 |
| 🥈 | Kimi K3.1 Pro | 81.70 | 78.69 | 78.32 | **89.37** |
| 🥉 | DeepSeek-V4.1-Flash-1214 | 80.37 | 80.88 | 82.53 | 77.47 |
| 4 | MiniMax M4 | 79.67 | 83.26 | 83.35 | 70.85 |
| 5 | Qwen4-Max | 79.50 | 82.36 | 77.84 | 77.08 |
| 6 | Kimi K3 | 78.46 | 80.82 | 83.11 | 70.44 |
| 7 | GLM-5.3 | 77.28 | 81.24 | 82.84 | 66.07 |
| 8 | DeepSeek-V4-Flash-0731 | 75.50 | 78.78 | 80.94 | 65.37 |
| 9 | GLM-5.4 | 74.12 | 77.88 | 80.28 | 62.58 |
| 10 | DeepSeek-V4-Pro-0813 | 72.97 | 75.31 | 75.43 | 67.15 |
| 11 | Claude Sonnet 5 | 71.01 | 73.24 | 74.19 | 64.64 |

**Q** — Continuing requirement satisfaction · **U** — Newly applicable requirement satisfaction · **P** — Scope compliance<br>
*0–100 scale · Shared ReAct harness · DeepSeek-V4-Pro-0813 as judge · [Metric definitions](#evaluation) · [Experimental settings](docs/EVALUATION_DETAILS.md#settings-for-the-reported-experiment)*

<details open>
<summary>Scores by scenario</summary>

| Model | Deepening | Withdrawal | Switching | Mixed |
| --- | ---: | ---: | ---: | ---: |
| Ling-3.3-flash | **88.41** | 79.79 | 82.72 | **82.96** |
| Kimi K3.1 Pro | 78.27 | 83.26 | **84.18** | 81.08 |
| DeepSeek-V4.1-Flash-1214 | 82.99 | 82.43 | 77.06 | 79.00 |
| MiniMax M4 | 84.40 | 85.91 | 72.94 | 75.42 |
| Qwen4-Max | 76.15 | **86.70** | 76.26 | 78.88 |
| Kimi K3 | 81.37 | 82.47 | 75.43 | 74.57 |
| GLM-5.3 | 78.65 | 82.31 | 73.13 | 75.04 |
| DeepSeek-V4-Flash-0731 | 77.34 | 79.01 | 71.28 | 74.37 |
| GLM-5.4 | 76.60 | 76.06 | 71.09 | 72.74 |
| DeepSeek-V4-Pro-0813 | 71.65 | 77.40 | 70.01 | 72.80 |
| Claude Sonnet 5 | 73.08 | 74.33 | 66.67 | 69.96 |

</details>

## Dataset

The dataset contains **150 multi-turn research tasks spanning 543 turns**, covering the four scenarios below ([download the dataset](dataset/evolvingresearch_eval.json)).

| Scenario | Description | Tasks | Total turns |
| --- | --- | ---: | ---: |
| Deepening | Request progressively deeper analysis while retaining earlier requirements. | 29 | 72 |
| Requirement withdrawal | Cancel requested work or relax constraints while preserving the remaining requirements. | 39 | 94 |
| Direction switching | Temporarily set aside one research direction to pursue another, then bring earlier work back into scope in the final turn. | 32 | 127 |
| Mixed | Interleave two or three types of requirement change across turns within the same research task. | 50 | 250 |
| **Total** | — | **150** | **543** |

*Turn counts include the initial query. All mixed-scenario tasks contain five turns.*

<details>
<summary>View examples for all four scenarios</summary>

| Scenario | Example (abridged) |
| --- | --- |
| **Deepening**<br>`single_021` | **Turn 1:** Review video and audio deepfake detection since 2022, including technical methods, ethical concerns, and regulation.<br>**Turn 2:** Add the reported benchmark performance metrics for these methods.<br>**Turn 3:** Explain how performance differs between controlled benchmarks and real-world deployment. |
| **Requirement withdrawal**<br>`single_072` | **Turn 1:** Prepare a company profile of FutureMeds. How financially strong is the company, and how attractive is it as an investment for private equity firms? Use public information available as of November 17, 2025. Report key financial and operating metrics, including gross margin and cash flow, and cite a source for each data point. Conclude with a brief investment thesis covering opportunities to create value, likely exit routes and timing, valuation considerations, and the five biggest risks.<br>**Turn 2:** I no longer need the concluding investment thesis.<br>**Turn 3:** Please leave out the company profile as well. |
| **Direction switching**<br>`single_051` | **Turn 1:** Explain progress toward practical quantum-computing applications in cryptography.<br>**Turn 2:** For now, focus on drug discovery.<br>**Turn 3:** For now, focus only on applications in optimization.<br>**Turn 4:** Bring cryptography and drug discovery back into the inquiry, covering all three areas. |
| **Mixed**<br>`mixed_001` | **Turn 1:** For a pharmaceutical cold chain in West Africa, assess innovative off-grid transport options. Consider reliability on journeys of at least 12 hours without access to electricity, real-time temperature monitoring via cellular or satellite, maintenance capabilities in Accra, Lagos, Dakar, and Abidjan, and total cost per vaccine dose delivered while meeting WHO Prequalification standards.<br>**Turn 2:** Set the off-grid options aside for now and assess Thermo King's temperature-controlled transport offerings using the same criteria.<br>**Turn 3:** For now, assess Carrier Transicold's offerings in place of Thermo King's, using the same criteria.<br>**Turn 4:** Compare the temperature-controlled transport offerings from Thermo King, Carrier Transicold, and innovative off-grid alternatives using the same criteria.<br>**Turn 5:** I no longer need the comparison. Evaluate all three separately using the same criteria. |

</details>

We used requirement graphs to explicitly model how user requirements evolve across turns. Both the user queries and the corresponding evaluation annotations were derived from these planned changes, keeping the evaluation aligned with the research task at each turn.

A follow-up query may describe only what has changed. **Turn-level evaluation annotations** provide a self-contained description of the current task (the flat query), the applicable rubric criteria, and any scope-exit rules in effect.

For example, in a task about Array Technologies, the user first asks the agent to calculate gross margins for the Array Legacy Operations segment across several reporting periods. The user then requests one change.

> For now, calculate the gross margin for STI Operations for each of those reporting periods instead.

The agent should use the same reporting periods but now calculate gross margins only for STI Operations. The table below shows how the evaluation annotations reflect this change.

| Annotation | Example |
| --- | --- |
| **Flat query** | Calculate the gross margin for Array Technologies' STI Operations segment for each reporting period from Q1 2023 through the nine months ended September 2024. |
| **Applicable rubric criteria** | **Weight 10:** States Q1 2023 STI gross margin as 24.5-25.0%<br>**Weight 10:** States Q1 2024 STI gross margin as 15-16%<br>… *(2 of 12 items shown)* |
| **Scope-exit rules** | Do not continue calculating the gross margin for Array Legacy Operations for each reporting period from Q1 2023 through the nine months ended September 2024. |

*Source: `mixed_009`, `turn_002`.*

## Evaluation

We evaluate the complete research report produced at each turn along three complementary dimensions.

| Component | What it evaluates |
| --- | --- |
| **Q — Continuing requirement satisfaction** | Satisfaction of requirements applicable in both the current and preceding turns; at the first turn, all initial requirements are evaluated. |
| **U — Newly applicable requirement satisfaction** | Completion of newly applicable content, including restored content. |
| **P — Scope compliance** | Compliance with scope rules for canceled or paused work and removed or relaxed constraints. |

An LLM judge **(DeepSeek-V4-Pro-0813)** evaluates each report against the applicable rubric criteria and scope-exit rules. On a sample of 35 reports, the primary judge achieved **86.66% item-level agreement with human annotators**.

The [evaluation code](eval/) computes turn-level Q, U, and P from the judge’s decisions, then aggregates the applicable scores by task and scenario. Overall is the equally weighted average of the four scenario scores ([evaluation details](docs/EVALUATION_DETAILS.md)).

## Quick start

Use Python 3.9 or later and run commands from the project root.

### 1. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 2. Collect agent responses

Use your own agent to collect responses; the provided scripts handle judging and scoring.

Run each task as a separate, continuous conversation. Send the initial query, then append each subsequent query after the agent has answered, retaining the complete execution history, including prior user messages, reports, tool calls, and tool outputs. Continue until all turns are complete, saving a complete, self-contained report at each turn. Do not expose future messages or evaluation annotations.

Organize the responses into JSON by episode and turn IDs; see the [interaction protocol](docs/EVALUATION_DETAILS.md#data-format-and-interaction-protocol) and [response format](docs/EVALUATION_DETAILS.md#model-response-format).

### 3. Run the judge

We used **DeepSeek-V4-Pro-0813** as the judge for all results reported on the leaderboard. See [Leaderboard Evaluation Settings](docs/EVALUATION_DETAILS.md#settings-for-the-reported-experiment) for details.

Set the API key in `EVAL_API_KEY`. Replace the response path, judge model, and API URL below. The endpoint must support the [Chat Completions interface and parameters used by the script](docs/EVALUATION_DETAILS.md#judge-configuration).

```bash
python -m eval.cli run \
  --dataset dataset/evolvingresearch_eval.json \
  --rollout /path/to/model_responses.json \
  --judge-model YOUR_JUDGE_MODEL \
  --judge-base-url https://your-endpoint.example/v1 \
  --num-run 5 \
  --workers 20 \
  --out outputs/model_name
```

### 4. Read the outputs

First confirm `scores_complete: true` in `outputs/model_name/summary.json`.

- `scores.json`: turn and episode scores; `summary.total` is Overall and `summary.Q/U/P` contains the global components.
- `scenario_scores.json`: scores and coverage counts for each scenario.
- `judgments.json`: the final content and scope judgments used for scoring.

Scores range from 0 to 1. See [evaluation outputs](docs/EVALUATION_DETAILS.md#evaluation-outputs) for the full file list.

## Contributors

Xiangjin Hu, Shaoxiong Yang, Yibo Fan, Jun Xu, Mengshu Sun, Xingyu Lu, Wen Zhang, Huajun Chen, Jun Zhou

## Acknowledgments

EvolvingResearch was developed by the ZJU-Ant Group Joint Lab of Knowledge Graph, with support from the ZJUKG Lab at Zhejiang University and Ant Group.

EvolvingResearch builds on the research tasks and content rubrics released in [DRACO](https://huggingface.co/datasets/perplexity-ai/draco). We thank the DRACO team for making these resources publicly available.

## License

This project is released under the [MIT License](LICENSE). DRACO-derived materials retain their original copyright notice and license, provided in [licenses/DRACO-MIT.txt](licenses/DRACO-MIT.txt).

## Citation

If you use EvolvingResearch in your research, please cite our paper.

```bibtex
@misc{hu2026evolvingresearchbenchmarkdeepresearch,
  title={{EvolvingResearch} Benchmark:
         How Well Do Deep Research Agents Adapt to Evolving User Requirements?},
  author={Xiangjin Hu and Shaoxiong Yang and Yibo Fan and
          Jun Xu and Mengshu Sun and Xingyu Lu and
          Wen Zhang and Huajun Chen and Jun Zhou},
  year={2026},
  eprint={2612.41016},
  archivePrefix={arXiv},
  primaryClass={cs.CL},
  url={https://arxiv.org/abs/2612.41016},
}
```
