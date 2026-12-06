# 多语言词表

## 设计

当前采用 **gettext 风格的源文案 msgid**：中文源文案是消息 ID，英文译文只存在于
`static/i18n/locales/en-US.json`。模板和 JS 里不写英文，也不写 `if (lang === 'en')`
分支。以后新增语言只需要增加一个 locale JSON，不需要改业务代码。

> 这是从现有中文代码迁移到多语言的第一步，兼容现有 3.5k 行内联 Vue 应用。
> 后续新增文案应优先使用稳定 key，并逐步把历史 msgid 迁移为语义 key。

## 文件

- `static/i18n/locales/zh-CN.json`：中文（源语言；通常为空，缺失回退中文）
- `static/i18n/locales/en-US.json`：英文
- `static/i18n/i18n.js`：语言选择、加载、DOM 翻译、监听 Vue 动态更新
- `glossary.md`：统一术语，翻译前先查这里

## 规则

1. 中文源文案作为 msgid；同一个 msgid 不能有多个含义。语义不同的文案要拆开。
2. 英文必须按场景意译，不逐字翻译。
3. 模板/JS 不写死英文；新增语言只加 JSON。
4. 变量文案用 `patterns` 正则，例如：
   ```json
   {"re":"^今天该复习 (\\d+) 道$","to":"{1} due for review today"}
   ```
5. AI 生成的内容放在 `.rich` 里，i18n 不翻译；AI 输出语言由后端根据 `gcl_lang`
   Cookie 注入语言指令。
6. 科目、题型、考点未来应改为 canonical key（`math` / `classic` / `quadratic`），
   显示时再翻译；当前历史数据里的中文标签仍可能显示中文。

## 语言切换

优先级：URL `?lang=` → localStorage → Cookie → 浏览器语言 → 中文。

切换写入 `gcl_lang` Cookie、localStorage，然后刷新页面。登录页和主界面都有切换按钮。

## 检查

- 新增/修改中文 UI 后，补 `en-US.json`。
- 运行 `python3 scripts/check_i18n.py`，检查英文词表与源文案覆盖。
