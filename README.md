# HUST 生产（专业）实习报告智能生成与精确套打系统

一个面向固定格式实习报告册的本地工具：用用户实测物理尺寸建立毫米坐标，在扫描模板上标定可打印区域，将中文、照片和图题排到对应位置，并输出预览、正式套打和布局调试三类 PDF。

当前已完成第一至第四阶段主体：模板与坐标系统、横线文字排版与分页、图片处理与图文混排，以及每日材料事实分级、结构化草稿、重复/字数检查和人工批准锁定。完整 8000 字总报告、最终目录回填仍属于后续阶段，仓库不会把这些能力伪装成已经完成。

<p align="center">
  <img src="docs/images/promo-cover.jpg" width="31%" alt="项目封面">
  <img src="docs/images/promo-workflow.png" width="31%" alt="每日审核流程">
  <img src="docs/images/promo-review.png" width="31%" alt="审核程序界面">
</p>

## 已实现

- 导入 JPG、PNG、TIFF 和 PDF 模板候选，原文件不覆盖。
- 物理宽高为空时禁止毫米标定和正式套打，不猜测 A4。
- 扫描方向、页面边界、透视与旋转校正接口。
- 正文区、禁止区、图片区、字段和横线的毫米坐标配置。
- 逐条真实横线排版、中文标点感知换行、标题绑定和跨页孤行控制。
- 多模板分页、页码区域、越界与固定区域碰撞检查。
- EXIF 方向纠正、清晰度提示、等比例缩放、单图/双图、边框和连续图号。
- 每日照片上传、逐图图题、对应文字和人工确认状态保存。
- 按已保存报告日期切换前一天/后一天，并可一键完全批准当天内容。
- 已确认事实、合理推断、待确认内容和禁止写入内容分级。
- 每日结构化草稿、字数缺口、历史相似度和批准锁定。
- 本科生第一人称日记式写作规则，默认建议每日 500—800 字。
- 元话语、信息核验说明和照片分析式表达扫描；命中时阻止正式批准。
- 带模板背景预览 PDF、无背景套打 PDF、坐标调试 PDF。
- 已批准的每日草稿按模板排版，输出同一天或一段日期的预览、套打和调试 PDF；未批准内容不能进入正式套打。
- 打印机偏移、横纵缩放和旋转补偿基础。
- 优先嵌入本机宋体或思源/Noto 等中文字体；找不到可嵌入字体时会明确退回未嵌入的 STSong-Light。

## 关键安全边界

- 《使用注意事项》只属于学校要求资料，绝不作为打印模板。
- 新模板的物理宽高默认为空；PDF 介质框和图片 DPI 只作诊断信息。
- 正式套打 PDF 不包含扫描背景、预印页眉、横线、表格或固定文字。
- 推测内容必须先人工确认，不能直接进入正式文件。
- Git 默认忽略学校资料、用户导入的模板、每日照片、学生信息、打印机配置和所有生成文件。唯一明确公开的真实模板及配套文件见 [公开扫描模板](templates/README.md)，其余材料仍不上传。

## 安装

Windows PowerShell：

```powershell
git clone <repository-url>
cd internship-report-generator
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python cli.py project init
.venv\Scripts\python cli.py project doctor
```

