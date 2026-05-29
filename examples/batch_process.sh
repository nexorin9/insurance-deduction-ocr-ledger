#!/bin/bash
# 批量处理示例
# 演示如何批量处理多个扣款单图片

# 设置项目根目录
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "=== 医保扣款单 OCR 异议台账生成器 - 批量处理示例 ==="
echo ""

# 检查 images 目录
IMAGES_DIR="$PROJECT_ROOT/data/batch_images"
if [ -d "$IMAGES_DIR" ]; then
    echo "1. 批量图片目录存在: $IMAGES_DIR"
    IMAGE_COUNT=$(find "$IMAGES_DIR" -type f \( -name "*.png" -o -name "*.jpg" -o -name "*.pdf" \) 2>/dev/null | wc -l)
    echo "   图片数量: $IMAGE_COUNT"
else
    echo "1. 创建批量图片测试目录..."
    mkdir -p "$IMAGES_DIR"
    echo "   [提示] 请将扣款单图片放入 $IMAGES_DIR 目录"
fi
echo ""

# 批量处理命令
echo "2. 批量处理命令..."
echo "   命令: python main.py --batch $IMAGES_DIR --his-data data/mock_his_data.csv --output ./batch_output"
echo ""

# 输出说明
echo "3. 批量处理特性..."
echo "   - 支持多线程 OCR 处理"
echo "   - 所有扣款单合并为单一台账"
echo "   - 显示批量进度和统计"
echo ""

# 提示用户手动执行
echo "请手动执行上述命令进行批量处理。"
echo ""
echo "=== 示例结束 ==="