# 国际化术语表与 20 语言母语抽检清单

> 本文件由 `ops/generate_i18n_glossary.py` 从 `static/i18n/locales/*.json` 自动生成，请勿手工编辑；
> 词表有更新时运行 `python3 ops/generate_i18n_glossary.py` 重新生成，并由 `tests/i18n_glossary_test.py` 校验同步。

## 1. 品牌名策略

- 简体中文：品牌名 **我的AI错题本**（PWA manifest `name`）；繁体中文：**我的AI錯題本**。
- 其余 18 种语言统一使用英文品牌 **My AI Error Notebook**（短名 **AI Error Notebook**），不做逐语言意译，避免同一产品名在不同页面/商店 listing 中混用。
- 商店 listing、网站标题、登录页与 PWA manifest 必须与下表一致；修改品牌名需同步全部 20 个词表和 Store listing（Store 对外改动仍需人工确认）。

| 语言代码 | 语言 | Manifest name | Short name | 方向 |
|---|---|---|---|---|
| `zh-CN` | 简体中文 | 我的AI错题本 | AI错题本 | LTR |
| `zh-TW` | 繁體中文 | 我的AI錯題本 | AI錯題本 | LTR |
| `en-US` | English | My AI Error Notebook | AI Error Notebook | LTR |
| `es` | Español | My AI Error Notebook | AI Error Notebook | LTR |
| `pt` | Português | My AI Error Notebook | AI Error Notebook | LTR |
| `fr` | Français | My AI Error Notebook | AI Error Notebook | LTR |
| `de` | Deutsch | My AI Error Notebook | AI Error Notebook | LTR |
| `it` | Italiano | My AI Error Notebook | AI Error Notebook | LTR |
| `nl` | Nederlands | My AI Error Notebook | AI Error Notebook | LTR |
| `pl` | Polski | My AI Error Notebook | AI Error Notebook | LTR |
| `ru` | Русский | My AI Error Notebook | AI Error Notebook | LTR |
| `tr` | Türkçe | My AI Error Notebook | AI Error Notebook | LTR |
| `ar` | العربية | My AI Error Notebook | AI Error Notebook | RTL |
| `hi` | हिन्दी | My AI Error Notebook | AI Error Notebook | LTR |
| `id` | Bahasa Indonesia | My AI Error Notebook | AI Error Notebook | LTR |
| `ms` | Bahasa Melayu | My AI Error Notebook | AI Error Notebook | LTR |
| `ja` | 日本語 | My AI Error Notebook | AI Error Notebook | LTR |
| `ko` | 한국어 | My AI Error Notebook | AI Error Notebook | LTR |
| `th` | ไทย | My AI Error Notebook | AI Error Notebook | LTR |
| `vi` | Tiếng Việt | My AI Error Notebook | AI Error Notebook | LTR |

## 2. 核心术语表

> 术语列标题为中文源文案（`msgid`），单元格为各语言当前生效译文。新增/修改文案时优先沿用本表术语，保持同一概念在同一语言内一致。

### 2.1 题目与内容

| 语言 | 我的AI错题本 | 错题 | 经典题 | 变式题 | 纯净题 | 原图 |
|---|---|---|---|---|---|---|
| `zh-CN` | 我的AI错题本 | 错题 | 经典题 | 变式题 | 纯净题 | 原图 |
| `zh-TW` | 我的 AI 錯題本 | 錯題 | 典範 | 練習變體 | 清理文字 | 原始 |
| `en-US` | My AI Error Notebook | Mistakes | Classic | Practice variant | Clean text | Original |
| `es` | Mi Cuaderno de Errores con IA | Errores | Clásico | Variante de práctica | Texto limpio | Original |
| `pt` | Meu Caderno de Erros com IA | Erros | Clássico | Variação de prática | Texto limpo | Original |
| `fr` | Mon AI Error Notebook | Erreurs | Classique | Variante d'exercice | Texte nettoyé | Original |
| `de` | My AI Error Notebook | Fehler | Klassiker | Übungsvariante | Bereinigter Text | Original |
| `it` | My AI Error Notebook | Errori | Classico | Variante di esercizio | Testo pulito | Originale |
| `nl` | My AI Error Notebook | Fouten | Klassiek | Oefenvariant | Schone tekst | Origineel |
| `pl` | My AI Error Notebook | Błędy | Klasyczne | Wariant ćwiczenia | Czysty tekst | Oryginał |
| `ru` | My AI Error Notebook | Ошибки | Классика | Вариант для практики | Чистый текст | Оригинал |
| `tr` | My AI Error Notebook | Hatalar | Klasik | Alıştırma varyantı | Temiz metin | Orijinal |
| `ar` | دفتر أخطائي بالذكاء الاصطناعي | الأخطاء | كلاسيكي | نسخة تدريبية | نص منقّح | الأصلي |
| `hi` | My AI Error Notebook | गलतियाँ | क्लासिक | अभ्यास प्रश्न | साफ़ टेक्स्ट | मूल |
| `id` | Buku Catatan Kesalahan AI Saya | Kesalahan | Klasik | Varian latihan | Teks bersih | Asli |
| `ms` | Buku Nota Kesilapan AI Saya | Kesilapan | Klasik | Varian latihan | Teks bersih | Asal |
| `ja` | My AI Error Notebook | 間違い | 定番 | 類題 | テキストを整える | 元の画像 |
| `ko` | My AI Error Notebook | 오답 | 대표 문제 | 연습 변형 문제 | 정리된 텍스트 | 원본 |
| `th` | สมุดข้อผิดพลาด AI ของฉัน | ข้อผิดพลาด | คลาสสิก | แบบฝึกหัดรูปแบบอื่น | ข้อความสะอาด | ต้นฉบับ |
| `vi` | My AI Error Notebook | Lỗi sai | Kinh điển | Bài tập biến thể | Văn bản sạch | Bản gốc |

