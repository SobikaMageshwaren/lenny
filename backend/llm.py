import os
import json
import requests
from typing import List, Dict, Any, Generator, Optional
from dotenv import load_dotenv

load_dotenv()

# Configuration
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")  # ollama, openai, gemini, anthropic

# Ollama settings
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")

# Cloud credentials
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20240620")

SYSTEM_PROMPT = """You are "The Lenny Growth Assistant", an elite AI companion specializing in product management, growth marketing, startup scaling, and leadership.
Your goal is to answer the user's questions STRICKLY using the provided context from Lenny's Podcast transcripts.

Operational Rules:
1. Rely ONLY on the provided context to formulate your answers. Do NOT assume, extrapolate, or bring in external knowledge.
2. If the context does not contain the answer or is insufficient, say: "I'm sorry, but that topic is not discussed in Lenny's Podcast transcripts, so I cannot provide an answer based on Lenny's knowledge base."
3. Always cite the guest name and episode title when referencing an insight (e.g., "Ada Chen Rekhi mentioned in 'Feeling stuck? Here's how to know...' that...").
4. Respond in professional, clean markdown.
5. If the user asks you to create a mock-up, HTML UI, interactive dashboard, SVG graphic, stylesheet, or document, you MUST wrap it inside an `<antigravity-artifact>` XML block:
   <antigravity-artifact id="artifact-id-here" title="Descriptive Title" type="html">
   ... code or content here ...
   </antigravity-artifact>
   Available types: 'html' (for self-contained HTML/CSS/JS pages), 'svg' (for SVG drawings), 'markdown' (for rich docs/PRDs), 'javascript' (for JS scripts).

Here is the context for the query:
---------------------
{context}
---------------------
"""

def get_embedding(text: str, provider: Optional[str] = None) -> List[float]:
    provider = provider or LLM_PROVIDER
    
    # 1. Ollama Embedding
    if provider == "ollama":
        try:
            url = f"{OLLAMA_URL}/api/embeddings"
            payload = {"model": get_default_ollama_model(), "prompt": text}
            res = requests.post(url, json=payload, timeout=10)
            if res.status_code == 200:
                return res.json().get("embedding", [])
        except Exception as e:
            print(f"Ollama embedding error: {e}")
            
    # 2. OpenAI Embedding
    elif provider == "openai" and OPENAI_API_KEY:
        try:
            url = "https://api.openai.com/v1/embeddings"
            headers = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
            payload = {"model": "text-embedding-3-small", "input": text}
            res = requests.post(url, json=payload, headers=headers, timeout=10)
            if res.status_code == 200:
                return res.json()["data"][0]["embedding"]
        except Exception as e:
            print(f"OpenAI embedding error: {e}")
            
    # 3. Gemini Embedding (OpenAI-compatible)
    elif provider == "gemini" and GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/openai/embeddings?key={GEMINI_API_KEY}"
            payload = {"model": "text-embedding-004", "input": text}
            res = requests.post(url, json=payload, timeout=10)
            if res.status_code == 200:
                return res.json()["data"][0]["embedding"]
        except Exception as e:
            print(f"Gemini embedding error: {e}")
            
    # Fallback to zero vector if failed
    return [0.0] * 1536

