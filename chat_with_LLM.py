#!/usr/bin/env python3
"""
调用内网 LLM 模拟顾客
URL: http://100.100.135.164:8006
token: no-use
"""

import json
import http.client
from urllib.parse import urlparse

LLM_URL = "http://100.100.135.164:8006"
LLM_TOKEN = "no-use"
TIMEOUT = 60


def call_llm(messages: list, model: str = "DeepSeek-V4-Flash", stream: bool = False) -> str:
    """
    调用内网 LLM
    
    messages: OpenAI 格式 [{"role": "system"/"user"/"assistant", "content": "..."}, ...]
    返回 LLM 的回复文本
    """
    url = LLM_URL.rstrip("/") + "/v1/chat/completions"
    parsed = urlparse(url)
    
    payload = {
        "model": model,
        "messages": messages,
        "stream": stream
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LLM_TOKEN}"
    }
    
    try:
        conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=TIMEOUT)
        conn.request("POST", parsed.path, body=data, headers=headers)
        resp = conn.getresponse()
        body = resp.read().decode("utf-8")
        conn.close()
        
        result = json.loads(body)
        
        # 流式：逐行取 data:
        if stream:
            texts = []
            for line in body.split("\n"):
                line = line.strip()
                if line.startswith("data:"):
                    content = line[5:].strip()
                    if content == "[DONE]":
                        break
                    try:
                        chunk = json.loads(content)
                        delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                        if delta:
                            texts.append(delta)
                    except json.JSONDecodeError:
                        pass
            return "".join(texts).strip()
        
        # 非流式
        choices = result.get("choices", [])
        if choices:
            return choices[0].get("message", {}).get("content", "").strip()
        
        return json.dumps(result, ensure_ascii=False)[:300]
        
    except Exception as e:
        return f"[LLM 调用错误: {e}]"


def test_llm():
    """简单测试"""
    messages = [
        {"role": "system", "content": "你是一个想购买银行理财产品的顾客，正在和银行客服对话。"},
        {"role": "user", "content": "请说第一句话，向银行客服询问理财产品。"}
    ]
    reply = call_llm(messages)
    print(f"LLM 回复: {reply}")
    return reply


if __name__ == "__main__":
    test_llm()
