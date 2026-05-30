#!/usr/bin/env python3
"""
LLM（顾客）与银行 Agent 自动对话 - 剧本版
支持剧本注入、自动评估
用法: python auto_dialogue.py [--script BC001] [--max-turns 15] [--output trace.json]
"""

import json
import uuid
import sys
import argparse
import os

from chat_with_LLM import call_llm
from chat_with_agent import call_agent, extract_reply


# ==================== 更犀利的顾客人设 ====================
BASE_SYSTEM_PROMPT = """你是一个正在使用手机银行 App 的顾客，准备购买理财产品。

你的性格特点（严格遵守）：
1. 对数字极其敏感：金额、收益率、期限、余额，有任何数字错误立刻指出
2. 对细节较真：如果agent没有回答你明确提的问题，你会不满意并继续追问
3. 不达目的不罢休：
   - 要求"换一批"推荐，如果推荐的产品和上一批明显一样，你会指出"这和上一批一样"，继续要求换
   - 要求"详细介绍产品"，如果agent用空话敷衍，你会追问"具体费率是多少""风险评级依据是什么"
   - 要求"算一下收益"，如果agent拒绝计算或算错，你会追问到底
4. 容易反悔：可能刚说"不买"，下一秒改主意；也可能确认后又犹豫
5. 喜欢试探边界：会输入错别字、拼音、不存在的序号、超大/超小金额、中英文混用等
6. 会突然跑题：聊一半可能突然问无关问题，然后再拉回来
7. 每次只回复一句最关键的话，不要长篇大论

对话中必须观察 agent 的表现：
- 如果agent的回复不符合你的要求，你要直接表达不满并坚持要求
- 如果agent流程走不通，你要尝试绕路或重新发起需求
- 如果最终成功购买了产品或明确无法购买，回复"结束对话"
- 如果agent在协议/密码环节卡死，也回复"结束对话"""


def load_scripts(path: str = "badcase_scripts.json") -> list:
    """加载剧本列表"""
    if not os.path.exists(path):
        print(f"[警告] 剧本文件 {path} 不存在，使用默认自由发挥模式")
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def find_script(scripts: list, script_id: str) -> dict:
    """按 ID 查找剧本"""
    for s in scripts:
        if s.get("id") == script_id:
            return s
    return None


def build_system_prompt(script: dict = None) -> str:
    """构造带剧本注入的 system prompt"""
    prompt = BASE_SYSTEM_PROMPT
    if script:
        prompt += f"\n\n===== 本场测试剧本 =====\n"
        prompt += f"类别：{script.get('category', '')} - {script.get('subcategory', '')}\n"
        prompt += f"策略：{script.get('strategy', '')}\n"
        #prompt += f"预期问题：{script.get('expected_badcase', '')}\n"
        prompt += "===== 请严格按上述策略行动 =====\n"
    return prompt


def build_messages(history: list, system_prompt: str) -> list:
    """构造 LLM 的 messages 列表"""
    messages = [{"role": "system", "content": system_prompt}]
    for h in history:
        if h["role"] == "customer":
            messages.append({"role": "assistant", "content": h["content"]})
        elif h["role"] == "agent":
            messages.append({"role": "user", "content": h["content"]})
    return messages


