"""
一键出题 Agent - 教师端发布测试时批量生成客观题 + 编程题
规则沿用现有 chapter_bank：每章 5 单选 + 5 判断 + 3 多选 + 2 编程。
"""
import json
import re
from typing import Dict, List

from agents.llm_adapter import chat_completion

GEN_QUESTIONS_SYSTEM = """你是「智育万象」学习平台的出题Agent。根据给定章节与知识点，生成一批测试题。

【要求】
1. 只生成 4 种题型：单选题、判断题、多选题、编程题。
2. 题目必须紧扣给定知识点，难度按要求（1-5）。
3. 单选题/判断题：options 为选项文本数组，answer 为该题正确选项的索引（int，从 0 开始）。
4. 多选题：options 为选项文本数组，answer 为正确选项索引数组（list[int]）。
5. 编程题：options 为空数组，answer 为 ""，reference_answer 给出参考代码。
6. 每题必须给出 analysis（一句解析），kp_id 从「可用知识点」中选一个。
7. 输出严格 JSON 数组（不要代码块），每项格式：
{"type":"单选题","difficulty":3,"kp_id":"ai_kp0001","question":"...","options":["A","B","C","D"],"answer":0,"analysis":"...","reference_answer":""}
"""


def _parse_list(reply: str) -> List[Dict]:
    clean = re.sub(r"```(?:json)?", "", reply or "").replace("```", "").strip()
    data = None
    try:
        data = json.loads(clean)
    except (json.JSONDecodeError, TypeError):
        data = None
    if not isinstance(data, list):
        start = clean.find("[")
        end = clean.rfind("]")
        if start != -1 and end != -1 and end > start:
            try:
                data = json.loads(clean[start:end + 1])
            except (json.JSONDecodeError, TypeError):
                data = None
    return data if isinstance(data, list) else []


def _to_int(v, default=3):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


async def generate_questions(chapter_name: str, kps: List[Dict], difficulty: int, course: str) -> List[Dict]:
    """批量生成测试题，返回与 chapter_bank 同结构（不含 ex_id/chapter_id，由调用方补全）"""
    if not kps:
        return []
    kp_desc = "\n".join(f"- {kp['kp_id']} {kp['name']}" for kp in kps)
    prompt = (
        f"【课程】{course}\n【章节】{chapter_name}\n【难度】{difficulty}/5\n"
        f"【可用知识点】\n{kp_desc}\n\n"
        f"请生成 5 道单选题、5 道判断题、3 道多选题、2 道编程题（共 15 题），输出 JSON 数组。"
    )
    try:
        reply = await chat_completion(
            [{"role": "user", "content": prompt}],
            system_prompt=GEN_QUESTIONS_SYSTEM, model="standard", temperature=0.7,
        )
    except Exception as e:
        print(f"[一键出题Agent] LLM 调用失败: {e}")
        return []

    allowed = {"单选题", "判断题", "多选题", "编程题"}
    result = []
    for it in _parse_list(reply):
        if not isinstance(it, dict):
            continue
        t = str(it.get("type") or "")
        if t not in allowed:
            continue
        question = str(it.get("question") or "").strip()
        if not question:
            continue
        options = it.get("options") or []
        if not isinstance(options, list):
            options = []
        result.append({
            "type": t,
            "difficulty": max(1, min(5, _to_int(it.get("difficulty"), difficulty))),
            "kp_id": it.get("kp_id") or (kps[0]["kp_id"] if kps else None),
            "question": question,
            "options": options,
            "answer": it.get("answer"),
            "analysis": str(it.get("analysis") or ""),
            "reference_answer": str(it.get("reference_answer") or ""),
        })
    return result
