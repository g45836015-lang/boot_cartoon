import json
import os
import re
from typing import Any, Dict, Optional

import requests


def _extract_json(text: str) -> Any:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        m = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", raw)
        if m:
            return json.loads(m.group(1))
        raise


class LLMClient:
    def __init__(self) -> None:
        self.gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.groq_key = os.getenv("GROQ_API_KEY", "").strip()
        self.cf_account = os.getenv("CF_ACCOUNT_ID", "").strip()
        self.cf_token = os.getenv("CF_API_TOKEN", "").strip()

    def chat_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.5) -> Any:
        txt = self.chat_text(system_prompt, user_prompt, temperature=temperature, json_mode=True)
        return _extract_json(txt)

    def chat_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.6,
        json_mode: bool = False,
    ) -> str:
        errors = []

        if self.gemini_key:
            for model in ("gemini-2.5-flash", "gemini-flash-latest", "gemini-3.1-flash-lite-preview", "gemini-3-flash-preview"):
                try:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.gemini_key}"
                    gen_cfg: Dict[str, Any] = {"temperature": temperature}
                    if json_mode:
                        gen_cfg["response_mime_type"] = "application/json"
                    payload = {
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"parts": [{"text": user_prompt}]}],
                        "generationConfig": gen_cfg,
                    }
                    r = requests.post(url, json=payload, timeout=60)
                    if r.status_code == 200:
                        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    errors.append(f"gemini({model})={r.status_code}")
                except Exception as exc:
                    errors.append(f"gemini({model})={exc}")

        if self.groq_key:
            for model in ("llama-3.3-70b-versatile", "meta-llama/llama-4-scout-17b-16e-instruct"):
                try:
                    payload = {
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": temperature,
                    }
                    if json_mode:
                        payload["response_format"] = {"type": "json_object"}
                    r = requests.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {self.groq_key}"},
                        json=payload,
                        timeout=60,
                    )
                    if r.status_code == 200:
                        return r.json()["choices"][0]["message"]["content"]
                    errors.append(f"groq({model})={r.status_code}")
                except Exception as exc:
                    errors.append(f"groq({model})={exc}")

        if self.cf_account and self.cf_token:
            try:
                url = f"https://api.cloudflare.com/client/v4/accounts/{self.cf_account}/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast"
                r = requests.post(
                    url,
                    headers={"Authorization": f"Bearer {self.cf_token}"},
                    json={
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": temperature,
                    },
                    timeout=60,
                )
                if r.status_code == 200:
                    return r.json()["result"]["response"]
                errors.append(f"cf={r.status_code}")
            except Exception as exc:
                errors.append(f"cf={exc}")

        raise RuntimeError(f"Nenhum provedor LLM disponível respondeu ({', '.join(errors)})")