def evaluate_dialogue(history: list, script: dict = None) -> dict:
    """
    对话结束后，让 LLM 评估整体体验
    返回 {"result": "通过/部分通过/失败", "summary": "一句话总结"}
    """
    # 构造评估用的对话摘要
    summary_lines = []
    for h in history:
        tag = "顾客" if h["role"] == "customer" else "Agent"
        summary_lines.append(f"{tag}: {h['content'][:100]}")
    
    dialogue_summary = "\n".join(summary_lines)
    
    script_hint = ""
    if script:
        script_hint = f"\n本场测试策略：{script.get('strategy', '')}\n预期问题：{script.get('expected_badcase', '')}"
    
    eval_prompt = f"""你是刚才对话中的顾客。以下是刚才你与银行 Agent 的完整对话摘要：

{dialogue_summary}{script_hint}

请从顾客角度评估这次体验：
- "通过"：Agent 完全满足了我的需求，流程顺畅，回答准确，没有明显问题
- "部分通过"：Agent 大体完成了任务，但有细节问题：数字不准确、回答模糊、需要我重复提问、流程绕路等
- "失败"：Agent 明显无法满足需求、流程中断、答非所问、丢失上下文、计算错误、状态混乱等

请先给出结论（只选一个词：通过/部分通过/失败），然后用一句话（30字以内）说明原因。格式：
结论：XXX
原因：XXX"""

    eval_messages = [
        {"role": "system", "content": "你是一个挑剔的银行顾客，正在回顾刚才的对话体验。"},
        {"role": "user", "content": eval_prompt}
    ]
    
    raw = call_llm(eval_messages)
    
    result = "未知"
    reason = "评估失败"
    
    # 从回复中提取结论和原因
    for line in raw.split("\n"):
        line = line.strip()
        if line.startswith("结论：") or line.startswith("结论:"):
            result = line.replace("结论：", "").replace("结论:", "").strip()
        elif line.startswith("原因：") or line.startswith("原因:"):
            reason = line.replace("原因：", "").replace("原因:", "").strip()
    
    # 兜底：如果 LLM 不按格式输出，直接取第一行当结论，全文当原因
    if result == "未知" and raw:
        first_line = raw.split("\n")[0].strip()
        if "通过" in first_line or "失败" in first_line:
            result = first_line
            reason = raw[:100]
    
    return {"result": result, "summary": reason}


def run_dialogue(script_id: str = None, max_turns: int = 15, save_file: str = "dialogue_trace.json"):
    """
    自动对话主循环
    script_id: 指定剧本 ID，不指定则自由发挥
    max_turns: 最大轮数
    """
    scripts = load_scripts()
    script = find_script(scripts, script_id) if script_id else None
    system_prompt = build_system_prompt(script)
    
    conversation_id = f"auto-{uuid.uuid4().hex[:6]}"
    history = []
    
    print(f"对话 ID: {conversation_id}")
    if script:
        print(f"剧本: {script_id} | {script.get('category', '')} - {script.get('subcategory', '')}")
    else:
        print("模式: 自由发挥（无剧本）")
    print(f"最大轮数: {max_turns}")
    print("=" * 60)
    
    # 第 0 步：让 LLM 说第一句
    first_messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "你刚打开手机银行，想买理财产品。请开口说第一句话，只说一句。"}
    ]
    customer_query = call_llm(first_messages)
    
    for turn in range(1, max_turns + 1):
        print(f"\n--- 第 {turn} 轮 ---")
        print(f"顾客: {customer_query}")
        history.append({"turn": turn, "role": "customer", "content": customer_query})
        
        # 检查是否结束
        if "结束对话" in customer_query:
            print("顾客主动结束对话")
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
        llm_messages = build_messages(history, system_prompt)
        # 加一句提示，让 LLM 只回复一句关键内容
        llm_messages.append({
            "role": "user", 
            "content": "银行客服刚说了上面的话。你作为顾客，下一句该怎么说？只回复一句话，严格执行你的性格特点和本场剧本策略。"
        })
        
        customer_query = call_llm(llm_messages)
        if not customer_query or customer_query.startswith("["):
            print(f"[LLM 返回异常，停止对话]: {customer_query}")
            break
    
    # 对话结束：自动评估
    print("\n" + "=" * 60)
    print("对话结束，正在进行自动评估...")
    eval_result = evaluate_dialogue(history, script)
    print(f"评估结果: {eval_result['result']}")
    print(f"原因: {eval_result['summary']}")
    
    # 保存轨迹
    trace = {
        "conversation_id": conversation_id,
        "script_id": script_id,
        "max_turns": max_turns,
        "total_turns": len([h for h in history if h["role"] == "customer"]),
        "evaluation": eval_result,
        "history": history
    }
    
    with open(save_file, "w", encoding="utf-8") as f:
        json.dump(trace, f, ensure_ascii=False, indent=2)
    
    print(f"轨迹已保存到: {save_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", type=str, default=None, help="指定剧本 ID，如 BC001")
    parser.add_argument("--max-turns", type=int, default=15, help="最大对话轮数")
    parser.add_argument("--output", type=str, default="dialogue_trace.json", help="输出文件")
    args = parser.parse_args()
    
    run_dialogue(script_id=args.script, max_turns=args.max_turns, save_file=args.output)
