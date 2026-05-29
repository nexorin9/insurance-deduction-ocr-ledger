#!/bin/bash
# 集成测试 shell 脚本

cd "$(dirname "$0")/.."

echo "Running integration tests..."

# 运行 Python 集成测试
python -m pytest tests/integration_test.py -v --tb=short 2>&1 || {
    echo "pytest failed, trying direct execution..."
    python tests/integration_test.py
}

echo "Integration tests completed."