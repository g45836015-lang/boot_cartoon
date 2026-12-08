import json
import os
import re
import time
from typing import Any, Dict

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


def gemini_text_from_response(data: Dict[str, Any]) -> str:
    """v10.13: extrai o texto da resposta Gemini de forma ROBUSTA.

    Os modelos 3.x podem emitir 'parts' de pensamento (thought=true, às vezes com
    texto vazio) ANTES da resposta final — pegar só parts[0] devolvia '' e derrubava
    o run com JSONDecodeError no step 2/6 (run 48079973469)."""
    try:
        cands = data.get("candidates") or []
        parts = ((cands[0].get("content") or {}).get("parts")) or []
    except (AttributeError, IndexError, KeyError, TypeError):
        return ""
    if not isinstance(parts, list):
        return ""
    finals = [str(p.get("text", "")) for p in parts if isinstance(p, dict) and not p.get("thought")]
    if not any(t.strip() for t in finals):
        # só havia parts de pensamento (ou vazias): junta tudo como último recurso
        finals = [str(p.get("text", "")) for p in parts if isinstance(p, dict)]
    return "\n".join(t for t in finals if t).strip()


# v10.7 (dez/2026): os modelos antigos foram APOSENTADOS pelos provedores
# (gemini-2.5-flash -> 404; llama-3.3/llama-4-scout -> desligados pela Groq).
# Lista atual = só modelos de PRODUÇÃO do plano gratuito:
# - gemini-3.5-flash-lite e gemini-3.1-flash-lite: 500 req/DIA (cavalo de batalha)
# - gemini-3.8-flash: o mais capaz, mas 20 req/dia -> só como reforço
# - gemini-flash-latest: alias que acompanha a última versão estável
GEMINI_TEXT_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemini-flash-latest",
)
GROQ_TEXT_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")


class LLMClient:
    def __init__(self) -> None:
        self.gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.groq_key = os.getenv("GROQ_API_KEY", "").strip()
        self.cf_account = os.getenv("CF_ACCOUNT_ID", "").strip()
        self.cf_token = os.getenv("CF_API_TOKEN", "").strip()

    def chat_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.5) -> Any:
        # v10.13: resposta vazia/não-JSON vira TENTATIVA FALHA (não crash) — um ciclo
        # extra antes de desistir; uma resposta podre NUNCA derruba o run.
        parse_errors = []
        raw_head = ""
        for attempt in range(2):
            txt = self.chat_text(system_prompt, user_prompt, temperature=temperature, json_mode=True)
            raw_head = (txt or "")[:120]
            try:
                return _extract_json(txt)
            except Exception as exc:
                parse_errors.append(f"tentativa {attempt + 1}: {type(exc).__name__}")
        raise RuntimeError(
            f"LLM não devolveu JSON utilizável ({'; '.join(parse_errors)}); início da resposta: {raw_head!r}"
        )

    def chat_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.6,
        json_mode: bool = False,
    ) -> str:
        errors = []
        # v10.10: 2 rodadas com 1 espera — tempestade não mata o run, mas também não
        # devora o orçamento de tempo do job (90 min de timeout do Actions)
        self.last_call_slow = False
        for llm_round in range(2):
            if llm_round:
                time.sleep(30)
                self.last_call_slow = True
                errors.append(f"--rodada {llm_round + 1}--")

            if self.gemini_key:
                for model in GEMINI_TEXT_MODELS:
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
                        r = requests.post(url, json=payload, timeout=45)
                        if r.status_code == 200:
                            txt_out = gemini_text_from_response(r.json())
                            if txt_out:
                                return txt_out
                            errors.append(f"gemini({model})=resposta vazia (só parts de pensamento)")
                        else:
                            errors.append(f"gemini({model})={r.status_code}:{r.text[:60]}")
                    except Exception as exc:
                        errors.append(f"gemini({model})={exc}")

            if self.groq_key:
                for model in GROQ_TEXT_MODELS:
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
                            timeout=45,
                        )
                        if r.status_code == 200:
                            content = str(r.json()["choices"][0]["message"]["content"] or "")
                            if content.strip():
                                return content
                            errors.append(f"groq({model})=resposta vazia")
                        else:
                            errors.append(f"groq({model})={r.status_code}:{r.text[:80]}")
                        if r.status_code in (400, 413):
                            # v10.9: 413=Payload Too Large / 400=pode ser o json_object não
                            # aceito por este modelo -> repete SEM response_format
                            # (o prompt já pede "Return ONLY JSON" explicitamente)
                            plain = {k: v for k, v in payload.items() if k != "response_format"}
                            r2 = requests.post(
                                "https://api.groq.com/openai/v1/chat/completions",
                                headers={"Authorization": f"Bearer {self.groq_key}"},
                                json=plain,
                                timeout=45,
                            )
                            if r2.status_code == 200:
                                content2 = str(r2.json()["choices"][0]["message"]["content"] or "")
                                if content2.strip():
                                    return content2
                                errors.append(f"groq({model}#nojson)=resposta vazia")
                            else:
                                errors.append(f"groq({model}#nojson)={r2.status_code}:{r2.text[:80]}")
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
                        cf_txt = str(r.json().get("result", {}).get("response") or "")
                        if cf_txt.strip():
                            return cf_txt
                        errors.append("cf=resposta vazia")
                    else:
                        errors.append(f"cf={r.status_code}")
                except Exception as exc:
                    errors.append(f"cf={exc}")

        raise RuntimeError(f"Nenhum provedor LLM disponível respondeu ({', '.join(errors)})")
