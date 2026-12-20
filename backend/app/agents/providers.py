import asyncio
import json
from collections.abc import Awaitable, Callable
from math import ceil
from typing import Protocol, TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from langsmith import tracing_context
from pydantic import BaseModel

from app.api.models import Usage
from app.config import ModelConfig

S = TypeVar("S", bound=BaseModel)
MAX_COMPLETION_TOKENS = 1700
MAX_PROMPT_BYTES = 55_000


class ModelFailure(Exception):
    pass


class Model(Protocol):
    async def ask(self, schema: type[S], instruction: str, payload: dict) -> tuple[S, Usage]: ...


class ProviderModel:
    def __init__(self, config: ModelConfig, reserve: Callable[[int], Awaitable[bool]]):
        self.config = config
        self.reserve = reserve
        self.client = self._client(config)

    @staticmethod
    def _client(model: ModelConfig) -> BaseChatModel:
        if model.provider == "openai":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(model=model.model, timeout=14, max_retries=0, max_completion_tokens=MAX_COMPLETION_TOKENS)
        if model.provider == "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(model_name=model.model, timeout=14, max_retries=0,
                                 max_tokens_to_sample=MAX_COMPLETION_TOKENS, stop=None)
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=model.model, timeout=14, max_retries=0, max_output_tokens=MAX_COMPLETION_TOKENS)

    async def ask(self, schema: type[S], instruction: str, payload: dict) -> tuple[S, Usage]:
        body = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
        size = len(body.encode()) + len(instruction.encode()) + len(json.dumps(schema.model_json_schema()).encode())
        if size > MAX_PROMPT_BYTES:
            raise ModelFailure("The model input exceeded its configured size limit.")
        if self.config.priced:
            input_rate = self.config.input_usd_per_million or 0
            output_rate = self.config.output_usd_per_million or 0
            reservation = ceil((size + 1024) * input_rate + MAX_COMPLETION_TOKENS * output_rate)
            if not await self.reserve(reservation):
                raise ModelFailure("The administrator's daily model budget has been reached.")
        try:
            async with asyncio.timeout(18):
                with tracing_context(enabled=False):
                    output = await self.client.with_structured_output(schema, include_raw=True).ainvoke(
                        [("system", instruction), ("human", body)]
                    )
            if not isinstance(output, dict):
                raise ModelFailure("The configured model returned an unsupported response.")
            parsed = schema.model_validate(output["parsed"])
            usage = getattr(output["raw"], "usage_metadata", None) or {}
        except Exception:
            raise ModelFailure("The configured model did not return a usable structured response.") from None

        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
        price = None
        if self.config.priced and isinstance(input_tokens, int) and isinstance(output_tokens, int):
            price = round(
                (input_tokens * (self.config.input_usd_per_million or 0)
                 + output_tokens * (self.config.output_usd_per_million or 0)) / 1_000_000,
                8,
            )
        return parsed, Usage(input_tokens=input_tokens, output_tokens=output_tokens, estimated_usd=price)
