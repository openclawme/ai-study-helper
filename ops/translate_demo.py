#!/usr/bin/env python3
"""Generate localized demo questions + chat for Store screenshots (20 languages)."""
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ops" / "store_demo_20.json"
CACHE = Path(os.environ.get("GCL_LOCALE_CACHE", "/home/admin/boardtool/locale_cache"))
CACHE.mkdir(parents=True, exist_ok=True)

TARGETS = {
    "zh-TW": "Traditional Chinese (Taiwan)", "es": "Spanish", "pt": "Portuguese (Brazil)",
    "fr": "French", "de": "German", "it": "Italian", "nl": "Dutch",
    "pl": "Polish", "ru": "Russian", "tr": "Turkish", "ar": "Arabic",
    "hi": "Hindi", "id": "Indonesian", "ms": "Malay", "ja": "Japanese",
    "ko": "Korean", "th": "Thai", "vi": "Vietnamese",
}

EN = {
  "questions": [
    {"subject": "数学", "tag": "Mathematics – Quadratic functions", "title": "Find the vertex and axis of symmetry of y = x² − 2x − 3.",
     "clean_text": "Find the vertex and the axis of symmetry of the quadratic function $y=x^2-2x-3$.",
     "analysis": "The student completed the square incorrectly by absorbing $-3$ into the square. Start from $y=(x-1)^2-4$ and read the vertex directly."},
    {"subject": "物理", "tag": "Physics – Series circuits", "title": "Two resistors in series across a 6 V supply — find the current.",
     "clean_text": "Two resistors of $2\\Omega$ and $4\\Omega$ are connected in series across a $6\\text{V}$ supply. Find the current in the circuit.",
     "analysis": "The student added the resistances but divided the voltage by only one resistor. Total resistance is $R_1+R_2=6\\Omega$, so $I=U/R=1\\text{A}$."},
    {"subject": "英语", "tag": "English – Cloze test", "title": "The teacher asked us to ___ the text aloud.",
     "clean_text": "The teacher asked us to ___ the text aloud.\nA. read  B. reading  C. reads  D. to read",
     "analysis": "After 'ask somebody to do something' the bare infinitive is required, so the correct choice is A. read."},
    {"subject": "历史", "tag": "History – Industrial Revolution", "title": "Explain two main causes of the Industrial Revolution.",
     "clean_text": "Explain two main causes of the Industrial Revolution in Britain.",
     "analysis": "A strong answer connects abundant coal and iron, capital from trade, agricultural productivity, and stable institutions. The student listed only inventions without explaining causes."},
    {"subject": "生物", "tag": "Biology – Photosynthesis and respiration", "title": "How are photosynthesis and cellular respiration connected?",
     "clean_text": "Explain how photosynthesis and cellular respiration are connected in an ecosystem.",
     "analysis": "The student described both processes separately but missed that the products of one are the reactants of the other. Link oxygen, carbon dioxide, and glucose explicitly."},
  ],
  "chat": {
    "user": "I don't know where to start.",
    "assistant": "No problem — let's take one small step. Look at $y=x^2-2x-3$. What do you get if you complete the square as $(x-1)^2-4$? Which point does that form reveal? Tell me what you notice and I'll guide you to the next step."
  }
}

