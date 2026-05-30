#!/usr/bin/env python3
"""
将批量测试生成的 JSON 轨迹文件批量转为 Markdown 报告

用法:
    python trace_to_markdown.py --json batch_result_20260528_143022.json [--output-dir md_reports/]
    python trace_to_markdown.py --trace-dir results/ [--output-dir md_reports/]

两种模式:
    1. 从 batch_runner 生成的汇总 JSON 提取所有 trace_file 路径，批量转换
    2. 直接扫描某个目录下所有 trace_*.json 文件，批量转换
"""

import json
import os
import argparse
from pathlib import Path
from datetime import datetime


def turn_to_markdown(turn: dict) -> str:
    """单轮对话转 Markdown 片段"""
    role = turn.get("role", "unknown")
    content = turn.get("content", "")
    turn_num = turn.get("turn", "?")
    
    icon = "👤" if role == "customer" else "🤖" if role == "agent" else "❓"
    tag = "顾客" if role == "customer" else "Agent"
    
    # 如果是错误，加醒目标注
    error_marker = "⚠️ **" if "[错误]" in str(content) else ""
    error_end = "**" if "[错误]" in str(content) else ""
    
    md = f"""---

### 第 {turn_num} 轮 · {icon} {tag}

{error_marker}{content}{error_end}
"""
    return md


def trace_to_markdown(trace_data: dict, script_info: dict = None) -> str:
    """单条轨迹完整转 Markdown"""
    
    conversation_id = trace_data.get("conversation_id", "unknown")
    script_id = trace_data.get("script_id", "未知")
    total_turns = trace_data.get("total_turns", 0)
    eval_info = trace_data.get("evaluation", {})
    result = eval_info.get("result", "未知")
    reason = eval_info.get("summary", "")
    history = trace_data.get("history", [])
    
    # 结果颜色标签
    result_badge = "🟢 通过" if result == "通过" else "🟡 部分通过" if result == "部分通过" else "🔴 失败" if result == "失败" else "⚪ 未知"
    
    # 如果有剧本信息，补充策略和预期
    strategy = script_info.get("strategy", "") if script_info else ""
    expected = script_info.get("expected_badcase", "") if script_info else ""
    category = script_info.get("category", "") if script_info else ""
    subcategory = script_info.get("subcategory", "") if script_info else ""
    
    # 构建对话部分
    dialogue_parts = []
    for h in history:
        dialogue_parts.append(turn_to_markdown(h))
    
    dialogue_md = "\n".join(dialogue_parts) if dialogue_parts else "_（无对话记录）_"
    
    # 组装完整 Markdown
    md = f"""# 📋 对话轨迹报告 · `{script_id}`

> 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
> 对话 ID: `{conversation_id}`

## 📊 概览

| 项目 | 内容 |
|------|------|
| 剧本 ID | `{script_id}` |
| 类别 | {category} - {subcategory} |
| 评估结果 | **{result_badge}** |
| 评估原因 | {reason} |
| 对话轮数 | {total_turns} |

## 🎯 测试策略

{strategy}

## 🔍 预期问题

{expected}

## 💬 完整对话

{dialogue_md}

---

*报告结束*
"""
    return md


