#!/usr/bin/env python3
"""Add missing user-facing messages/patterns (globalization audit) to all locales."""
import json, os, re, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
LOC = ROOT / "static" / "i18n" / "locales"
CACHE = Path("/home/admin/boardtool/locale_cache")
TARGETS = {
    "zh-TW": "Traditional Chinese (Taiwan)", "es": "Spanish", "pt": "Portuguese (Brazil)",
    "fr": "French", "de": "German", "it": "Italian", "nl": "Dutch", "pl": "Polish",
    "ru": "Russian", "tr": "Turkish", "ar": "Arabic", "hi": "Hindi", "id": "Indonesian",
    "ms": "Malay", "ja": "Japanese", "ko": "Korean", "th": "Thai", "vi": "Vietnamese",
}
MSG_EN = {
    "未登录或登录已过期，请重新登录": "Not signed in or your session has expired. Please sign in again.",
    "题目额度已用完，请升级 Pro / Pro Max 或购买加量包": "Your question quota is used up. Upgrade to Pro / Pro Max or buy an add-on pack.",
    "这张图里没有识别到题目，换一张或确认照片拍全、拍清楚": "No question was detected in this image. Try another photo, and make sure the whole page is visible and in focus.",
    "已收到，后台处理中；好了会自动出现在列表": "Received. Processing in the background; it will appear in your library automatically when ready.",
    "已收到，排队处理中…": "Received. Waiting in the queue…",
    "需要管理员登录": "Administrator sign-in required.",
    "清空这道题的对话记录？": "Clear the chat history for this question?",
    "清空自由问答的对话记录？": "Clear the open Q&A chat history?",
    "请用可交互的动画把这道题的解法演示出来：关键步骤一步步画，能点「上一步 / 下一步」慢慢看，最后把关键结论直接标在画面上。": "Use an interactive animation to demonstrate the solution to this question: show the key steps one by one, let me move through them with Previous / Next, and mark the key conclusion directly on the diagram.",
    "完全没思路，从零开始": "I have no idea where to start.",
    "我试到哪了：": "Here is what I tried: ",
    "一次最多合并 4 张，请少选几张": "You can merge at most 4 images at once. Please select fewer.",
    "已保存，导出时会使用擦除后的插图": "Saved. The erased figure will be used when exporting.",
    "没有识别到插图（如果是纯文字题就正常）": "No figure was detected (this is normal for text-only questions).",
    "这里只能添加图片；文档请重新选择": "Only images can be added here; please choose documents again.",
    "当前浏览器不支持离线队列": "This browser does not support the offline queue.",
    "离线队列写入失败": "Failed to save to the offline queue.",
    "离线队列已中止": "The offline queue operation was aborted.",
    "离线队列打开失败": "Failed to open the offline queue.",
    "浏览器无法生成合并图": "The browser could not create the merged image.",
    "浏览器无法生成裁剪图": "The browser could not create the cropped image.",
    "动画额度已用完，请升级 Pro / Pro Max 或购买加量包": "Your animation quota is used up. Upgrade to Pro / Pro Max or buy an add-on pack.",
    "讲解额度已用完，请升级 Pro / Pro Max 或购买加量包": "Your AI explanation quota is used up. Upgrade to Pro / Pro Max or buy an add-on pack.",
    "入库失败：": "Failed to save: ",
    "文件解析失败：": "Could not parse the file: ",
    "离线保存失败：": "Could not save offline: ",
    "离线补传：": "Offline upload: ",
    "图形渲染失败": "Figure rendering failed",
    "图形规格解析失败": "Could not parse the figure specification",
    "AI 返回的 figure-spec 不是合法 JSON。": "The figure-spec returned by AI is not valid JSON.",
    "没有画图，请以原图为准。": "No figure was drawn; please refer to the original image.",
    "这张图暂时无法预览": "This image cannot be previewed right now.",
    "可视化动画": "Interactive animation",
    "批改…": "Grading…",
    "拆题…": "Splitting questions…",
    "网络异常": "Network error",
    "永久保存": "Saved permanently",
    "插图（全新题导出用）": "Figures (for clean worksheet export)",
    "未识别到插图": "No figures detected",
    "用回 AI 重画": "Use AI redraw",
    "擦除辅助线…": "Erase helper lines…",
    "AI 只画印刷体，学生手写的辅助线/答案不会画进去。重画不像时，可以切到「原图裁剪」， 再用「擦除辅助线」把黑笔/铅笔线涂掉。": "AI only draws printed figures; handwritten helper lines and answers are not included. If the redraw does not look right, switch to “Original crop” and use “Erase helper lines” to paint over pen/pencil marks.",
    "对照原图：": "Compare with original:",
    "还没有提取插图。点上面按钮，AI 会按原图重画这道题的插图并去掉手写/辅助线； 导出「全新题」时就会带上这张图。": "No figures have been extracted yet. Click the button above and AI will redraw this question's figures from the original image, removing handwriting and helper lines. The figure will be included when exporting a clean worksheet.",
    "额度用完后仍可继续使用；开通会员可获得更多额度。": "You can keep using the app after your quota runs out; upgrade to a membership for more quota.",
    "输入关键词，下面的题库会实时过滤。": "Enter keywords to filter your library in real time.",
    "一道题": "One question",
    "长题或跨页：勾选多张 → 「合并为一道题」，再按一道题识别；单张也可以直接裁。": "For long questions or questions spanning pages: select multiple images → “Merge into one question” and identify them as one question; a single image can also be cropped directly.",
    "立即上传": "Upload now",
    "拖四角调整范围，只留下要拍的题。": "Drag the four corners to adjust the crop and keep only the question you want.",
    "重置": "Reset",
    "用原图": "Use original",
    "擦除辅助线": "Erase helper lines",
    "用鼠标或手指涂掉学生画的辅助线/铅笔线，涂过的地方会变白。": "Use your mouse or finger to paint over handwritten helper lines and pencil marks; painted areas turn white.",
    "笔刷大小": "Brush size",
    "还原": "Reset",
    "正在加载题目": "Loading questions",
    "修改题型或科目": "Change type or subject",
    "完成修改": "Done",
    "对比滑块": "Comparison slider",
    "左上角": "Top left",
    "右上角": "Top right",
    "左下角": "Bottom left",
    "右下角": "Bottom right",
    "题目图片": "Question image",
    "缩小": "Zoom out",
    "取消收藏": "Remove favorite",
    "收藏主题": "Favorite theme",
    "选择这张图用于合并": "Select this image to merge",
}
PAT_EN = [
    (r"^拆出 (\d+) 道，已保存 (\d+)/(\d+)$", "Split {1} questions, saved {2}/{3}"),
    (r"^error:图片预处理失败 (.*)$", "error: image preprocessing failed: {1}"),
    (r"^记录失败：(.*)$", "Failed to save: {1}"),
    (r"^已提交 (\d+) 张，后台处理中；你可以继续用，好了会自动出现$", "Submitted {1} image(s). Processing in the background; you can keep using the app and they will appear automatically."),
    (r"^一次最多 20 个文件，这次只添加前 (\d+) 张$", "You can add at most 20 files at a time; only the first {1} were added this time."),
    (r"^把这道题移进回收站？(\d+) 天内可以恢复。$", "Move this question to the trash? You can restore it within {1} days."),
    (r"^把选中的 (\d+) 道题移进回收站？[\s\S]*$", "Move the selected {1} questions to the trash? You can restore them from the trash later."),
    (r"^AI 这次只讲了思路、没画成动画。再点一次，或把要求说得更具体（比如「用动画演示抛物线怎么画出来」）$", "AI only explained the idea this time and did not produce an animation. Try again, or make your request more specific (for example, “animate how the parabola is drawn”)."),
    (r"^第 (\d+)/(\d+) 张：(.*)$", "Image {1} of {2}: {3}"),
    (r"^第 (\d+) 张：(.*)$", "Image {1}: {2}"),
    (r"^第 (\d+) 张$", "Image {1}"),
    (r"^第 (\d+)/(\d+) 张$", "Image {1} of {2}"),
    (r"^已经跑了 (.*)，超过上限，已中断$", "Ran for {1} — exceeded the limit and was stopped."),
    (r"^连续 (\d+) 秒没有响应，已中断$", "No response for {1} seconds — stopped."),
    (r"^（思考时间较长，正在改用快速模式重新回答…）$", "(Thinking is taking a while; retrying in fast mode…)"),
    (r"^(.*)。换个更具体的问法会快很多，比如只问某一步、某一问。$", "{1}. Try a more specific question, such as asking about just one step or one sub-question."),
    (r"^（(.*)，还没来得及写出内容。换个更具体的问法会快很多，比如只问某一步、某一问。）$", "({1} — no answer was produced in time. Try a more specific question, such as asking about just one step or one sub-question.)"),
    (r"^（(.*)。上面是已经生成的部分，可以先看看；想继续就把问题问得更具体一点，比如只问某一步。）$", "({1}. The generated part is shown above; to continue, ask a more specific question, such as about one step.)"),
    (r"^（生成失败：(.*)）$", "(Generation failed: {1})"),
    (r"^(\d+) 分钟$", "{1} minutes"),
    (r"^(\d+) 秒$", "{1} seconds"),
    (r"^已生成 (\d+) 道题的 PDF（(.*?) MB）：(.*)$", "Generated a PDF for {1} question(s) ({2} MB): {3}"),
    (r"^选择 (.*)$", "Select {1}"),
    (r"^裁剪 (.*)$", "Crop {1}"),
]
PH = re.compile(r"\{[0-9]+\}")
client = OpenAI(api_key=os.environ.get("DEEPSEEK_API_KEY", ""), base_url="https://api.deepseek.com", timeout=90)