ZH = {
  "questions": [
    {"subject": "数学", "tag": "数学-二次函数", "title": "已知抛物线 y=x²-2x-3，求顶点坐标与对称轴。",
     "clean_text": "已知抛物线 $y=x^2-2x-3$，求顶点坐标与对称轴。",
     "analysis": "配方时把 $-3$ 直接并进了完全平方。应先配成 $y=(x-1)^2-4$，再读顶点 $(1,-4)$ 与对称轴 $x=1$。"},
    {"subject": "物理", "tag": "物理-串联电路", "title": "两个电阻串联接在 6V 电源上，求电流。",
     "clean_text": "两个阻值分别为 $2\\Omega$ 和 $4\\Omega$ 的电阻串联接在 $6\\text{V}$ 电源上，求电路中的电流。",
     "analysis": "学生把电阻相加后却只除以了一个电阻。总电阻 $R=2+4=6\\Omega$，所以 $I=U/R=1\\text{A}$。"},
    {"subject": "英语", "tag": "英语-完形填空", "title": "The teacher asked us to ___ the text aloud.",
     "clean_text": "The teacher asked us to ___ the text aloud.\nA. read  B. reading  C. reads  D. to read",
     "analysis": "ask somebody to do something 后接动词原形，所以选 A. read。"},
    {"subject": "历史", "tag": "历史-工业革命", "title": "说明工业革命发生的主要原因（两点）。",
     "clean_text": "说明英国工业革命发生的主要原因（两点）。",
     "analysis": "应联系煤铁资源丰富、海外贸易积累资本、农业生产力提高与制度稳定等因素；学生只罗列发明，没有分析原因。"},
    {"subject": "道法", "tag": "道法-公民权利与义务", "title": "公民的权利与义务有什么关系？",
     "clean_text": "结合实例说明公民的权利与义务之间的关系。",
     "analysis": "学生只写了权利，没有说明权利义务相统一。应从两者相互依存、相互促进的角度作答，并举一个具体例子。"},
  ],
  "chat": {
    "user": "我不知道从哪里开始。",
    "assistant": "没关系，我们先走一小步。看 $y=x^2-2x-3$，如果把它配方写成 $(x-1)^2-4$，这个形式能直接看出哪个点的坐标？说说你发现了什么，我再带你走下一步。"
  }
}

client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
                base_url="https://api.deepseek.com", timeout=90)
MODEL = os.environ.get("GCL_TRANSLATE_MODEL", "deepseek-chat")


def translate(code, lang_name):
    cpath = CACHE / f"demo_{code}.json"
    if cpath.exists():
        try:
            d = json.loads(cpath.read_text(encoding="utf-8"))
            if all(k in d for k in EN):
                return d
        except Exception:
            pass
    sys_prompt = (
        f"You localize demo study-app content into {lang_name}. "
        "Translate every natural-language field of this JSON into natural, student-friendly wording for the target language. "
        "Keep subject field values EXACTLY unchanged (they are internal keys like 数学/物理/英语/历史/生物). "
        "Keep tag subject prefix aligned with localized subject names; keep math LaTeX (e.g. $...$) and answer choices unchanged. "
        "Preserve the JSON structure exactly: questions is an array of 5 objects with fields subject, tag, title, clean_text, analysis; "
        "chat has user and assistant. Return ONLY the JSON object."
    )
    last = ""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": sys_prompt},
                          {"role": "user", "content": json.dumps(EN, ensure_ascii=False)}],
                temperature=0.15, max_tokens=4096, response_format={"type": "json_object"},
            )
            txt = r.choices[0].message.content.strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt)
                txt = re.sub(r"\s*```$", "", txt)
            d = json.loads(txt)
            if (isinstance(d.get("questions"), list) and len(d["questions"]) == 5
                    and isinstance(d.get("chat"), dict)):
                for i, q in enumerate(d["questions"]):
                    q["subject"] = EN["questions"][i]["subject"]
                    if isinstance(q.get("tag"), str) and not re.match(r"^[^-－—]+\s*[-－—]", q["tag"]):
                        q["tag"] = EN["questions"][i]["tag"]
                cpath.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
                return d
            last = "shape mismatch"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"demo translation {code} failed: {last}")


def main():
    result = {"zh-CN": ZH, "en-US": EN}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(translate, c, n): c for c, n in TARGETS.items()}
        for fut in as_completed(futs):
            code = futs[fut]
            result[code] = fut.result()
            print(f"[{code}] ok", flush=True)
    # ensure subject keys stay in canonical set
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
