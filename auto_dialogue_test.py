#!/usr/bin/env python3
"""
LLM（顾客）与银行 Agent 自动对话
用法: python auto_dialogue.py [--max-turns 8]
"""

import json
import uuid
import sys
import argparse

# 从两个脚本导入核心函数
from chat_with_LLM import call_llm
from chat_with_agent import call_agent, extract_reply


SYSTEM_PROMPT = """你是一个正在使用银行手机 App 的顾客，想买理财产品。

对话规则：
1. 用自然口语化中文回复，像真实用户一样简短直接
2. 银行客服（Agent）会给你推荐产品、让你确认信息、签协议等
3. 根据客服的提示决定下一步：选产品、确认金额、说"确认"、说"好的"等
4. 如果客服问具体金额，你回答 "10000元"
5. 如果客服让你确认购买，你说 "确认"
6. 如果需要签协议或输密码，你说 "协议签署及密码输入"
7. 不要一次说太多，每次只回复一句关键内容
8. 如果已经买完了或流程结束了，直接回复 "结束对话"

当前状态：你刚打开银行 App，想买理财产品。"""


def build_messages(history: list) -> list:
    """构造 LLM 的 messages 列表"""
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for h in history:
        if h["role"] == "customer":
            messages.append({"role": "assistant", "content": h["content"]})
        elif h["role"] == "agent":
            messages.append({"role": "user", "content": h["content"]})
    return messages


def run_dialogue(max_turns: int = 8, save_file: str = "dialogue_trace.json"):
    """
    自动对话主循环
    max_turns: 最大轮数（顾客发言 + Agent 回复 算一轮）
    """
    conversation_id = f"auto-{uuid.uuid4().hex[:6]}"
    history = []
    
    print(f"对话 ID: {conversation_id}")
    print(f"最大轮数: {max_turns}")
    print("=" * 60)
    
    # 第 0 步：让 LLM 说第一句（顾客开口）
    first_messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "请开口说第一句话，表示你想买理财产品。只说一句。"}
    ]
    customer_query = call_llm(first_messages)
    
    for turn in range(1, max_turns + 1):
        print(f"\n--- 第 {turn} 轮 ---")
        print(f"顾客: {customer_query}")
        history.append({"turn": turn, "role": "customer", "content": customer_query})
        
        # 检查是否结束
        if "结束对话" in customer_query:
            print("顾客结束对话")
            break
        
        # 调用 Agent
        agent_result = call_agent(customer_query, conversation_id)
        agent_reply = extract_reply(agent_result)
        
        if agent_result.get("error"):
            print(f"Agent: [错误] {agent_reply}")
            history.append({"turn": turn, "role": "agent", "content": f"[错误] {agent_reply}"})
            break
        
        print(f"Agent: {agent_reply}")
        history.append({"turn": turn, "role": "agent", "content": agent_reply})
        
        # 把 Agent 回复交给 LLM，让 LLM 决定下一句
        llm_messages = build_messages(history)
        llm_messages.append({"role": "user", "content": "银行客服刚说了上面的话，你作为顾客下一句该怎么说？只回复一句话。"})
        
        customer_query = call_llm(llm_messages)
        if not customer_query or customer_query.startswith("["):
            print(f"[LLM 返回异常，停止对话]: {customer_query}")
            break
    
    # 保存轨迹
    trace = {
        "conversation_id": conversation_id,
        "max_turns": max_turns,
        "total_turns": len([h for h in history if h["role"] == "customer"]),
        "history": history
    }
    
    with open(save_file, "w", encoding="utf-8") as f:
        json.dump(trace, f, ensure_ascii=False, indent=2)
    
    print(f"\n{'=' * 60}")
    print(f"对话结束，轨迹已保存到: {save_file}")
    print(f"总轮数: {trace['total_turns']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-turns", type=int, default=8, help="最大对话轮数")
    parser.add_argument("--output", type=str, default="dialogue_trace.json", help="输出文件")
    args = parser.parse_args()
    
    run_dialogue(max_turns=args.max_turns, save_file=args.output)
