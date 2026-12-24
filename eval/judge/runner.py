import asyncio
import json
import re
from pathlib import Path
from typing import Any
from typing import Dict
from typing import List
from typing import Optional

import openai

from .content_judge import CONTENT_SCHEMA
from .normalization import normalize_judgment
from .penalty_judge import PENALTY_SCHEMA

_PKG_DIR = Path(__file__).resolve().parent
_PENALTY_PROMPT_PATH = _PKG_DIR / "penalty_prompt.md"
_CONTENT_PROMPT_PATH = _PKG_DIR / "content_prompt.md"


def load_penalty_prompt() -> str:
    return _PENALTY_PROMPT_PATH.read_text(encoding="utf-8").removesuffix("\n")


def load_content_prompt() -> str:
    return _CONTENT_PROMPT_PATH.read_text(encoding="utf-8").removesuffix("\n")


def _build_request_kwargs(
    *,
    response_format: Optional[Dict[str, Any]],
    max_tokens: int = 128000,
    thinking: bool = False,
    reasoning_effort: str = "max",
) -> Dict[str, Any]:
    kwargs: Dict[str, Any] = {
        "max_tokens": max_tokens,
        "temperature": 0,
        "extra_body": {
            "chat_template_kwargs": {
                "thinking": thinking,
                "reasoning_effort": reasoning_effort,
            },
        },
    }
    if response_format is not None:
        kwargs["response_format"] = response_format
    return kwargs


def _q_response_format(model_name: str = "") -> Dict[str, Any]:
    if "deepseek" in (model_name or "").lower():
        return {"type": "json_object"}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "criterion_evaluation",
            "strict": False,
            "schema": CONTENT_SCHEMA,
        },
    }


def _p_response_format(model_name: str = "") -> Dict[str, Any]:
    if "deepseek" in (model_name or "").lower():
        return {"type": "json_object"}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "scope_violation_judgment",
            "strict": False,
            "schema": PENALTY_SCHEMA,
        },
    }


def _is_response_format_unsupported(exc: Exception) -> bool:
    exc_str = str(exc).lower()
    return ("does not support" in exc_str
            or "supported formats" in exc_str
            or "json_schema" in exc_str)


def _is_rate_limited(exc: Exception) -> bool:
    if isinstance(exc, openai.RateLimitError):
        return True
    exc_msg = str(exc)
    return "HTTP 429" in exc_msg or "Error code: 429" in exc_msg


def _content_missing_count(parsed, criterion_ids):
    covered = {item["criterion_idx"] for item in parsed["criteria_evaluations"]}
    return sum(1 for index in range(len(criterion_ids)) if index not in covered)


async def judge_one(
    task: Dict[str, Any],
    *,
    base_url: str,
    api_key: str,
    model: str,
    content_prompt: str,
    penalty_prompt: str,
    max_attempts: int = 6,
    max_tokens: int = 128000,
    thinking: bool = False,
    reasoning_effort: str = "max",
) -> Dict[str, Any]:
    is_content = task["kind"] == "content"
    system_prompt = content_prompt if is_content else penalty_prompt
    user_content = task["payload"]
    response_format = _q_response_format(model) if is_content else _p_response_format(model)
    drop_response_format = False

    attempts: List[Dict[str, Any]] = []
    for attempt in range(max_attempts):
        record: Dict[str, Any] = {"attempt": attempt + 1}
        use_response_format = (attempt < 2) and not drop_response_format
        request_kwargs = _build_request_kwargs(
            response_format=response_format if use_response_format else None,
            max_tokens=max_tokens,
            thinking=thinking,
            reasoning_effort=reasoning_effort,
        )
        try:
            client = openai.AsyncOpenAI(base_url=base_url, api_key=api_key)
            try:
                response = await client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_content},
                    ],
                    **request_kwargs,
                )
            finally:
                await client.close()
            raw_content = response.choices[0].message.content or ""
            if not raw_content.strip():
                raise ValueError("judge returned empty content")

            try:
                parsed = json.loads(raw_content)
            except (json.JSONDecodeError, ValueError):
                match = re.search(r"\{[\s\S]*\}", raw_content)
                if not match:
                    raise ValueError("no JSON object found in the judge response")
                parsed = json.loads(match.group())

            record["raw_len"] = len(raw_content)
            record["raw_head"] = raw_content[:200]

            normalized = normalize_judgment(parsed, task["kind"], task["criterion_ids"])
            if is_content:
                missing = _content_missing_count(normalized, task["criterion_ids"])
                if missing:
                    if attempt + 1 < max_attempts:
                        raise ValueError(f"content judgment missing {missing} items, retrying")
                    record["content_backfilled"] = missing
            attempts.append(record)
            return {**task, "result": normalized, "raw_result": parsed, "attempts": attempts}

        except Exception as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
            attempts.append(record)
            if _is_response_format_unsupported(exc) and use_response_format:
                drop_response_format = True
                continue
            if attempt + 1 == max_attempts:
                break
            if _is_rate_limited(exc):
                await asyncio.sleep(30 * (2 ** attempt))
            else:
                await asyncio.sleep(min(2 ** attempt, 8))

    return {**task, "result": None, "attempts": attempts}


async def run_all_tasks(
    tasks: List[Dict[str, Any]],
    *,
    base_url: str,
    api_key: str,
    model: str,
    content_prompt: str,
    penalty_prompt: str,
    max_attempts: int = 6,
    max_concurrency: int = 20,
    max_tokens: int = 128000,
    thinking: bool = False,
    reasoning_effort: str = "max",
    on_result: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    semaphore = asyncio.Semaphore(max_concurrency)

    async def _run(task: Dict[str, Any]) -> Dict[str, Any]:
        async with semaphore:
            row = await judge_one(
                task,
                base_url=base_url,
                api_key=api_key,
                model=model,
                content_prompt=content_prompt,
                penalty_prompt=penalty_prompt,
                max_attempts=max_attempts,
                max_tokens=max_tokens,
                thinking=thinking,
                reasoning_effort=reasoning_effort,
            )
            if on_result is not None:
                on_result(row)
            return row

    return await asyncio.gather(*[_run(task) for task in tasks])
