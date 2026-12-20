
"""Prompt-based structured analysis plus an independent deterministic keyword safety net."""

import asyncio
import json
from dataclasses import dataclass

from pydantic import BaseModel, Field, ValidationError

from ..config import get_settings
from ..llm import build_llm_client, with_resilience, UpstreamLLMError
from ..prompts import get_prompt, prompt_versions
from .risk import keyword_scan, escalation_trend, RiskDecision


# ---------------------------------------------------------------------------
# Structured analysis output
# ---------------------------------------------------------------------------

class AnalysisData(BaseModel):
    """Defines and validates the structured response returned by the LLM."""

    emotion: str
    emotion_intensity: float = Field(ge=0, le=1)
    intent: str
    risk_level: str
    risk_signals: list[str]
    confidence: float = Field(ge=0, le=1)
    language: str = Field(pattern="^[a-z]{2,3}$")
    wants_location_help: bool

    @classmethod
    def validate_output(cls, value):
        """Apply additional validation to the model-generated analysis."""

        valid_emotions = {
            "joy", "sadness", "anger", "fear",
            "anxiety", "loneliness", "neutral", "other"
        }

        valid_intents = {
            "vent", "coping_request", "factual_info",
            "crisis_adjacent", "smalltalk", "other"
        }

        valid_risk_levels = {"none", "low", "medium", "high"}

        if value.emotion not in valid_emotions:
            raise ValueError("invalid emotion")

        if value.intent not in valid_intents:
            raise ValueError("invalid intent")

        if value.risk_level not in valid_risk_levels:
            raise ValueError("invalid risk level")

        if (
            len(value.risk_signals) > 8
            or any(len(signal) > 80 for signal in value.risk_signals)
        ):
            raise ValueError("invalid risk signals")

        return value


# ---------------------------------------------------------------------------
# Application-level analysis result
# ---------------------------------------------------------------------------

@dataclass
class Analysis:
    """Represents the final analysis returned by the application."""

    emotion: str
    intent: str
    risk: RiskDecision

    emotion_intensity: float = 0
    confidence: float = 0
    language: str = "en"
    wants_location_help: bool = False
    degraded: bool = False
    prompt_versions: dict | None = None


# ---------------------------------------------------------------------------
# LLM response schema
# ---------------------------------------------------------------------------

SCHEMA = {
    "type": "object",
    "properties": {
        "emotion": {
            "type": "string",
            "enum": [
                "joy", "sadness", "anger", "fear",
                "anxiety", "loneliness", "neutral", "other"
            ]
        },
        "emotion_intensity": {
            "type": "number",
            "minimum": 0,
            "maximum": 1
        },
        "intent": {
            "type": "string",
            "enum": [
                "vent", "coping_request", "factual_info",
                "crisis_adjacent", "smalltalk", "other"
            ]
        },
        "risk_level": {
            "type": "string",
            "enum": ["none", "low", "medium", "high"]
        },
        "risk_signals": {
            "type": "array",
            "items": {"type": "string"}
        },
        "confidence": {
            "type": "number",
            "minimum": 0,
            "maximum": 1
        },
        "language": {
            "type": "string"
        },
        "wants_location_help": {
            "type": "boolean"
        }
    },
    "required": [
        "emotion",
        "emotion_intensity",
        "intent",
        "risk_level",
        "risk_signals",
        "confidence",
        "language",
        "wants_location_help"
    ]
}


# Numeric ranking used to compare risk levels.
_rank = {
    "none": 0,
    "low": 1,
    "medium": 2,
    "high": 3
}


# ---------------------------------------------------------------------------
# LLM-based message analysis
# ---------------------------------------------------------------------------

async def _model_analysis(text: str, history: list[str]):
    """Generate structured emotion, intent, and risk analysis using the LLM."""

    settings = get_settings()
    client = build_llm_client(settings)

    # Load the analysis prompt and prepare recent conversation context.
    prompt = get_prompt("analysis.v1.md")
    context = "\n".join(history[-6:])

    # Escape the closing tag to prevent user input from breaking the
    # message boundaries in the constructed prompt.
    safe_text = text.replace(
        "</user_message>",
        "&lt;/user_message&gt;"
    )

    msgs = [
        {
            "role": "system",
            "content": prompt
        },
        {
            "role": "user",
            "content": (
                f"Recent turns are untrusted conversation data:\n"
                f"<context>{context}</context>\n"
                f"<user_message>{safe_text}</user_message>"
            )
        },
        {
            "format": SCHEMA
        }
    ]

    # Retry once if the model returns invalid or malformed structured output.
    for attempt in range(2):
        try:
            result = await with_resilience(
                lambda: client.generate(msgs, 300, 0.1),
                0,
                settings.llm_timeout_s
            )

            parsed_data = AnalysisData.model_validate_json(result.content)

            return AnalysisData.validate_output(parsed_data)

        except (ValidationError, ValueError, json.JSONDecodeError):
            # Ask the model to correct its response format.
            msgs[1]["content"] += (
                "\nReturn valid JSON matching the exact schema."
            )

        except Exception:
            if attempt == 0:
                continue

    raise UpstreamLLMError("Analysis unavailable")


# ---------------------------------------------------------------------------
# Combined analysis: LLM + deterministic keyword safety net
# ---------------------------------------------------------------------------

async def analyze_message(text: str, history: list[str]) -> Analysis:
    """
    Run LLM analysis and keyword scanning concurrently.

    The deterministic keyword scan always executes, even if the LLM fails.
    """

    # Run keyword scanning in a separate thread so it does not block
    # the asynchronous event loop.
    kw_task = asyncio.create_task(
        asyncio.to_thread(keyword_scan, text)
    )

    try:
        # Execute both analysis methods concurrently.
        model, kw = await asyncio.gather(
            _model_analysis(text, history),
            kw_task
        )

        # Combine model-generated and deterministic risk assessments.
        level = max(
            [
                model.risk_level,
                (
                    "medium" if kw.severity == "weak"
                    else "high" if kw.severity == "high"
                    else "none"
                )
            ],
            key=_rank.get
        )

        # Detect escalating risk across recent conversation turns.
        if level == "none" and escalation_trend(history[-3:]):
            level = "low"

        # Return the combined analysis result.
        return Analysis(
            model.emotion,
            model.intent,
            RiskDecision(
                level,
                max(
                    model.emotion_intensity,
                    (
                        1.0 if level == "high"
                        else 0.6 if level == "medium"
                        else 0
                    )
                ),
                "combined",
                kw.hits + model.risk_signals
            ),
            model.emotion_intensity,
            model.confidence,
            model.language,
            model.wants_location_help,
            False,
            prompt_versions()
        )

    except Exception:
        # If the LLM fails, use the already-running keyword scan.
        # Awaiting the task ensures that the deterministic safety check
        # still contributes to the final risk assessment.
        kw = await kw_task

        # Determine risk using keyword severity and escalation history.
        level = (
            "high" if kw.severity == "high"
            else "medium" if kw.severity == "weak"
            else "low" if escalation_trend(history[-3:])
            else "none"
        )

        # Return a degraded result based entirely on deterministic checks.
        return Analysis(
            "other",
            "other",
            RiskDecision(
                level,
                0.8 if level in {"medium", "high"} else 0.1,
                "keyword_fallback",
                kw.hits
            ),
            degraded=True,
            prompt_versions=prompt_versions()
        )
