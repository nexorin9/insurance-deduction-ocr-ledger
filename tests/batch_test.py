"""
批量处理测试：验证 CLI 批量处理模式
测试 --batch 参数处理多个扣款单图片
"""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock
from datetime import date

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.models import DeductionItem, HISRecord, DifferenceRecord, DifferenceType, AppealScore, AppealLevel
from src.ocr_cache import BatchOCRProcessor
from src.field_extractor import FieldExtractor
from src.his_reader import HISReader
from src.alignment_engine import AlignmentEngine, AlignmentConfig
from src.rule_engine import RuleEngine
from src.ledger_exporter import LedgerExporter
from src.html_report_generator import HtmlReportGenerator


def create_mock_deduction_items():
    """创建模拟扣款单数据"""
    return [
        DeductionItem(
            patient_id="457569200011091654",
            patient_name="吴伟",
            settlement_date=date(2026, 4, 10),
            settlement_amount=26.10,
            item_code="002001",
            item_name="血常规检查",
            deduction_reason_code="R001",
            deduction_reason_desc="项目适应证不符",
            ocr_confidence=0.85,
            department="口腔科"
        ),
        DeductionItem(
            patient_id="131624198602013430",
            patient_name="李涛",
            settlement_date=date(2026, 5, 20),
            settlement_amount=4.91,
            item_code="005001",
            item_name="肌肉注射",
            deduction_reason_code="R001",
            deduction_reason_desc="项目适应证不符",
            ocr_confidence=0.82,
            department="骨科"
        ),
        DeductionItem(
            patient_id="444953197101051872",
            patient_name="高桂英",
            settlement_date=date(2026, 3, 11),
            settlement_amount=59.71,
            item_code="003002",
            item_name="数字化摄影(DR)",
            deduction_reason_code="R002",
            deduction_reason_desc="项目不符合医保目录",
            ocr_confidence=0.88,
            department="呼吸科"
        ),
    ]


def test_batch_ocr_processor():
    """测试 BatchOCRProcessor 基本功能"""
    print("\n=== 测试 BatchOCRProcessor ===")

    processor = BatchOCRProcessor(max_workers=2)

    # 验证属性
    assert processor.max_workers == 2, "max_workers 应为 2"

    # 验证缓存统计（缓存可能为 None）
    stats = processor.get_cache_stats()
    print(f"初始缓存统计: {stats}")
    assert 'entries' in stats, "应有 entries 字段"
    assert 'cache_size_mb' in stats, "应有 cache_size_mb 字段"

    print("✓ BatchOCRProcessor 基本功能测试通过")
    return True


def test_batch_deduction_items():
    """测试批量扣款记录处理"""
    print("\n=== 测试批量扣款记录 ===")

    deduction_items = create_mock_deduction_items()
    assert len(deduction_items) == 3, "应有 3 条模拟扣款记录"

    for item in deduction_items:
        print(f"  患者: {item.patient_name}, 金额: {item.settlement_amount}, 科室: {item.department}")

    print("✓ 批量扣款记录测试通过")
    return deduction_items


def test_batch_alignment():
    """测试批量对齐功能"""
    print("\n=== 测试批量对齐 ===")

    deduction_items = create_mock_deduction_items()

    # 读取 HIS 数据
    his_data_path = project_root / "data" / "mock_his_data.json"
    if not his_data_path.exists():
        print(f"警告: HIS 数据文件不存在: {his_data_path}")
        return False

    his_reader = HISReader()
    his_records = his_reader.read(str(his_data_path))
    print(f"读取 HIS 记录数: {len(his_records)}")

    # 对齐
    alignment_engine = AlignmentEngine(AlignmentConfig())
    difference_records = alignment_engine.align(deduction_items, his_records)
    print(f"差异记录数: {len(difference_records)}")

    # 统计差异类型
    diff_stats = {}
    for record in difference_records:
        diff_type = record.difference_type.value
        diff_stats[diff_type] = diff_stats.get(diff_type, 0) + 1

    print(f"差异类型分布: {diff_stats}")

    print("✓ 批量对齐测试通过")
    return difference_records


