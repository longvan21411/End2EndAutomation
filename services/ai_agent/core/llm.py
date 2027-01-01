from functools import lru_cache

from observability import ai

from ..config import BMFSettings
from ..schemas import InferenceResponse


@lru_cache(maxsize=1)
def build_client(settings: BMFSettings):
    from langchain_openai import AzureChatOpenAI, ChatOpenAI

    endpoint = str(settings.endpoint).rstrip("/")
    options = {
        "api_key": settings.api_key.get_secret_value(),
        "temperature": settings.temperature,
        "timeout": settings.timeout_seconds,
        "max_retries": settings.max_retries,
        "use_responses_api": False,
    }
    if settings.max_tokens is not None:
        options["max_tokens"] = settings.max_tokens
    if settings.compatible:
        return ChatOpenAI(
            base_url=endpoint.removesuffix("/chat/completions"),
            model=settings.deployment,
            **options,
        )
    return AzureChatOpenAI(
        # The Azure SDK appends /openai/deployments/{deployment}.
        azure_endpoint=endpoint + "/api",
        azure_deployment=settings.deployment,
        api_version=settings.api_version,
        **options,
    )


@ai.observed("bmf")
def infer(
    prompt: str,
    settings: BMFSettings,
    client_factory=build_client,
    history=(),
    *,
    allowed=None,
    grounded=False,
    instructions="",
    origin="http://127.0.0.1:5177",
) -> InferenceResponse:
    from .prompts import inference_prompt

    client = client_factory(settings)
    if allowed is None:
        messages = inference_prompt.format_messages(prompt=prompt, history=list(history))
        reply = client.invoke(messages)
        answer = getattr(reply, "content", None)
        usage = getattr(reply, "usage_metadata", None)
        summaries = None
    else:
        from .agent import run_chat

        answer, usage, summaries = run_chat(
            client, prompt, history, allowed, grounded, origin, settings.deployment, instructions
        )
    if not isinstance(answer, str) or not answer.strip() or "\x00" in answer:
        raise ValueError("Missing answer")
    return InferenceResponse(
        answer=answer,
        model=settings.deployment,
        usage=usage,
        tools_used=summaries,
    )