### 2.2 学习流程与操作

| 语言 | 拍照 | 复习进度 | 开始今日复习 | 看完整解析 | 编辑题干 | 导出 PDF |
|---|---|---|---|---|---|---|
| `zh-CN` | 拍照 | 复习进度 | 开始今日复习 | 看完整解析 | 编辑题干 | 导出 PDF |
| `zh-TW` | 拍照 | 複習進度 | 開始今日複習 | 看完整解析 | 編輯題幹 | 匯出 PDF |
| `en-US` | Take photo | Review progress | Start today's review | Show full solution | Edit question text | Export PDF |
| `es` | Tomar foto | Progreso de la revisión | Comenzar repaso de hoy | Ver solución completa | Editar enunciado | Exportar PDF |
| `pt` | Tirar foto | Progresso da revisão | Começar a revisão de hoje | Ver resolução completa | Editar enunciado | Exportar PDF |
| `fr` | Prendre une photo | Progression de la révision | Commencer la révision du jour | Voir la solution complète | Modifier l'énoncé | Exporter en PDF |
| `de` | Foto aufnehmen | Wiederholungsfortschritt | Heutige Wiederholung starten | Ganze Lösung ansehen | Fragetext bearbeiten | PDF exportieren |
| `it` | Scatta foto | Avanzamento del ripasso | Inizia il ripasso di oggi | Guarda la soluzione completa | Modifica testo della domanda | Esporta PDF |
| `nl` | Foto maken | Voortgang herhalen | Start herhaling van vandaag | Bekijk volledige uitwerking | Vraagtekst bewerken | PDF exporteren |
| `pl` | Zrób zdjęcie | Postęp powtórki | Rozpocznij dzisiejszą powtórkę | Zobacz pełne rozwiązanie | Edytuj treść pytania | Eksportuj PDF |
| `ru` | Сделать фото | Прогресс повторения | Начать повторение на сегодня | Полное решение | Редактировать текст вопроса | Экспорт в PDF |
| `tr` | Fotoğraf çek | Tekrar ilerlemesi | Bugünkü tekrarı başlat | Tam çözümü göster | Soruyu düzenle | PDF olarak dışa aktar |
| `ar` | التقاط صورة | تقدم المراجعة | ابدأ مراجعة اليوم | اعرض الحل الكامل | تعديل نص السؤال | تصدير PDF |
| `hi` | फ़ोटो लें | समीक्षा प्रगति | आज की समीक्षा शुरू करें | पूरा हल देखें | प्रश्न पाठ संपादित करें | PDF निर्यात करें |
| `id` | Ambil foto | Kemajuan tinjauan | Mulai ulangan hari ini | Lihat pembahasan lengkap | Edit teks soal | Ekspor PDF |
| `ms` | Ambil foto | Kemajuan ulang kaji | Mulakan ulang kaji hari ini | Lihat penyelesaian penuh | Edit soalan | Eksport PDF |
| `ja` | 写真を撮る | 復習の進捗 | 今日の復習を開始 | 解答全体を見る | 問題文を編集 | PDFをエクスポート |
| `ko` | 사진 찍기 | 복습 진행률 | 오늘의 복습 시작 | 전체 해설 보기 | 문제 편집 | PDF 내보내기 |
| `th` | ถ่ายรูป | ความคืบหน้าการทบทวน | เริ่มทบทวนวันนี้ | ดูเฉลยเต็ม | แก้ไขข้อความคำถาม | ส่งออก PDF |
| `vi` | Chụp ảnh | Tiến độ ôn tập | Bắt đầu ôn tập hôm nay | Xem lời giải đầy đủ | Chỉnh sửa đề bài | Xuất PDF |

