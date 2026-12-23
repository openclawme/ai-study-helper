# Microsoft Store Listing · 中英双语

> 一个 MSIX 包，中文 / English 两套 listing。应用内语言由右上角 `EN / 中文` 切换。
> 包内显示名称：中文 **我的AI错题本**（短名 **AI错题本**），English **My AI Error Notebook**（短名 **AI Error Notebook**）。

## 应用名称

- 中文：**我的AI错题本**
- English: **My AI Error Notebook**

## 简短描述

**中文**  
拍照整理错题和经典题，AI 不直接给答案，按天复习，导出空白全新题和原图打印卷。

**English**  
Snap mistakes and model questions, get step-by-step AI coaching, review on schedule, and export clean A4 worksheets or original photos.

## 详细描述

### 中文

我的AI错题本面向初三学生：拍照或上传 PDF / Word / 文本，自动拆成一道一道题，去红笔、保留原图。AI 不直接给答案，而是先问后答、一步一步讲到懂；还支持同考点变式题和可交互动画演示。错题和经典题放在同一个题库里，按 1/3/7/16/35 天安排复习。

导出支持「全新题」（纯文本 + 按原图重画的插图，空白无手写、无辅助线，公式排版清晰）、「原始照片」「去红笔卷」「对照卷」，还可以附上变式题和原图答案页。

主要功能：

- 拍照 / PDF / Word / 文本录入，自动拆题
- 去红笔、保留原图，生成纯净题
- AI 先问后答、分步讲解、变式题、动画演示
- 全新题导出：KaTeX 公式排版 + 插图按原图重画 / 原图裁剪擦除
- 原始照片、去红笔卷、对照卷导出
- 今天该复习、间隔复习、回收站
- 账号数据隔离、账号注销、隐私政策

### English

My AI Error Notebook is built for lower-secondary students. Snap a photo or upload a PDF, Word file, or text; the app splits the paper into individual questions, removes red-pen marks, and keeps the original. Instead of dumping answers, AI asks what you have tried and guides you step by step, with practice variants and interactive animated walkthroughs. Mistakes and model questions live in one library, with reviews scheduled at 1/3/7/16/35 days.

Export a clean blank worksheet (re-typeset text with math formulas and figures redrawn from the original, with handwriting and helper lines removed), the original photo, red-pen-cleaned pages, or side-by-side comparisons, optionally with variants and an original-image answer page.

Features:

- Photo / PDF / Word / text input with automatic question splitting
- Red-pen removal, original image preserved, clean question view
- Guided AI explanations, practice variants, and animated walkthroughs
- Clean worksheet export: KaTeX math typesetting plus figures redrawn from the original or cropped and erased
- Original photo, red-pen-cleaned, and comparison exports
- Due-today review, spaced repetition, and recycle bin
- Per-account data isolation, account deletion, and privacy policy

## 分类

Education

## 关键词

- 中文：错题本, 经典题, AI 错题本, 初中, 中考, 复习, 错题打印
- English: error notebook, mistake notebook, AI tutor, exam review, spaced repetition, study helper, worksheet export

## 截图（1366×768）

目录：`/home/admin/boardtool/storepkg/submission_20261216/screenshots/`

中文（`zh`）：

1. 首页 / 题库与今日书桌 — `store-01-home-zh.png`
2. 题目详情：原图与纯净题对照 — `store-02-detail-zh.png`
3. 纯净题与全新题插图 — `store-03-clean-zh.png`
4. 导出弹窗：全新题 / 原始照片等选项 — `store-04-export-zh.png`

English（`en`）：

1. Home / library — `store-01-home-en.png`
2. Question detail — `store-02-detail-en.png`
3. Clean question and figure — `store-03-clean-en.png`
4. Export options — `store-04-export-en.png`

站内 PWA 安装界面使用的两张 1366×768 已同步为中文首页 / 详情：
`static/store-list-1366.png`、`static/store-detail-1366.png`。

## 隐私与支持

- 隐私政策（中文）：https://goodgoodstudy.cc/privacy
- Privacy Policy (English): https://goodgoodstudy.cc/privacy/en
- 支持邮箱：openclawmail@qq.com

## 年龄分级

应用面向初中生，包含用户上传的题目照片、AI 对话、账号信息和购买权益。按 Partner Center / IARC 问卷如实填写：

- 用户生成内容：是（题目照片、聊天）
- 收集个人信息：是（账号、学习内容、技术日志）
- 未成年人使用：是；建议监护人同意
- 广告：否
- 数据出售：否

## 市场与价格

- 首发市场：中国大陆
- 应用：免费
- 内购：
  - Pro：¥29.9/月
  - Pro Max：¥59.9/月
  - 加量包：¥12.9

## 包

- Store 提交只上传**一个** `MyAIErrorNotebook-1.0.6.msixbundle`（现代包，版本 1.0.6.0）
- 不要上传 zip；Partner Center 只认 `.msixbundle` / `.appxbundle`
- 旧设备兼容包：`MyAIErrorNotebook-1.0.2.classic.appxbundle`（版本 1.0.1.0，站内下载保留，Store 可不传）
- 这个包同时声明 `ZH-CN` + `EN-US` 两种资源语言，不再单独传英文包
- 开始菜单 / 应用列表名称随系统语言变：
  - 中文 Windows：`我的AI错题本`（磁贴短名 `AI错题本`）
  - 英文 Windows：`My AI Error Notebook`（磁贴短名 `AI Error Notebook`）
  - 来自包内 `resources.pri` 的 `ms-resource:AppDisplayName`
- Store 提交目录：`/home/admin/boardtool/storepkg/submission_20261216/out2/`
- Store 上传打包：`/home/admin/boardtool/storepkg/submission_20261216/store_upload_final.zip`
- 站内下载（部署后）：`https://goodgoodstudy.cc/download/MyAIErrorNotebook-1.0.2.msixbundle`
- 不传 sideload / install.ps1

⚠️ 上传前在 Partner Center →「管理应用名称」里预留 `我的AI错题本` 和 `My AI Error Notebook`，
否则上传包会报 display name 未预留。
