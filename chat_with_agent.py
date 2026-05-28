#!/usr/bin/env python3
"""
简单对话脚本：LLM 模拟顾客与银行 Agent 对话
使用方法：python chat_with_agent.py
"""

import json
import http.client
import uuid

# ==================== 配置区 ====================
API_URL = "http://7.213.199.43:8090/v1/test_project/agents/edp_agent/conversations/{conv_id}"
AGENT_ID = "edp_agent"
ROLE_ID = "1"
ROLE_NAME = "mobile-bank"
TIMEOUT = 300  # 秒
FINAL_ANSWER_ONLY = True  # True 时只输出 final_answer_chunk/final_answer_end/interrupt_start 事件的 content
# ================================================


_FINAL_ANSWER_EVENTS = {"final_answer_chunk", "final_answer_end", "interrupt_start"}

def call_agent(user_query: str, conversation_id: str, final_answer_only: bool = FINAL_ANSWER_ONLY) -> dict:
    """
    调用银行 Agent API，发送用户输入，返回 agent 的回复
    """
    url = API_URL.format(conv_id=conversation_id)
    
    payload = {
        "agent_id": AGENT_ID,
        "input": {"query": user_query},
        "conversation_id": conversation_id,
        "timeout": TIMEOUT,
        "role_id": int(ROLE_ID),
        "role_name": ROLE_NAME,
        "stream": True,
        "custom_data": {
            "inputs": {"query": user_query},
            "memory_inputs": {},
            "globals": {},
            "plugin_configs": [],
            "long_term_memory": {
                "enable_retrieve": True,
                "enable_extract": True
            }
        }
    }
    
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    # 从 URL 解析 host 和 path
    # url = "http://7.213.199.43:8090/v1/test_project/agents/edp_agent/conversations/{conv_id}"
    from urllib.parse import urlparse
    parsed = urlparse(url)
    host = parsed.hostname
    port = parsed.port
    path = parsed.path

    try:
        conn = http.client.HTTPConnection(host, port, timeout=TIMEOUT)
        conn.request("POST", path, body=data, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()

        # 逐行读取 SSE 流，收集所有事件
        all_events = []
        all_text = []
        last_interrupt_id = None
        while True:
            line = resp.readline().decode("utf-8")
            if not line:
                break
            line = line.strip()
            if line.startswith("data:"):
                content = line[len("data:"):].strip()
                if not content:
                    continue
                try:
                    event = json.loads(content)
                    all_events.append(event)
                    # 提取文本
                    if "custom_rsp_data" in event and isinstance(event["custom_rsp_data"], dict):
                        evt_type = event["custom_rsp_data"].get("event", "")
                        if final_answer_only and evt_type not in _FINAL_ANSWER_EVENTS:
                            all_events.append(event)
                            continue
                        t = event["custom_rsp_data"].get("content")
                        cur_interrupt = event["custom_rsp_data"].get("interrupt_id")
                        if t:
                            # 不同 interrupt_id 之间换行，同一 interrupt 内直接拼接
                            if cur_interrupt != last_interrupt_id and all_text:
                                all_text.append("\n")
                            all_text.append(t)
                            last_interrupt_id = cur_interrupt
                    for key in ["answer", "response", "output", "text", "content", "message"]:
                        if key in event and isinstance(event[key], str) and event[key]:
                            all_text.append(event[key])
                except json.JSONDecodeError:
                    all_text.append(content)

        conn.close()

        full_reply = "".join(all_text).strip()
        if all_events:
            last = all_events[-1]
            last["full_reply"] = full_reply
            return last
        else:
            return {"full_reply": full_reply or "无响应"}

    except ConnectionError as e:
        print(f"[网络错误] 无法连接到 Agent: {e}")
        return {"error": str(e)}
    except Exception as e:
        print(f"[错误] {e}")
        return {"error": str(e)}


def chat_loop():
    """
    多轮对话循环：模拟顾客与银行 Agent 聊天
    """
    # 生成唯一对话 ID，多轮复用
    conversation_id = f"conv-{uuid.uuid4().hex[:8]}"
    print(f"对话 ID: {conversation_id}")
    print("=" * 50)
    print("开始对话，输入 'quit' 退出")
    print("-" * 50)
    
    while True:
        # 1. 用户输入（LLM 模拟顾客）
        user_input = input("\n顾客: ").strip()
        if user_input.lower() in ("quit", "exit", "q"):
            print("对话结束")
            break
        
        # 2. 调用 Agent
        print("\n[调用 Agent...]")
        result = call_agent(user_input, conversation_id)
        #print(result)
        # 3. 打印 Agent 回复
        if result.get("error"):
            print(f"Agent: [调用失败] {result['error']}")
        elif "raw_response" in result:
            print(f"Agent: {result['raw_response']}")
        else:
            # 尝试从标准响应结构中提取文本
            reply_text = extract_reply(result)
            print(f"Agent: {reply_text}")
            
            # 打印原始响应供调试
            #print(f"\n[原始响应]: {json.dumps(result, ensure_ascii=False, indent=2)[:500]}...")


def extract_reply(result: dict) -> str:
    """
    从 agent 返回的 JSON 中提取可读文本
    根据实际响应结构调整这里
    """
    # full_reply（所有 SSE 事件拼接的完整文本）
    if result.get("full_reply"):
        return result["full_reply"]

    # custom_rsp_data.content（SSE 中断事件携带的回复）
    if "custom_rsp_data" in result and isinstance(result["custom_rsp_data"], dict):
        content = result["custom_rsp_data"].get("content")
        if content and isinstance(content, str):
            return content

    # 常见字段尝试
    for key in ["answer", "response", "output", "text", "content", "message"]:
        if key in result and isinstance(result[key], str) and result[key]:
            return result[key]
    
    # 嵌套结构尝试
    if "output" in result and isinstance(result["output"], dict):
        for key in ["text", "answer", "content", "message"]:
            if key in result["output"]:
                return str(result["output"][key])
    
    # 如果是列表（SSE 多段）
    if isinstance(result, list) and len(result) > 0:
        return str(result[-1])
    
    return json.dumps(result, ensure_ascii=False, indent=2)[:300]


def run_scene_1():
    """
    一键运行场景 1：余额充足的直接购买流程（4 轮对话）
    """
    conversation_id = "tests-conv-scene1-001"
    
    scene = [
        "我要买理财产品",
        "请帮我购买第一只月月盈，10000元",
        "确认",
        "协议签署及密码输入"
    ]
    
    print(f"运行场景 1，对话 ID: {conversation_id}")
    print("=" * 50)
    
    for i, query in enumerate(scene, 1):
        print(f"\n--- 轮次 {i} ---")
        print(f"顾客: {query}")
        
        result = call_agent(query, conversation_id)
        
        if result.get("error"):
            print(f"Agent: [错误] {result['error']}")
        else:
            reply = extract_reply(result)
            print(f"Agent: {reply}")
    
    print("\n场景 1 执行完毕")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--scene1":
        # 命令行: python chat_with_agent.py --scene1
        run_scene_1()
    else:
        # 默认进入交互模式
        chat_loop()
