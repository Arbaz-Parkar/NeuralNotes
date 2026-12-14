"""Ollama-backed planner, evidence grader, and refiner for research graphs."""

import json
from collections.abc import Sequence
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from opentelemetry import trace
from pydantic import BaseModel, ConfigDict, Field, field_validator

from neuralnotes.generation.budget import DailyOutputTokenBudget
from neuralnotes.generation.budget import (
    daily_output_token_budget as shared_daily_output_token_budget,
)
from neuralnotes.generation.models import DraftAnswer, RetrievedPassage
from neuralnotes.generation.ollama import OllamaAnswerGenerator, OllamaGenerationError
from neuralnotes.research.deadline import ResearchDeadline
from neuralnotes.research.graph import EvidenceAssessment
from neuralnotes.research.prompts import (
    GRADE_PROMPT,
    PLAN_PROMPT,
    REFINE_PROMPT,
    RESEARCH_PROMPT_VERSION,
)
from neuralnotes.research.tools import ResearchSearchHit
from neuralnotes.telemetry import record_generation


class QuestionList(BaseModel):
    """A bounded list of normalized questions returned by Ollama."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subquestions: tuple[str, ...] = Field(max_length=8)

    @field_validator("subquestions")
    @classmethod
    def normalize_subquestions(cls, questions: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(question.strip() for question in questions)
        if any(not question for question in normalized):
            raise ValueError("subquestions must not contain blank strings")
        if len(set(normalized)) != len(normalized):
            raise ValueError("subquestions must not contain duplicates")
        return normalized


class OllamaResearchCallbacks:
    """Structured model callbacks compatible with ``build_research_graph``."""

    def __init__(
        self,
        *,
        model_name: str = "qwen3.5:4b",
        base_url: str = "http://127.0.0.1:11434",
        timeout_seconds: float = 120.0,
        max_output_tokens: int = 512,
        synthesis_max_output_tokens: int | None = None,
        daily_output_token_budget: int = 0,
        budget: DailyOutputTokenBudget | None = None,
        deadline: ResearchDeadline | None = None,
    ) -> None:
        if not model_name.strip():
            raise ValueError("model_name must not be empty.")
        if not base_url.strip():
            raise ValueError("base_url must not be empty.")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")
        if max_output_tokens <= 0:
            raise ValueError("max_output_tokens must be greater than zero.")
        if synthesis_max_output_tokens is not None and synthesis_max_output_tokens <= 0:
            raise ValueError("synthesis_max_output_tokens must be greater than zero.")
        if daily_output_token_budget < 0:
            raise ValueError("daily_output_token_budget must not be negative.")
        self._model_name = model_name
        self._endpoint = f"{base_url.rstrip('/')}/api/chat"
        self._timeout_seconds = timeout_seconds
        self._max_output_tokens = max_output_tokens
        self._synthesis_max_output_tokens = (
            synthesis_max_output_tokens or max_output_tokens
        )
        self._daily_output_token_budget = daily_output_token_budget
        self._budget = budget or shared_daily_output_token_budget
        self._deadline = deadline
        self._answer_generator = OllamaAnswerGenerator(
            model_name=model_name,
            base_url=base_url,
            timeout_seconds=timeout_seconds,
            max_output_tokens=self._synthesis_max_output_tokens,
            daily_output_token_budget=daily_output_token_budget,
            budget=self._budget,
            timeout_provider=(
                lambda: (
                    self._call_timeout()
                    if self._deadline is not None
                    else timeout_seconds
                )
            ),
        )

    def plan_questions(self, question: str) -> tuple[str, ...]:
        """Plan at most five focused questions for the research query."""
        result = self._complete(
            PLAN_PROMPT,
            {"question": question, "maximum_subquestions": 5},
            QuestionList,
        )
        if not 1 <= len(result.subquestions) <= 5:
            raise OllamaGenerationError(
                "Ollama research planner must return between one and five questions."
            )
        return result.subquestions

    def grade_evidence(
        self,
        question: str,
        subquestions: Sequence[str],
        evidence: Sequence[ResearchSearchHit],
    ) -> EvidenceAssessment:
        """Judge evidence sufficiency from the source passages and subquestions."""
        return self._complete(
            GRADE_PROMPT,
            {
                "question": question,
                "subquestions": list(subquestions),
                "evidence": [
                    {
                        "chunk_id": hit.passage.chunk_id,
                        "text": hit.passage.text,
                    }
                    for hit in evidence
                ],
            },
            EvidenceAssessment,
        )

    def refine_questions(
        self, question: str, subquestions: Sequence[str], reason: str
    ) -> tuple[str, ...]:
        """Ask for focused, non-duplicate searches for missing evidence."""
        result = self._complete(
            REFINE_PROMPT,
            {
                "question": question,
                "existing_subquestions": list(subquestions),
                "missing_evidence": reason,
                "maximum_new_questions": 3,
            },
            QuestionList,
        )
        if len(result.subquestions) > 3:
            raise OllamaGenerationError(
                "Ollama research refiner may return at most three new questions."
            )
        return result.subquestions

    def synthesize_report(
        self,
        question: str,
        subquestions: Sequence[str],
        passages: Sequence[RetrievedPassage],
    ) -> DraftAnswer:
        """Generate final cited claims through the existing answer contract."""
        synthesis_question = (
            f"Research question: {question}\n"
            "The following subquestions are internal search aids, not extra "
            "requests. Answer only the original research question. Use a passage "
            "about another paper, method, or system only when the original "
            "question asks about that work; do not transfer its facts to the "
            "named subject. Keep each claim narrow enough that its citation "
            "directly supports every material detail. Omit optional implementation "
            "details and lists of capabilities unless the cited passages explicitly "
            "support them. Do not infer specific supported components from a broad "
            "statement about flexibility or configuration.\n"
            "Search subquestions:\n" + "\n".join(f"- {item}" for item in subquestions)
        )
        span = trace.get_current_span()
        if span.is_recording():
            span.set_attribute(
                "research.synthesis.prompt.version", RESEARCH_PROMPT_VERSION
            )
        self._check_deadline()
        answer = self._answer_generator.generate(synthesis_question, passages)
        self._check_deadline()
        return answer

    def _complete(
        self,
        system_prompt: str,
        user_payload: dict[str, object],
        output_model: type[BaseModel],
    ):
        payload = {
            "model": self._model_name,
            "stream": False,
            "think": False,
            "format": output_model.model_json_schema(),
            "options": {
                "temperature": 0,
                "num_predict": self._max_output_tokens,
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": json.dumps(user_payload, ensure_ascii=False),
                },
            ],
        }
        request = Request(
            self._endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        timeout_seconds = self._call_timeout()
        started_at = perf_counter()
        try:
            with self._budget.reserve(
                self._max_output_tokens, self._daily_output_token_budget
            ) as reservation:
                with urlopen(request, timeout=timeout_seconds) as response:
                    raw_response = response.read()
                self._check_deadline()
                reservation.settle(self._max_output_tokens)
                response_payload = json.loads(raw_response.decode("utf-8"))
                if not isinstance(response_payload, dict):
                    raise OllamaGenerationError(
                        "Ollama returned a non-object research response."
                    )
                completion_tokens = response_payload.get("eval_count")
                if (
                    not isinstance(completion_tokens, int)
                    or isinstance(completion_tokens, bool)
                    or completion_tokens < 0
                ):
                    completion_tokens = self._max_output_tokens
                reservation.settle(completion_tokens)
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise OllamaGenerationError(
                f"Ollama returned HTTP {exc.code}: {detail[:500]}"
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            self._check_deadline()
            raise OllamaGenerationError(
                "Could not reach Ollama at the configured local endpoint. "
                "Start Ollama and confirm the model is installed."
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OllamaGenerationError(
                "Ollama returned a response that was not valid JSON."
            ) from exc

        duration_ms = (perf_counter() - started_at) * 1_000
        prompt_tokens = response_payload.get("prompt_eval_count")
        if not isinstance(prompt_tokens, int) or isinstance(prompt_tokens, bool):
            prompt_tokens = None
        if not isinstance(completion_tokens, int) or isinstance(
            completion_tokens, bool
        ):
            completion_tokens = None
        span = trace.get_current_span()
        if span.is_recording():
            span.set_attribute("llm.model", self._model_name)
            span.set_attribute("prompt.version", RESEARCH_PROMPT_VERSION)
            span.set_attribute("llm.request.duration_ms", duration_ms)
            if prompt_tokens is not None:
                span.set_attribute("llm.usage.input_tokens", prompt_tokens)
            if completion_tokens is not None:
                span.set_attribute("llm.usage.output_tokens", completion_tokens)
        record_generation(duration_ms, prompt_tokens, completion_tokens)

        try:
            content = response_payload["message"]["content"]
            if not isinstance(content, str):
                raise TypeError("message.content must be a string")
            return output_model.model_validate_json(content)
        except (KeyError, TypeError, ValueError) as exc:
            raise OllamaGenerationError(
                "Ollama response did not match the requested research schema."
            ) from exc

    def _call_timeout(self) -> float:
        """Return the per-call cap or the remaining workflow time."""
        if self._deadline is None:
            return self._timeout_seconds
        return self._deadline.call_timeout(self._timeout_seconds)

    def _check_deadline(self) -> None:
        """Stop the workflow between operations when its deadline has elapsed."""
        if self._deadline is not None:
            self._deadline.check()