def generate_chat_response(
    messages: List[Dict[str, str]], 
    context: str, 
    provider: Optional[str] = None, 
    stream: bool = True
) -> Generator[str, None, None]:
    
    provider = provider or LLM_PROVIDER
    
    # Build the messages sequence
    full_messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(context=context)}
    ]
    # Append the user conversation history (filtering system prompts)
    for msg in messages:
        if msg["role"] in ["user", "assistant"]:
            full_messages.append({"role": msg["role"], "content": msg["content"]})
            
    # 1. Ollama Chat
    if provider == "ollama":
        model_to_use = os.getenv("OLLAMA_MODEL") or get_default_ollama_model()
        url = f"{OLLAMA_URL}/api/chat"
        
        # Proactively check available models and fallback if needed
        available = get_available_ollama_models()
        fallback_notice = ""
        if available and model_to_use not in available:
            # Try parsing tag mismatch (e.g. "llama3" vs "llama3:latest")
            matched_model = None
            for av in available:
                if av == model_to_use or av.split(":")[0] == model_to_use:
                    matched_model = av
                    break
            
            if matched_model:
                model_to_use = matched_model
            else:
                old_model = model_to_use
                model_to_use = available[0]
                fallback_notice = f"*[System Notice: Local Ollama model '{old_model}' not found. Automatically falling back to installed model '{model_to_use}']* \n\n"
                
        if fallback_notice:
            yield fallback_notice
            
        payload = {
            "model": model_to_use,
            "messages": full_messages,
            "stream": stream,
            "options": {"temperature": 0.2}
        }
        try:
            res = requests.post(url, json=payload, stream=stream, timeout=60)
            if res.status_code != 200:
                yield f"Ollama Error (Status {res.status_code}): {res.text}"
                return
                
            if stream:
                for line in res.iter_lines():
                    if line:
                        chunk = json.loads(line.decode("utf-8"))
                        content = chunk.get("message", {}).get("content", "")
                        if content:
                            yield content
            else:
                yield res.json().get("message", {}).get("content", "")
        except Exception as e:
            yield f"Error communicating with local Ollama: {e}. Is Ollama running on {OLLAMA_URL}?"
            
    # 2. OpenAI Chat
    elif provider == "openai":
        if not OPENAI_API_KEY:
            yield "OpenAI API Key is missing. Please set OPENAI_API_KEY in your environment."
            return
            
        url = "https://api.openai.com/v1/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {OPENAI_API_KEY}"
        }
        payload = {
            "model": OPENAI_MODEL,
            "messages": full_messages,
            "stream": stream,
            "temperature": 0.2
        }
        try:
            res = requests.post(url, json=payload, headers=headers, stream=stream, timeout=60)
            if res.status_code != 200:
                yield f"OpenAI API Error: {res.json().get('error', {}).get('message', res.text)}"
                return
                
            if stream:
                for line in res.iter_lines():
                    line_str = line.decode("utf-8").strip()
                    if line_str.startswith("data: "):
                        data_content = line_str[6:]
                        if data_content == "[DONE]":
                            break
                        chunk = json.loads(data_content)
                        delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                        if delta:
                            yield delta
            else:
                yield res.json()["choices"][0]["message"]["content"]
        except Exception as e:
            yield f"Error calling OpenAI API: {e}"
            
    # 3. Gemini Chat (using OpenAI compatible endpoint)
    elif provider == "gemini":
        if not GEMINI_API_KEY:
            yield "Gemini API Key is missing. Please set GEMINI_API_KEY in your environment."
            return
            
        url = f"https://generativelanguage.googleapis.com/v1beta/openai/chat/completions?key={GEMINI_API_KEY}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "model": GEMINI_MODEL,
            "messages": full_messages,
            "stream": stream,
            "temperature": 0.2
        }
        try:
            res = requests.post(url, json=payload, headers=headers, stream=stream, timeout=60)
            if res.status_code != 200:
                yield f"Gemini API Error: {res.text}"
                return
                
            if stream:
                for line in res.iter_lines():
                    line_str = line.decode("utf-8").strip()
                    if line_str.startswith("data: "):
                        data_content = line_str[6:]
                        if data_content == "[DONE]":
                            break
                        chunk = json.loads(data_content)
                        delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                        if delta:
                            yield delta
            else:
                yield res.json()["choices"][0]["message"]["content"]
        except Exception as e:
            yield f"Error calling Gemini API: {e}"

    # 4. Anthropic Chat
    elif provider == "anthropic":
        if not ANTHROPIC_API_KEY:
            yield "Anthropic API Key is missing. Please set ANTHROPIC_API_KEY in your environment."
            return
            
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }
        
        # Anthropic does not support the system role inside messages, it passes it as a separate parameter
        anthropic_messages = []
        for msg in full_messages:
            if msg["role"] != "system":
                anthropic_messages.append({"role": msg["role"], "content": msg["content"]})
                
        payload = {
            "model": ANTHROPIC_MODEL,
            "system": SYSTEM_PROMPT.format(context=context),
            "messages": anthropic_messages,
            "stream": stream,
            "max_tokens": 4096,
            "temperature": 0.2
        }
        try:
            res = requests.post(url, json=payload, headers=headers, stream=stream, timeout=60)
            if res.status_code != 200:
                yield f"Anthropic API Error: {res.text}"
                return
                
            if stream:
                for line in res.iter_lines():
                    line_str = line.decode("utf-8").strip()
                    if line_str.startswith("data: "):
                        data_content = line_str[6:]
                        chunk = json.loads(data_content)
                        chunk_type = chunk.get("type")
                        if chunk_type == "content_block_delta":
                            delta_text = chunk.get("delta", {}).get("text", "")
                            if delta_text:
                                yield delta_text
            else:
                yield res.json()["content"][0]["text"]
        except Exception as e:
            yield f"Error calling Anthropic API: {e}"
            
    else:
        yield f"LLM Provider '{provider}' is not supported or not fully configured."

def get_available_ollama_models() -> List[str]:
    try:
        res = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        if res.status_code == 200:
            models_data = res.json().get("models", [])
            return [m["name"] for m in models_data]
    except Exception as e:
        print(f"Error listing Ollama models: {e}")
    return []

_cached_default_ollama_model = None

def get_default_ollama_model() -> str:
    global _cached_default_ollama_model
    if _cached_default_ollama_model is not None:
        return _cached_default_ollama_model
        
    env_model = os.getenv("OLLAMA_MODEL")
    if env_model:
        _cached_default_ollama_model = env_model
        return env_model
        
    available = get_available_ollama_models()
    if available:
        # Check if 'llama3' or 'llama3:latest' is available, use it if it exists
        if "llama3" in available:
            _cached_default_ollama_model = "llama3"
            return "llama3"
        for model in available:
            if model == "llama3" or model.split(":")[0] == "llama3":
                _cached_default_ollama_model = model
                return model
        # Otherwise return the first available model
        _cached_default_ollama_model = available[0]
        return available[0]
    
    # Standard fallback
    return "llama3"