macOS 或 Linux 使用虚拟环境里的 `python`，并把反斜线换成正斜线：

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python cli.py project init
.venv/bin/python cli.py project doctor
.venv/bin/python launch_daily_review.py
```

`project doctor` 会说明当前套打实际嵌入的是哪一个字体。如果结果里的字体未嵌入，正式打印前请安装宋体、思源宋体或 Noto Serif CJK，或把字体文件路径写进 `config/fonts.json` 的 `candidate_paths`。

启动模板标定界面：

```powershell
.venv\Scripts\streamlit run app.py
```

## 每日图片与文字审核小程序

Windows 下可直接双击：

```text
start_daily_review.cmd
```

也可以从终端启动：

```powershell
.venv\Scripts\python launch_daily_review.py
```

如果双击没有反应，可在项目目录运行 `start_daily_review.cmd` 查看错误提示。仓库通过 `.gitattributes` 强制该启动器使用 Windows CRLF 换行，并保持批处理外壳为 ASCII，避免 `cmd.exe` 因 UTF-8 中文和 LF 换行错误拆分命令。macOS 和 Linux 可以运行 `./start_daily_review.sh`，或直接执行上面的 `launch_daily_review.py`。

在页面中选择日期并上传多张照片，每张照片下方可填写图题和对应的生成文字，再逐项勾选确认。原图、处理图和审核结果保存在本机 `days/YYYY-MM-DD/`，不会自动上传。

“前一天”和“后一天”按照已保存的报告日期切换，会自动跳过周末等没有报告的日期。“批准”会确认当天全部待确认项、图片和草稿段落，再执行元话语、第一人称、重复度和图片完整性检查；通过后内容立即锁定。批准后可以在同一页生成预览 PDF 或正式套打 PDF，文件写在本机 `outputs/` 下。

## 不接外部模型 API 的 Codex 协作流程

本项目不要求 OpenAI API Key。审核网页中的 `/api/...` 只是 `127.0.0.1` 本机读写接口，不会把照片发送到外部模型。

推荐流程：

1. 在审核网页上传当天照片和简单记录。
2. 在当前 Codex 工作区中说“生成 YYYY-MM-DD”。
3. Codex 读取 `days/YYYY-MM-DD/`、近期已批准记录和禁写项，在对话中生成内容。
4. Codex 将简化草稿写回本地；确定性引擎补齐字数、相似度、版本和内容哈希。
5. 在审核网页修改并清空待确认项，最后批准锁定。
6. 运行 `day export` 生成预览和正式套打，先用普通纸以实际大小试打。

对应的本地命令为：

```powershell
.venv\Scripts\python cli.py day context 2026-07-11
.venv\Scripts\python cli.py day import-draft <codex-draft.json>
.venv\Scripts\python cli.py day word-count 2026-07-11
.venv\Scripts\python cli.py day approve 2026-07-11
.venv\Scripts\python cli.py day export 2026-07-11
.venv\Scripts\python cli.py day export --from-date 2026-07-01 --to-date 2026-07-31 --printer-name "办公室激光打印机"
```

`day draft` 只生成不虚构事实的安全框架；最终自然语言内容可以由当前 Codex 对话生成并写回。

`day export` 只把已批准草稿排到模板上。它会写出预览、正式套打和坐标调试三类 PDF；日期范围内每一天从新的一页开始。尚未批准时可以加 `--preview-only` 查看版面，这时不会生成正式套打。模板默认使用当天 `metadata.json` 里的 `template_id`，否则使用已公开的 `lined_content_page_candidate`。打印机名称要先用 `printer set-calibration` 保存偏移。`template validate` 在模板不能正式套打时返回退出码 1。

写作规则要求事实筛选只在生成内部进行。无法确认的细节直接省略或宽泛表达，正文不得向读者解释信息来源、证据充分性或省略原因。普通办公环境照片只作一句自然概括，不逐项描述画面物品。正式批准前，程序会扫描常见元话语并检查第一人称视角。

## 模板工作流

### 已公开的真实扫描模板

仓库已包含经提供者明确同意公开的空白正文页：`lined_content_page_candidate`。原扫描 PDF、源图预览、校正图和毫米坐标配置均随仓库提供，克隆后无需重新导入。文件清单、尺寸来源及标定限制见 [模板说明](templates/README.md)。这不是《使用注意事项》要求页，也不包含个人实习内容。

```powershell
.venv\Scripts\python cli.py template validate lined_content_page_candidate
.venv\Scripts\python cli.py template preview lined_content_page_candidate
```

该配置保留现有 `corrected` 状态和待复核标记；预览成功不等于完成实物套打校准。请按自己手中报告纸复核尺寸、正文区域和打印机偏移。

导入学校要求资料：

```powershell
.venv\Scripts\python cli.py requirements import <file> --category school_rules
```

导入真正的打印页面扫描件并设置实测尺寸：

```powershell
.venv\Scripts\python cli.py template add <scan_file> --template-id lined_content_page
.venv\Scripts\python cli.py template set-size lined_content_page --width-mm 185 --height-mm 260 --orientation portrait --binding-side left
.venv\Scripts\python cli.py template correct lined_content_page
.venv\Scripts\python cli.py template calibrate lined_content_page
```

人工确认源图四角时，顺序为 TL、TR、BR、BL：

```powershell
.venv\Scripts\python cli.py template correct lined_content_page --corners-px 20,30,2470,25,2460,3480,18,3475
```

只有扫描图边界已经确认就是纸张边界时，才使用 `--use-full-frame`。

横线检测结果默认只是建议；加 `--apply` 才写入配置：

```powershell
.venv\Scripts\python cli.py template detect-lines <template_id>
.venv\Scripts\python cli.py template detect-lines <template_id> --apply
```

### 适配不同报告格式（schema v2）

模板配置现在使用 `schema_version: 2`。每个内容区可以独立指定流转顺序、排版模式和栏数：`lined` 按真实横线排版，`free` 按基线起点与行距生成文字槽位。栏位总数支持 1—4 栏，排版顺序始终是内容区 `flow_order`，再按栏从上到下。

```json
{
  "schema_version": 2,
  "template_id": "analysis_page",
  "physical_width_mm": 185,
  "physical_height_mm": 260,
  "content_regions": [
    {
      "id": "main_left_right",
      "x_mm": 18,
      "y_mm": 42,
      "width_mm": 149,
      "height_mm": 190,
      "flow_order": 0,
      "layout_mode": "lined",
      "columns": 2,
      "column_gap_mm": 5,
      "baseline_offset_mm": -0.6
    },
    {
      "id": "free_footer",
      "x_mm": 18,
      "y_mm": 238,
      "width_mm": 149,
      "height_mm": 14,
      "flow_order": 1,
      "layout_mode": "free",
      "columns": 1,
      "baseline_start_mm": 243,
      "line_spacing_mm": 5.2
    }
  ],
  "fields": {
    "student_name": {
      "x_mm": 112,
      "y_mm": 18,
      "width_mm": 45,
      "height_mm": 7,
      "alignment": "center"
    }
  },
  "tables": {
    "score_table": {
      "id": "score_table",
      "region": {"id": "score", "x_mm": 18, "y_mm": 50, "width_mm": 149, "height_mm": 34},
      "rows": 2,
      "columns": 4,
      "border": false
    }
  }
}
```

旧的 v1 配置会在读取时自动补齐 v2 默认值，不会修改磁盘文件。可以先预览迁移结果，确认后再落盘：

```powershell
.venv\Scripts\python cli.py template migrate analysis_page
.venv\Scripts\python cli.py template migrate analysis_page --apply
.venv\Scripts\python cli.py template validate analysis_page
```

结构化流中可以使用字段和表格块：

```json
{"id": "name", "type": "field", "field": "student_name", "text": "张三"}
```

```json
{"id": "scores", "type": "table", "table_id": "score_table", "table_values": [["项目", "参观", "实践", "合计"], ["得分", "15", "15", "30"]]}
```

## 三类 PDF

- `outputs/previews/`：扫描背景与新增内容，用于目检。
- `outputs/print/`：只含新增内容，用于原报告纸套打。
- `outputs/debug/`：坐标、区域、横线、基线、图片框和打印补偿。

正式打印应选择“实际大小 / 100%”，关闭“适合页面”“缩小过大页面”和自动居中，并先用普通纸试打。

## 合成验收

演示脚本使用明确标记的 `120 × 180 mm` 合成页面，只验证软件行为，不代表任何学校报告纸：

```powershell
.venv\Scripts\python scripts/generate_phase1_example.py
.venv\Scripts\python scripts/generate_phase2_example.py
.venv\Scripts\python scripts/generate_phase3_example.py
.venv\Scripts\python scripts/render_phase3_verification.py
.venv\Scripts\python scripts/generate_generalized_template_example.py
.venv\Scripts\python scripts/render_generalized_verification.py
.venv\Scripts\python -m pytest -q
```

当前验收结果：55 项测试通过；通用格式示例覆盖字段、预印表格、无横线自由区、双栏横线、多内容区和混合纸张尺寸。三类 PDF 均为 3 页且逐页物理尺寸正确，正式版不含任何模板背景；每日审核 HTTP 草稿与批准流程通过。

## 当前限制

- 没有用户实测纸张宽高时，不能给出正式精确套打结论。
- 自动横线和表格检测只能作为初始建议，仍需人工校准。
- 自动安全框架不会凭照片虚构事实；自然语言扩写由 Codex 在当前工作区读取材料后完成。
- 完整 8000 字总报告、目录页码回填、全文重复度与事实一致性检查尚未完成。

## License

[MIT](LICENSE)