## 3. 本地化写作规则

- 所有新 UI 文案先写中文源文案加入 `en-US.json`，再同步 18 个目标语言；`zh-CN` 以 `en-US.json` 的键集合为源，缺失时回退英文。
- 保留占位符（如 `{n}`、`{subject}`）、LaTeX/数学公式与题干原文语言；不要翻译 `clean_text` 原题。
- 除简体/繁体中文外，其他语言界面不得残留中文；日文可保留汉字但需符合日语表达；阿拉伯语必须设置 `dir=rtl`。
- 科目与考点标签使用各语言词表中的本地化学科名（`subjects.labels`），避免在非中国大陆语境硬套「道法/中考」等本地化不适用词。
- RTL 布局使用逻辑属性（`start/end`、`ms-/me-`、`ps-/pe-`、`border-inline-*`）；图片对比滑块保持 LTR 数值映射，避免方向反转。
- 日期、数字、货币按用户 locale 用 `Intl`/本地化格式；金额单位不要默认人民币。

## 4. 自动化覆盖现状

| 检查 | 覆盖范围 | 说明 |
|---|---|---|
| 词表完整性 + JSON 校验 | 20 语言 | `run_gates.sh static` 校验 en-US 键在 18 个目标语言均有非空译文；非中日繁体无中文残留（专项检查）。 |
| 阿拉伯语 RTL 截图回归 | `ar` | `tests/rtl_ui_test.js` 覆盖登录（桌面/移动）、首页（桌面/移动）、详情与对比滑块、上传/导出弹窗，截图保存 `tests/.artifacts/rtl_ui_test/`。 |
| 英文界面回归 | `en-US` | `tests/globalization_ui_test.js` 检查弹窗/登录/绑定无中文残留与国际化手机号。 |
| 无障碍扫描 | `zh-CN`（默认主题） | `tests/a11y_axe_test.js` 覆盖登录/首页/详情/弹窗 WCAG 2.2 AA serious/critical=0。 |

## 5. 20 语言母语抽检清单

> 状态说明：`☐ 待母语者抽检` = 尚未有母语者按下列页面逐项确认；发现不一致时记录到 `IMPROVEMENT_LEDGER.md` / 反馈清单后统一改词表，不要直接改单个页面。

每次抽检逐项确认：①登录/注册 ②上传引导 ③首页与列表 ④详情/纯净题/编辑 ⑤AI 对话与讲解 ⑥导出 PDF ⑦设置/额度/付费墙 ⑧错误提示与空状态；术语是否符合第 2 节表、是否生硬机翻、是否有截断/溢出。

| 语言代码 | 语言 | 方向 | 自动化 | 母语抽检状态 | 抽检人/日期 | 问题记录 |
|---|---|---|---|---|---|---|
| `zh-CN` | 简体中文 | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `zh-TW` | 繁體中文 | LTR | 词表覆盖 ✓ / 界面回归 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `en-US` | English | LTR | 词表覆盖 ✓ / 界面回归 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `es` | Español | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `pt` | Português | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `fr` | Français | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `de` | Deutsch | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `it` | Italiano | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `nl` | Nederlands | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `pl` | Polski | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `ru` | Русский | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `tr` | Türkçe | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `ar` | العربية | RTL | 词表覆盖 ✓ / RTL 截图 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `hi` | हिन्दी | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `id` | Bahasa Indonesia | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `ms` | Bahasa Melayu | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `ja` | 日本語 | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `ko` | 한국어 | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `th` | ไทย | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |
| `vi` | Tiếng Việt | LTR | 词表覆盖 ✓ | ☐ 待母语者抽检 | 待填写 | 待填写 |

## 6. 维护流程

1. 新文案先更新 `en-US.json` / 翻译脚本，再补齐 18 语言；运行 `python3 ops/generate_i18n_glossary.py`。
2. 运行 `ops/improvement/run_gates.sh quick`（含词表覆盖率、RTL UI、无障碍 axe 扫描）。
3. 每轮抽检 1~2 个语言按第 5 节清单走查，结果回填本表并在 `reports/IMPROVEMENT_DAILY_*.md` 记录。

