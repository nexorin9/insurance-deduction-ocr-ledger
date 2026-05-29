#!/bin/bash
# 基础使用示例
# 演示如何使用 CLI 对单张扣款单图片进行 OCR 识别并生成台账

# 设置项目根目录
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "=== 医保扣款单 OCR 异议台账生成器 - 基础示例 ==="
echo ""

# 检查依赖
echo "1. 检查依赖..."
python -c "import click, rich, paddleocr" 2>/dev/null && echo "   [OK] Python 依赖已安装" || echo "   [WARN] 请先运行: pip install -r requirements.txt"
echo ""

# 检查示例数据
echo "2. 检查示例数据..."
if [ -f "data/mock_deduction_sample.png" ]; then
    echo "   [OK] 扣款单示例图片存在"
else
    echo "   [WARN] 扣款单示例图片不存在"
fi

if [ -f "data/mock_his_data.csv" ]; then
    echo "   [OK] HIS 示例数据存在"
else
    echo "   [WARN] HIS 示例数据不存在"
fi
echo ""

# 基础用法
echo "3. 运行基础 OCR + 对齐流程..."
echo "   命令: python main.py --image data/mock_deduction_sample.png --his-data data/mock_his_data.csv --output ./output"
echo ""

# 创建输出目录
mkdir -p "$PROJECT_ROOT/output"

# 提示用户手动执行
echo "请手动执行上述命令，或使用以下自动化测试："
echo "   python -m pytest tests/ -v"
echo ""
echo "=== 示例结束 ==="