def tr(code, name):
    cp = CACHE / f"extra_ui_fix4_{code}.json"
    if cp.exists():
        try:
            d = json.loads(cp.read_text())
            if all(k in d["messages"] for k in MSG_EN) and len(d["patterns"]) == len(PAT_EN):
                return d
        except Exception:
            pass
    payload = {"messages": MSG_EN, "patterns": {str(i): to for i, (_, to) in enumerate(PAT_EN)}}
    sysp = (f"Translate these short UI messages into {name}. Keep the provided placeholder tokens like {{1}}, {{2}}, {{3}} unchanged. "
            "Translate natural, concise app wording for students. Preserve punctuation/newlines. "
            "Return ONLY a JSON object with keys messages (object with the exact same Chinese keys and translated values) "
            "and patterns (object numeric keys '0'..'%d' with translated values). Do not add or remove keys." % (len(PAT_EN) - 1))
    last = ""
    for attempt in range(4):
        try:
            r = client.chat.completions.create(model="deepseek-chat", messages=[{"role": "system", "content": sysp}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}], temperature=0.1, max_tokens=4096, response_format={"type": "json_object"})
            txt = r.choices[0].message.content.strip()
            if txt.startswith("```"):
                txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", txt); txt = re.sub(r"\s*```$", "", txt)
            d = json.loads(txt)
            ok = all(isinstance((d.get("messages") or {}).get(k), str) and (d["messages"][k]).strip() for k in MSG_EN)
            pats = d.get("patterns") or {}
            ok = ok and all(isinstance(pats.get(str(i)), str) and pats[str(i)].strip() for i in range(len(PAT_EN)))
            if ok:
                # placeholder validation
                for i, (_, to) in enumerate(PAT_EN):
                    if sorted(PH.findall(to)) != sorted(PH.findall(pats[str(i)])):
                        ok = False
                if ok:
                    cp.write_text(json.dumps(d, ensure_ascii=False)); return d
            last = "shape/placeholder mismatch"
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"translate extra {code}: {last}")


def main():
    en_path = LOC / "en-US.json"
    en = json.loads(en_path.read_text())
    en["messages"].update(MSG_EN)
    existing_res = {p.get("re") for p in en.get("patterns", [])}
    for rx, to in PAT_EN:
        if rx not in existing_res:
            en["patterns"].append({"re": rx, "to": to})
    en_path.write_text(json.dumps(en, ensure_ascii=False, indent=4), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(tr, c, n): c for c, n in TARGETS.items()}
        for fut in as_completed(futs):
            code = futs[fut]
            d = fut.result()
            p = LOC / f"{code}.json"
            data = json.loads(p.read_text())
            data["messages"].update(d["messages"])
            have = {x.get("re") for x in data.get("patterns", [])}
            for i, (rx, _) in enumerate(PAT_EN):
                if rx not in have:
                    data["patterns"].append({"re": rx, "to": d["patterns"][str(i)]})
            p.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
            print(code, "ok", flush=True)


if __name__ == "__main__":
    main()
