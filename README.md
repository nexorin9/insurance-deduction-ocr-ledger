# 医保扣款单 OCR 异议台账生成器

## 项目简介

医保扣款单 OCR 异议台账生成器 — 对纸质/扫描件医保扣款单进行 OCR 识别，与 HIS 结算数据对齐，自动生成异议台账（申诉可行性评分 + 申诉理由草稿），让医保办专员从逐条人工核对中解放出来。

## 核心功能

- **图像预处理 + OCR 层**：灰度化、降噪、倾斜校正、PaddleOCR 文字识别
- **数据适配层**：扣款单字段提取 + HIS 结算数据读取（CSV/JSON/Excel）+ 智能对齐引擎
- **规则引擎**：医保目录查询、适应证检查、申诉可行性评分（0-100）
- **LLM 辅助层**：可选集成，为高可行性申诉生成自然语言申诉理由草稿
- **台账生成层**：CSV 导出 + HTML 可视化报告（按科室/评分/金额分布）
- **CLI 彩色界面**：Rich + Click 实现引导式操作流程
- **Web 可视化界面**：FastAPI + Chart.js 实现报告查看与筛选

## 技术栈

- Python 3.10+
- PaddleOCR（OCR 识别）
- OpenCV + Pillow（图像预处理）
- Pandas（数据处理）
- Click + Rich（CLI 界面）
- FastAPI + Jinja2（Web 服务）
- Anthropic API（LLM 辅助，可选）

## 快速开始

### 环境要求

- Python 3.10+
- Node.js 18+（可选，用于 Web 服务）

### 安装依赖

```bash
cd insurance-deduction-ocr-ledger
pip install -r requirements.txt
```

### CLI 使用

```bash
# 基础用法
python main.py --image deduciton.png --his-data his.csv --output ./output

# 启用 LLM 申诉理由生成
python main.py --image deduciton.png --his-data his.csv --output ./output --use-llm

# 批量处理
python main.py --batch ./images/ --his-data his.csv --output ./output
```

### Web 服务

```bash
cd web
uvicorn main:app --reload
# 访问 http://localhost:8000 查看界面
```

## 项目结构

```
insurance-deduction-ocr-ledger/
├── data/                    # 示例数据和模拟数据生成器
├── src/                     # 核心源代码
│   ├── models.py           # 数据模型
│   ├── config.py           # 配置文件
│   ├── preprocessor.py     # 图像预处理
│   ├── ocr_engine.py       # OCR 引擎
│   ├── field_extractor.py   # 字段提取
│   ├── his_reader.py       # HIS 数据读取
│   ├── alignment_engine.py # 对齐引擎
│   ├── rule_engine.py      # 规则引擎
│   ├── llm_helper.py       # LLM 辅助
│   ├── ledger_exporter.py  # 台账导出
│   ├── html_report_generator.py # HTML 报告生成
│   └── cli.py              # CLI 入口
├── templates/              # Jinja2 模板
├── web/                    # Web 服务
└── README.md
```

## 配置说明

### 字段映射配置

项目支持通过 YAML 配置文件适配不同地区医保局扣款单格式。配置文件位于 `src/config.py`，可自定义字段映射规则。

### 医保目录

本地模拟医保目录位于 `data/insurance_catalog.yaml`，可根据实际需求替换为真实医保目录数据。

## 常见问题

### OCR 识别失败
- 检查图片清晰度，确保文字可辨认
- 尝试调整图像预处理参数（灰度化、降噪）
- 确认图片格式为 PNG/JPG/PDF

### 对齐失败
- 检查 HIS 数据必填字段（患者ID、结算日期、项目编码）
- 确认患者ID格式一致
- 查看日志文件定位具体问题

### LLM 不可用
- 项目内置 mock 模式，无 API key 时返回预设理由草稿
- 可通过环境变量 `ANTHROPIC_API_KEY` 配置 API key

## CLI 使用说明

### 命令行参数

```bash
# 基础参数
--image FILE          # 扣款单图片路径（支持 PNG/JPG/PDF）
--his-data FILE       # HIS 数据文件路径（支持 CSV/JSON/Excel）
--output DIR          # 输出目录路径

# 可选参数
--format [csv|html|both]  # 输出格式，默认为 both
--use-llm            # 启用 LLM 辅助生成申诉理由
--batch DIR          # 批量处理模式，指定图片目录
--large-file         # 启用大文件处理模式（分块读取）
--config FILE        # 指定配置文件路径
--verbose            # 显示详细日志
```

### 使用示例

```bash
# 基础 OCR + 对齐流程
python main.py --image data/mock_deduction_sample.png --his-data data/mock_his_data.csv --output ./output

# 生成 CSV 台账
python main.py --image deduction.png --his-data his.csv --output ./output --format csv

# 生成 HTML 报告
python main.py --image deduction.png --his-data his.csv --output ./output --format html

# 启用 LLM 申诉理由生成
python main.py --image deduction.png --his-data his.csv --output ./output --use-llm

# 批量处理多个扣款单
python main.py --batch ./images/ --his-data his.csv --output ./batch_output

# 大文件处理模式
python main.py --image deduction.png --his-data large_his.csv --output ./output --large-file

# 详细日志模式
python main.py --image deduction.png --his-data his.csv --output ./output --verbose
```

### 引导式操作

无参数运行时，CLI 将启动引导式操作流程，提示用户逐步输入：

1. 输入扣款单图片路径
2. 输入 HIS 数据文件路径
3. 选择输出格式
4. 选择是否启用 LLM
5. 确认并执行

```bash
python main.py
```

### 示例脚本

项目提供了三个示例脚本，位于 `examples/` 目录：

- `examples/basic_usage.sh` - 基础使用示例
- `examples/with_llm.sh` - 启用 LLM 模式示例
- `examples/batch_process.sh` - 批量处理示例

```bash
# 运行基础示例
bash examples/basic_usage.sh

# 运行 LLM 示例
ANTHROPIC_API_KEY=your_key bash examples/with_llm.sh

# 运行批量处理示例
bash examples/batch_process.sh
```

## 许可证

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |