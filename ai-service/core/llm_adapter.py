"""JSON calls for the existing OpenAI-compatible summary model."""
import json
import os

DEFAULT_MODEL = "qwen2.5:7b"


def summary_model():
    return (os.getenv("SUMMARY_LLM_BASE_URL", "").strip().rstrip("/"),
            os.getenv("SUMMARY_LLM_MODEL", DEFAULT_MODEL).strip(),
            os.getenv("SUMMARY_LLM_API_KEY", "ollama").strip())


def _client(timeout, local_only):
    try:
        import httpx2 as httpx
    except ImportError:
        import httpx
    return httpx.Client(timeout=timeout, trust_env=not local_only)


def model_is_available(base, model, api_key):
    with _client(4, True) as client:
        response = client.get(base + "/models", headers={"Authorization": f"Bearer {api_key}"})
        response.raise_for_status()
    return any(item.get("id") == model for item in response.json().get("data", []))


def chat_json(base, model, api_key, messages, *, timeout=12.0, local_only=False,
              max_tokens=None, json_schema=None, temperature=0.2, max_completion_tokens=None):
    payload = dict(model=model, messages=messages,
                   response_format={"type": "json_object"})
    if json_schema is not None:
        payload["response_format"] = {"type": "json_schema", "json_schema": json_schema}
    if temperature is not None:
        payload["temperature"] = temperature
    if max_completion_tokens is not None:
        payload["max_completion_tokens"] = max_completion_tokens
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    with _client(timeout, local_only) as client:
        response = client.post(base + "/chat/completions",
                               headers={"Authorization": f"Bearer {api_key}"}, json=payload)
    response.raise_for_status()
    parsed = json.loads(response.json()["choices"][0]["message"]["content"])
    if not isinstance(parsed, dict):
        raise ValueError("Expected an object from the language model")
    return parsed