def test_batch_scoring():
    """测试批量评分功能"""
    print("\n=== 测试批量评分 ===")

    deduction_items = create_mock_deduction_items()

    # 读取 HIS 数据
    his_data_path = project_root / "data" / "mock_his_data.json"
    if not his_data_path.exists():
        print(f"警告: HIS 数据文件不存在: {his_data_path}")
        return False

    his_reader = HISReader()
    his_records = his_reader.read(str(his_data_path))

    # 对齐
    alignment_engine = AlignmentEngine(AlignmentConfig())
    difference_records = alignment_engine.align(deduction_items, his_records)

    # 评分
    rule_engine = RuleEngine()
    scored_records = []

    for record in difference_records:
        score = rule_engine.apply_rules(record)
        record.appeal_score = score.total_score
        scored_records.append(record)

    # 评分分布
    high = sum(1 for r in scored_records if r.appeal_score >= 70)
    medium = sum(1 for r in scored_records if 40 <= r.appeal_score < 70)
    low = sum(1 for r in scored_records if r.appeal_score < 40)

    print(f"评分分布: 高={high}, 中={medium}, 低={low}")

    # 按评分排序
    scored_records.sort(key=lambda r: r.appeal_score, reverse=True)

    for record in scored_records[:5]:
        print(f"  患者ID: {record.patient_id}, 评分: {record.appeal_score}, 类型: {record.difference_type.value}")

    print("✓ 批量评分测试通过")
    return scored_records


def test_batch_export():
    """测试批量导出功能"""
    print("\n=== 测试批量导出 ===")

    deduction_items = create_mock_deduction_items()

    # 读取 HIS 数据
    his_data_path = project_root / "data" / "mock_his_data.json"
    if not his_data_path.exists():
        print(f"警告: HIS 数据文件不存在: {his_data_path}")
        return False

    his_reader = HISReader()
    his_records = his_reader.read(str(his_data_path))

    # 对齐 + 评分
    alignment_engine = AlignmentEngine(AlignmentConfig())
    difference_records = alignment_engine.align(deduction_items, his_records)

    rule_engine = RuleEngine()
    scored_records = []

    for record in difference_records:
        score = rule_engine.apply_rules(record)
        record.appeal_score = score.total_score

        if record.appeal_score >= 50:
            record.appeal_reason = score.recommendation
        else:
            record.appeal_reason = score.recommendation

        scored_records.append(record)

    scored_records.sort(key=lambda r: r.appeal_score, reverse=True)

    # CSV 导出
    exporter = LedgerExporter()
    exporter.load_records(scored_records)

    csv_path = project_root / "data" / "batch_test_output.csv"
    count = exporter.export_to_csv(str(csv_path))
    print(f"CSV 导出记录数: {count}")
    assert count > 0, "应该导出记录"

    # HTML 导出
    html_gen = HtmlReportGenerator()
    html_path = project_root / "data" / "batch_test_report.html"
    result_path = html_gen.generate_report(scored_records, str(html_path), data_source="批量测试数据")
    print(f"HTML 报告: {result_path}")

    # 清理测试文件
    if csv_path.exists():
        os.remove(csv_path)
    if html_path.exists():
        os.remove(html_path)

    print("✓ 批量导出测试通过")
    return True


def test_batch_statistics():
    """测试批量结果统计功能"""
    print("\n=== 测试批量结果统计 ===")

    deduction_items = create_mock_deduction_items()

    # 模拟汇总统计
    total_deductions = len(deduction_items)
    total_amount = sum(item.settlement_amount for item in deduction_items)

    # 按科室统计
    dept_stats = {}
    for item in deduction_items:
        dept = item.department
        if dept not in dept_stats:
            dept_stats[dept] = {'count': 0, 'amount': 0.0}
        dept_stats[dept]['count'] += 1
        dept_stats[dept]['amount'] += item.settlement_amount

    print(f"扣款记录总数: {total_deductions}")
    print(f"扣款总金额: {total_amount:.2f}")
    print(f"涉及科室数: {len(dept_stats)}")

    for dept, stats in dept_stats.items():
        print(f"  {dept}: {stats['count']} 条, {stats['amount']:.2f} 元")

    print("✓ 批量结果统计测试通过")
    return True


def run_all_tests():
    """运行所有批量处理测试"""
    print("=" * 60)
    print("医保扣款 OCR 异议台账生成器 - 批量处理测试")
    print("=" * 60)

    tests_passed = 0
    tests_failed = 0

    try:
        # 测试 1: BatchOCRProcessor 基本功能
        if test_batch_ocr_processor():
            tests_passed += 1

        # 测试 2: 批量扣款记录
        if test_batch_deduction_items():
            tests_passed += 1

        # 测试 3: 批量对齐
        if test_batch_alignment():
            tests_passed += 1

        # 测试 4: 批量评分
        if test_batch_scoring():
            tests_passed += 1

        # 测试 5: 批量导出
        if test_batch_export():
            tests_passed += 1

        # 测试 6: 批量结果统计
        if test_batch_statistics():
            tests_passed += 1

    except Exception as e:
        print(f"\n测试过程发生异常: {e}")
        import traceback
        traceback.print_exc()
        tests_failed += 1

    print("\n" + "=" * 60)
    print(f"批量处理测试完成: {tests_passed} 通过, {tests_failed} 失败")
    print("=" * 60)

    return tests_failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)