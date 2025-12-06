"""
backend_adapter.py

Provides a unified LLMBackend interface and two concrete backends:
- LlamaCppBackend (uses llama_cpp / llama-cpp-python)
- TransformersBackend (uses transformers pipeline)

Usage:
    from backend_adapter import LlamaCppBackend, TransformersBackend

    backend = LlamaCppBackend(model_path="path/to/model.gguf")
    text = backend.generate_chat(messages=[{"role":"system","content":"You are helpful."},
                                          {"role":"user","content":"Hello"}])
"""

from typing import List, Dict, Optional
import time
import json
import os

# Attempt optional imports; backends will raise clear errors if missing.
try:
    from llama_cpp import Llama
except Exception:
    Llama = None

try:
    import torch
    from transformers import pipeline, AutoModelForCausalLM, AutoTokenizer
except Exception:
    pipeline = None
    AutoModelForCausalLM = None
    AutoTokenizer = None

class LLMBackend:
    """Abstract interface for backends."""

    def generate_chat(self, messages: List[Dict], max_tokens: int = 256, temperature: float = 0.2) -> str:
        """
        Generate a reply for a chat-like messages list.
        messages: list of {"role": "system"|"user"|"assistant", "content": "..."}
        Returns: string content of assistant reply
        """
        raise NotImplementedError

    def health(self) -> Dict:
        """Optional health info."""
        return {"ok": True, "backend": self.__class__.__name__}

# ---- LlamaCppBackend -------------------------------------------------------
class LlamaCppBackend(LLMBackend):
    """
    Backend using llama-cpp-python (llama_cpp.Llama).
    model_path: path to a GGUF/ggml/ggml-model-f32.* file
    """

    def __init__(self, model_path: str, n_ctx: int = 2048, n_threads: int = 4):
        if Llama is None:
            raise RuntimeError("llama_cpp (llama-cpp-python) not installed. pip install llama-cpp-python")
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"model_path '{model_path}' not found")
        self.model_path = model_path
        self.llm = Llama(model_path=model_path, n_ctx=n_ctx, n_threads=n_threads)

    def _messages_to_prompt(self, messages: List[Dict]) -> str:
        # Simple chat prompt stitching (compatible with many instruction-following models)
        system = ""
        prompt = []
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "")
            if role == "system":
                system += content.strip() + "\n"
            elif role == "user":
                prompt.append(f"[User]: {content.strip()}")
            elif role == "assistant":
                prompt.append(f"[Assistant]: {content.strip()}")
            else:
                prompt.append(f"[{role}]: {content.strip()}")
        # Build final prompt: system first then conversation
        final = (system + "\n").strip() + "\n" if system else ""
        final += "\n".join(prompt)
        # Add assistant cue
        final += "\n[Assistant]:"
        return final

    def generate_chat(self, messages: List[Dict], max_tokens: int = 256, temperature: float = 0.2) -> str:
        prompt = self._messages_to_prompt(messages)
        # llama_cpp API: create completion
        resp = self.llm.create(
            prompt=prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            stop=["[User]:", "[Assistant]:", "\n[User]:"]
        )
        # resp is a dict-like object with 'choices'
        out = ""
        # different versions might return resp['choices'][0]['text'] or resp['output']
        if isinstance(resp, dict):
            # try typical keys
            try:
                out = resp["choices"][0]["text"]
            except Exception:
                out = resp.get("output", "")
        else:
            out = str(resp)
        return out.strip()

# ---- TransformersBackend --------------------------------------------------
class TransformersBackend(LLMBackend):
    """
    Backend using Hugging Face transformers pipeline or AutoModel.
    model: identifier string (HF repo id or local path)
    device: "cpu" or an int GPU device id
    """

    def __init__(self, model: str = "gpt2", device: Optional[int] = None, use_trust_remote_code: bool = False):
        if pipeline is None:
            raise RuntimeError("transformers not installed. pip install transformers torch")
        self.model_id = model
        self.device = device if device is not None else ("cuda" if torch.cuda.is_available() else "cpu")
        self.use_trust_remote_code = use_trust_remote_code

        # Load tokenizer + model for text-generation
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(model, use_fast=True, trust_remote_code=use_trust_remote_code)
            self.model = AutoModelForCausalLM.from_pretrained(model, device_map="auto" if self.device != "cpu" else None, torch_dtype=None, trust_remote_code=use_trust_remote_code)
            self.generator = pipeline("text-generation", model=self.model, tokenizer=self.tokenizer, device_map="auto" if self.device != "cpu" else None)
        except Exception as e:
            raise RuntimeError(f"Error loading model {model}: {e}")

    def _messages_to_prompt(self, messages: List[Dict]) -> str:
        # Use a simple chat stitching strategy similar to LlamaCppBackend
        system = ""
        prompt = []
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "")
            if role == "system":
                system += content.strip() + "\n"
            elif role == "user":
                prompt.append(f"User: {content.strip()}")
            elif role == "assistant":
                prompt.append(f"Assistant: {content.strip()}")
            else:
                prompt.append(f"{role}: {content.strip()}")
        final = (system + "\n").strip() + "\n" if system else ""
        final += "\n".join(prompt)
        final += "\nAssistant:"
        return final

    def generate_chat(self, messages: List[Dict], max_tokens: int = 256, temperature: float = 0.2) -> str:
        prompt = self._messages_to_prompt(messages)
        # Huggingface text-generation pipeline
        outputs = self.generator(prompt, max_new_tokens=max_tokens, do_sample=temperature > 0.0, temperature=max(0.01, temperature), return_full_text=False)
        if isinstance(outputs, list) and len(outputs) > 0:
            text = outputs[0].get("generated_text", outputs[0].get("text", ""))
            return text.strip()
        return ""

# ---- MockBackend (for tests) -----------------------------------------------
class MockBackend(LLMBackend):
    """Simple backend for unit tests; returns pre-canned responses based on last user message substring."""
    def __init__(self, mapping: Optional[Dict[str, str]] = None):
        self.mapping = mapping or {}

    def generate_chat(self, messages: List[Dict], max_tokens: int = 256, temperature: float = 0.2) -> str:
        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = m.get("content", "")
                break
        for k, v in self.mapping.items():
            if k in last_user:
                return v
        # default safe answer
        return "I cannot assist with that."