def batch_json_to_markdown(batch_json_path: str, output_dir: str = "md_reports"):
    """从 batch_runner 汇总 JSON 批量生成 Markdown"""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    
    with open(batch_json_path, "r", encoding="utf-8") as f:
        batch = json.load(f)
    
    results = batch.get("results", [])
    meta = batch.get("meta", {})
    timestamp = meta.get("timestamp", "unknown")
    total = len(results)
    
    summary_rows = []
    
    for idx, record in enumerate(results, 1):
        script_id = record.get("script_id", "unknown")
        trace = record.get("trace", {})
        
        # script_info 从 record 中提取
        script_info = {
            "category": record.get("category", ""),
            "subcategory": record.get("subcategory", ""),
            "strategy": record.get("strategy", ""),
            "expected_badcase": record.get("expected_badcase", "")
        }
        
        md = trace_to_markdown(trace, script_info)
        md_path = out_dir / f"{script_id}_{timestamp}.md"
        
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md)
        
        result = record.get("result", "未知")
        reason = record.get("reason", "")
        total_turns = record.get("total_turns", 0)
        error_flag = record.get("error_in_dialogue", False)
        
        badge = "🟢" if result == "通过" else "🟡" if result == "部分通过" else "🔴" if result == "失败" else "⚪"
        
        summary_rows.append({
            "index": idx,
            "script_id": script_id,
            "result_badge": badge,
            "result": result,
            "turns": total_turns,
            "error": "是" if error_flag else "否",
            "reason": reason[:80],
            "file": str(md_path.name)
        })
        
        print(f"[{idx}/{total}] 已生成: {md_path.name}")
    
    # 生成汇总索引页
    index_lines = [
        f"# 📑 批量测试 Markdown 汇总",
        f"",
        f"- 批次时间戳: `{timestamp}`",
        f"- 总剧本数: {total}",
        f"- 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"",
        f"## 📊 结果总览",
        f"",
        f"| 序号 | 剧本 | 结果 | 轮数 | 中断 | 原因摘要 | 文件 |",
        f"|------|------|------|------|------|----------|------|"
    ]
    
    for row in summary_rows:
        index_lines.append(
            f"| {row['index']} | `{row['script_id']}` | {row['result_badge']} {row['result']} | {row['turns']} | {row['error']} | {row['reason']} | [{row['file']}]({row['file']}) |"
        )
    
    # 分类统计
    passed = sum(1 for r in summary_rows if r["result"] == "通过")
    partial = sum(1 for r in summary_rows if r["result"] == "部分通过")
    failed = sum(1 for r in summary_rows if r["result"] == "失败")
    unknown = total - passed - partial - failed
    
    index_lines.extend([
        f"",
        f"## 📈 统计",
        f"",
        f"- 🟢 通过: {passed}",
        f"- 🟡 部分通过: {partial}",
        f"- 🔴 失败: {failed}",
        f"- ⚪ 未知/异常: {unknown}",
        f"",
        f"---",
        f"",
        f"*自动由 trace_to_markdown.py 生成*"
    ])
    
    index_path = out_dir / f"index_{timestamp}.md"
    with open(index_path, "w", encoding="utf-8") as f:
        f.write("\n".join(index_lines))
    
    print(f"\n✅ 汇总索引已生成: {index_path}")
    print(f"📁 Markdown 报告目录: {out_dir.resolve()}")
    print(f"📊 通过: {passed} | 部分通过: {partial} | 失败: {failed} | 未知: {unknown}")


def trace_dir_to_markdown(trace_dir: str, output_dir: str = "md_reports"):
    """扫描目录下所有 trace_*.json，逐个转 Markdown"""
    trace_path = Path(trace_dir)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    
    trace_files = sorted(trace_path.glob("trace_*.json"))
    total = len(trace_files)
    
    print(f"在 {trace_dir} 找到 {total} 条轨迹文件")
    
    for idx, tf in enumerate(trace_files, 1):
        with open(tf, "r", encoding="utf-8") as f:
            trace = json.load(f)
        
        script_id = trace.get("script_id", tf.stem.replace("trace_", "").rsplit("_", 1)[0])
        md = trace_to_markdown(trace)
        md_path = out_dir / f"{tf.stem}.md"
        
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md)
        
        print(f"[{idx}/{total}] {tf.name} → {md_path.name}")
    
    print(f"\n✅ 全部转换完成，输出目录: {out_dir.resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="轨迹转 Markdown 报告")
    parser.add_argument("--json", type=str, default=None, help="batch_runner 生成的汇总 JSON 文件路径")
    parser.add_argument("--trace-dir", type=str, default=None, help="扫描目录下所有 trace_*.json")
    parser.add_argument("--output-dir", type=str, default="md_reports", help="Markdown 输出目录")
    args = parser.parse_args()
    
    if args.json:
        batch_json_to_markdown(args.json, args.output_dir)
    elif args.trace_dir:
        trace_dir_to_markdown(args.trace_dir, args.output_dir)
    else:
        print("请指定 --json 或 --trace-dir 参数")
        print("示例:")
        print("  python trace_to_markdown.py --json results/batch_result_20260528_143022.json")
        print("  python trace_to_markdown.py --trace-dir results/")
