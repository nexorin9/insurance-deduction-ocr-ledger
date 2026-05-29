#!/bin/bash
# 启用 LLM 模式的示例
# 演示如何启用 LLM 辅助生成申诉理由

# 设置项目根目录
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "=== 医保扣款单 OCR 异议台账生成器 - LLM 模式示例 ==="
echo ""

# 检查 API key
echo "1. 检查 Anthropic API Key..."
if [ -n "$ANTHROPIC_API_KEY" ]; then
    echo "   [OK] ANTHROPIC_API_KEY 已设置"
    echo "   API Key: ${ANTHROPIC_API_KEY:0:8}..."
else
    echo "   [WARN] ANTHROPIC_API_KEY 未设置，将使用 mock 模式"
fi
echo ""

# 带 LLM 的用法
echo "2. 运行带 LLM 辅助的流程..."
echo "   命令: python main.py --image data/mock_deduction_sample.png --his-data data/mock_his_data.csv --output ./output --use-llm"
echo ""

# 提示用户手动执行
echo "请手动执行上述命令。LLM 模式将为每条高可行性申诉生成自然语言申诉理由草稿。"
echo ""
echo "=== 示例结束 ==="