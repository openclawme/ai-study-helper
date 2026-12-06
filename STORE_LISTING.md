# Microsoft Store Listing · 中英双语

> 一个 MSIX 包，中文 / English 两套 listing。应用内语言由右上角 `EN / 中文` 切换。

## 应用名称

- 中文：我的AI学习助手
- English: My AI Study Helper

## 简短描述

**中文**  
拍照整理错题和经典题，AI 不直接给答案，按天复习，导出 A4 重做卷。

**English**  
Snap mistakes and model questions, get step-by-step AI coaching, review on schedule, and export A4 retry sheets.

## 详细描述

### 中文

我的AI学习助手面向初三学生：拍照或选文件上传题目，自动拆题、去红笔、保留原图；AI 不直接给答案，而是先问后答、一步一步讲到懂。错题和经典题放在同一个题库里，按 1/3/7/16/35 天安排复习，还能一键导出 A4 重做卷，回到纸上再做一遍。

主要功能：

- 拍照 / PDF / Word / 文本录入，自动拆题
- 去红笔、保留原图，生成纯净题
- AI 先问后答、分步讲解、变式题、动画演示
- 今天该复习、间隔复习、回收站
- 导出 A4 重做卷和答案页
- 账号数据隔离、账号注销、隐私政策

### English

My AI Study Helper is built for lower-secondary students. Snap a photo or upload a PDF, Word file, or text; the app splits the paper into individual questions, removes red-pen marks, and keeps the original. Instead of dumping answers, AI asks what you have tried and guides you step by step. Mistakes and model questions live in one library, with reviews scheduled at 1/3/7/16/35 days and an A4 retry worksheet you can print and redo on paper.

Features:

- Photo / PDF / Word / text input with automatic question splitting
- Red-pen removal, original image preserved, clean question view
- Guided AI explanations, practice variants, and animated walkthroughs
- Due-today review, spaced repetition, and recycle bin
- Printable A4 retry worksheets with answer pages
- Per-account data isolation, account deletion, and privacy policy

## 分类

Education

## 关键词

- 中文：错题, 错题本, AI 学习, 初中, 中考, 复习, 拍照搜题
- English: mistakes, study helper, AI tutor, exam review, spaced repetition, homework

## 截图顺序

1. 首页 / Home
2. 拍照上传 / Upload
3. AI 先问后答 / Guided AI chat
4. 动画讲解 / Animated explanation
5. 今天该复习 / Due review
6. 导出 A4 重做卷 / A4 retry worksheet

现有 1366×768：
- `static/store-list-1366.png`
- `static/store-detail-1366.png`

建议用英文界面再截一套，避免英文 listing 配中文截图。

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

- 只上传**一个** `MyAIStudyHelper-1.0.1.msixbundle`（不要上传 zip；Partner Center
  只认 `.msixbundle` / `.appxbundle` 扩展名）
- 直接下载：`https://goodgoodstudy.cc/download/MyAIStudyHelper-1.0.1.msixbundle`
- 这个包同时声明 `ZH-CN` + `EN-US` 两种资源语言，不再单独传英文包
- 开始菜单/应用列表名称也随系统语言变：中文显示「我的AI学习助手」，英文显示
  「My AI Study Helper」（包内 `resources.pri` 的 `ms-resource:AppDisplayName`）
- 旧设备兼容包：`MyAIStudyHelper-1.0.1.classic.appxbundle`
- 不传 sideload/install.ps1
