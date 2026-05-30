#!/usr/bin/env python3
"""
批量 Badcase 测试脚本
依次跑完 badcase_scripts.json 中所有剧本，结果保存 JSON + CSV（带时间戳）

用法:
    python batch_runner.py [--scripts badcase_scripts.json] [--max-turns 15] [--output-dir results/]
"""

import json
import csv
import os
import sys
import argparse
from datetime import datetime
from pathlib import Path

# 从 auto_dialogue 导入核心函数
from auto_dialogue import run_dialogue


def load_scripts(path: str) -> list:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def run_batch(scripts_path: str = "badcase_scripts.json", max_turns: int = 15, output_dir: str = "results"):
    scripts = load_scripts(scripts_path)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 创建输出目录
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    
    json_file = out_dir / f"batch_result_{timestamp}.json"
    csv_file = out_dir / f"batch_result_{timestamp}.csv"
    
    all_results = []
    csv_rows = []
    
    total = len(scripts)
    print(f"共 {total} 条剧本，开始批量测试...")
    print("=" * 70)
    
    for idx, script in enumerate(scripts, 1):
        script_id = script.get("id", "unknown")
        category = script.get("category", "")
        subcategory = script.get("subcategory", "")
        strategy = script.get("strategy", "")[:200]  # 摘要
        
        print(f"\n[{idx}/{total}] 测试剧本: {script_id} | {category} - {subcategory}")
        
        # 单条轨迹文件
        single_trace_file = out_dir / f"trace_{script_id}_{timestamp}.json"
        
        try:
            # 调用 auto_dialogue.run_dialogue，但不让它自己保存，我们手动收集
            # run_dialogue 内部会调 API，结束后返回或保存到文件
            # 由于 run_dialogue 已封装好，我们直接调用并传参让它保存到临时路径
            run_dialogue(
                script_id=script_id,
                max_turns=max_turns,
                save_file=str(single_trace_file)
            )
            
            # 读取单条轨迹
            with open(single_trace_file, "r", encoding="utf-8") as f:
                trace = json.load(f)
            
            eval_result = trace.get("evaluation", {})
            result = eval_result.get("result", "未知")
            reason = eval_result.get("summary", "")
            total_turns = trace.get("total_turns", 0)
            error_flag = any("[错误]" in h.get("content", "") for h in trace.get("history", []))
            
            status = "✅ 通过" if result == "通过" else "⚠️ 部分通过" if result == "部分通过" else "❌ 失败" if result == "失败" else "❓ 未知"
            
            print(f"  结果: {status} | 轮数: {total_turns} | {reason[:60]}")
            
            record = {
                "script_id": script_id,
                "category": category,
                "subcategory": subcategory,
                "strategy": strategy,
                "expected_badcase": script.get("expected_badcase", ""),
                "result": result,
                "reason": reason,
                "total_turns": total_turns,
                "error_in_dialogue": error_flag,
                "trace_file": str(single_trace_file),
                "trace": trace
            }
            
        except Exception as e:
            print(f"  结果: ❌ 异常 | {str(e)[:80]}")
            record = {
                "script_id": script_id,
                "category": category,
                "subcategory": subcategory,
                "strategy": strategy,
                "expected_badcase": script.get("expected_badcase", ""),
                "result": "异常",
                "reason": str(e),
                "total_turns": 0,
                "error_in_dialogue": True,
                "trace_file": "",
                "trace": {}
            }
        
        all_results.append(record)
        
        # CSV 行（不含完整 trace 避免过大）
        csv_rows.append({
            "剧本ID": record["script_id"],
            "类别": record["category"],
            "子类别": record["subcategory"],
            "评估结果": record["result"],
            "原因摘要": record["reason"],
            "对话轮数": record["total_turns"],
            "对话中断": "是" if record["error_in_dialogue"] else "否",
            "预期问题": record["expected_badcase"],
            "策略摘要": record["strategy"],
            "轨迹文件": record["trace_file"]
        })
    
    # 保存 JSON（含完整轨迹）
    with open(json_file, "w", encoding="utf-8") as f:
        json.dump({
            "meta": {
                "timestamp": timestamp,
                "total_scripts": total,
                "max_turns": max_turns,
                "scripts_file": scripts_path
            },
            "results": all_results
        }, f, ensure_ascii=False, indent=2)
    
    # 保存 CSV（摘要表格，方便筛选）
    fieldnames = ["剧本ID", "类别", "子类别", "评估结果", "原因摘要", "对话轮数", "对话中断", "预期问题", "策略摘要", "轨迹文件"]
    with open(csv_file, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)
    
    # 统计
    passed = sum(1 for r in all_results if r["result"] == "通过")
    partial = sum(1 for r in all_results if r["result"] == "部分通过")
    failed = sum(1 for r in all_results if r["result"] == "失败")
    unknown = total - passed - partial - failed
    
    print("\n" + "=" * 70)
    print("批量测试完成")
    print(f"  通过: {passed} | 部分通过: {partial} | 失败: {failed} | 未知/异常: {unknown}")
    print(f"  JSON 结果: {json_file}")
    print(f"  CSV 摘要:  {csv_file}")
    print(f"  单条轨迹: {out_dir}/trace_{{ID}}_{timestamp}.json")
    print("=" * 70)
    
    return str(json_file), str(csv_file)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="批量 Badcase 测试")
    parser.add_argument("--scripts", type=str, default="badcase_scripts.json", help="剧本文件路径")
    parser.add_argument("--max-turns", type=int, default=15, help="每剧本最大对话轮数")
    parser.add_argument("--output-dir", type=str, default="results", help="输出目录")
    args = parser.parse_args()
    
    run_batch(
        scripts_path=args.scripts,
        max_turns=args.max_turns,
        output_dir=args.output_dir
    )
