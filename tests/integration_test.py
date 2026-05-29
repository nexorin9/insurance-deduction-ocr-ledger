"""
集成测试：端到端流程测试
从模拟扣款单图片到最终台账报告的完整集成测试
"""
import os
import sys
import json
from datetime import date
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.models import DifferenceType, DeductionItem
from src.ocr_engine import OCREngine
from src.field_extractor import FieldExtractor
from src.his_reader import read_his_data
from src.alignment_engine import AlignmentEngine
from src.rule_engine import RuleEngine
from src.ledger_exporter import LedgerExporter
from src.html_report_generator import HtmlReportGenerator
from src.llm_helper import LLMHelper


def create_mock_deduction_items():
    """创建模拟扣款单数据（用于测试对齐）"""
    deductions = [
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
        DeductionItem(
            patient_id="999999999999999999",
            patient_name="测试患者",
            settlement_date=date(2026, 5, 1),
            settlement_amount=100.0,
            item_code="999999",
            item_name="测试项目",
            deduction_reason_code="R999",
            deduction_reason_desc="其他",
            ocr_confidence=0.75,
            department="测试科"
        ),
    ]
    return deductions


def test_ocr_and_field_extraction():
    """测试 OCR 识别 + 字段提取流程"""
    print("\n=== 测试 OCR + 字段提取 ===")

    # 使用模拟 OCR 引擎
    ocr = OCREngine()
    extractor = FieldExtractor()

    # 模拟扣款单图片路径
    mock_image_path = project_root / "data" / "mock_deduction_sample.png"

    # 由于 PaddleOCR 可能不可用，我们使用 mock 模式
    # 模拟 OCR 识别过程
    mock_text = """患者ID：457569200011091654
患者姓名：吴伟
结算日期：2026-04-10
扣款金额：¥26.10
项目编码：002001
项目名称：血常规检查
扣款原因：项目适应证不符
科室：口腔科"""

    # 字段提取
    extraction = extractor.extract(mock_text, mock_text)

    print(f"患者ID: {extraction.patient_id}")
    print(f"患者姓名: {extraction.patient_name}")
    print(f"结算日期: {extraction.settlement_date}")
    print(f"扣款金额: {extraction.settlement_amount}")
    print(f"项目编码: {extraction.item_code}")
    print(f"项目名称: {extraction.item_name}")
    print(f"提取成功率: {'是' if extraction.success else '否'}")

    # 转换为 DeductionItem
    deduction_item = extractor.to_deduction_item(extraction, ocr_confidence=0.85)
    print(f"DeductionItem 患者姓名: {deduction_item.patient_name}")

    assert extraction.patient_id == "457569200011091654", "患者ID提取错误"
    assert extraction.patient_name == "吴伟", "患者姓名提取错误"
    assert extraction.success, "字段提取应该成功"

    print("✓ OCR + 字段提取测试通过")
    return True


def test_his_data_loading_and_alignment():
    """测试 HIS 数据读取 + 对齐流程"""
    print("\n=== 测试 HIS 数据读取 + 对齐 ===")

    # 读取 HIS 数据
    his_data_path = project_root / "data" / "mock_his_data.json"

    if not his_data_path.exists():
        print(f"警告: HIS 数据文件不存在: {his_data_path}")
        return False

    his_records = read_his_data(str(his_data_path))
    print(f"读取 HIS 记录数: {len(his_records)}")
    assert len(his_records) > 0, "应该读取到 HIS 记录"

    # 创建模拟扣款单数据
    deductions = create_mock_deduction_items()
    print(f"扣款单记录数: {len(deductions)}")

    # 对齐
    alignment_engine = AlignmentEngine()
    diff_records = alignment_engine.align(deductions, his_records)
    print(f"差异记录数: {len(diff_records)}")

    # 验证对齐结果
    for record in diff_records:
        print(f"  患者ID: {record.patient_id}, 类型: {record.difference_type.value}, "
              f"扣款: {record.deduction_amount}, HIS: {record.his_amount}, "
              f"差异: {record.amount_diff}")

    assert len(diff_records) > 0, "应该生成差异记录"

    print("✓ HIS 数据读取 + 对齐测试通过")
    return diff_records


def test_rule_engine_scoring(diff_records):
    """测试规则引擎评分流程"""
    print("\n=== 测试规则引擎评分 ===")

    rule_engine = RuleEngine()

    scored_records = []
    for record in diff_records:
        score = rule_engine.apply_rules(record)
        record.appeal_score = score.total_score

        print(f"  患者ID: {record.patient_id}, 评分: {score.total_score}, "
              f"级别: {score.appeal_level.value}")
        print(f"    扣分原因: {', '.join(score.deductions) if score.deductions else '无'}")

        scored_records.append((record, score))

    # 验证评分
    for record, score in scored_records:
        assert 0 <= score.total_score <= 100, f"评分应该在 0-100 范围内: {score.total_score}"

    print("✓ 规则引擎评分测试通过")
    return scored_records


def test_csv_export(scored_records):
    """测试 CSV 导出流程"""
    print("\n=== 测试 CSV 导出 ===")

    records = [r for r, _ in scored_records]
    exporter = LedgerExporter()
    exporter.load_records(records)

    # 导出到临时文件
    csv_path = project_root / "data" / "test_output.csv"
    count = exporter.export_to_csv(str(csv_path))
    print(f"导出记录数: {count}")

    assert count > 0, "应该导出记录"
    assert csv_path.exists(), "CSV 文件应该被创建"

    # 读取并验证 CSV 内容
    with open(csv_path, 'r', encoding='utf-8-sig') as f:
        content = f.read()
        print(f"CSV 前 500 字符:\n{content[:500]}")

    # 清理测试文件
    if csv_path.exists():
        os.remove(csv_path)

    print("✓ CSV 导出测试通过")
    return True


def test_html_report_generation(scored_records):
    """测试 HTML 报告生成流程"""
    print("\n=== 测试 HTML 报告生成 ===")

    records = [r for r, _ in scored_records]
    generator = HtmlReportGenerator()

    # 生成报告
    html_path = project_root / "data" / "test_report.html"
    result_path = generator.generate_report(
        records,
        str(html_path),
        data_source="集成测试数据"
    )
    print(f"报告生成路径: {result_path}")

    assert html_path.exists(), "HTML 报告应该被创建"

    # 读取并验证 HTML 内容
    with open(html_path, 'r', encoding='utf-8') as f:
        content = f.read()
        print(f"HTML 长度: {len(content)} 字符")
        assert "医保扣款异议台账" in content, "报告应包含标题"
        assert "集成测试数据" in content, "报告应包含数据来源"

    # 清理测试文件
    if html_path.exists():
        os.remove(html_path)

    print("✓ HTML 报告生成测试通过")
    return True


def test_llm_helper_mock():
    """测试 LLM 辅助层（mock 模式）"""
    print("\n=== 测试 LLM 辅助层（Mock 模式）===")

    llm = LLMHelper()  # 不提供 API key，使用 mock 模式

    # 创建测试数据
    from src.models import DifferenceRecord, DifferenceType

    record = DifferenceRecord(
        patient_id="457569200011091654",
        settlement_date=date(2026, 4, 10),
        item_code="002001",
        difference_type=DifferenceType.AMOUNT_DIFF,
        deduction_amount=26.10,
        his_amount=25.00,
        amount_diff=1.10,
        match_confidence=0.9
    )

    from src.models import AppealScore, AppealLevel
    score = AppealScore(
        total_score=75,
        appeal_level=AppealLevel.HIGH,
        catalog_match=100,
        indication_match=100,
        amount_valid=50,
        documentation=100,
        deductions=["金额略超标准范围"],
        summary="金额合规得分偏低",
        recommendation="建议补充计费依据后申诉"
    )

    result = llm.generate_appeal_reason(record, score, use_llm=False)

    print(f"生成成功: {result.success}")
    print(f"来源: {result.source}")
    print(f"申诉理由: {result.reason[:200]}...")

    assert result.success, "应该成功生成申诉理由"
    assert result.source == "rule_based", "应该是基于规则的生成"

    print("✓ LLM 辅助层测试通过")
    return True


def run_all_tests():
    """运行所有集成测试"""
    print("=" * 60)
    print("医保扣款 OCR 异议台账生成器 - 端到端集成测试")
    print("=" * 60)

    tests_passed = 0
    tests_failed = 0

    try:
        # 测试 1: OCR + 字段提取
        if test_ocr_and_field_extraction():
            tests_passed += 1

        # 测试 2: HIS 数据读取 + 对齐
        diff_records = test_his_data_loading_and_alignment()
        if not diff_records:
            tests_failed += 1
            diff_records = []

        # 测试 3: 规则引擎评分
        if diff_records:
            scored_records = test_rule_engine_scoring(diff_records)
            if scored_records:
                tests_passed += 1
            else:
                tests_failed += 1
                scored_records = []
        else:
            tests_failed += 1
            scored_records = []

        # 测试 4: CSV 导出
        if scored_records and test_csv_export(scored_records):
            tests_passed += 1
        else:
            tests_failed += 1

        # 测试 5: HTML 报告生成
        if scored_records and test_html_report_generation(scored_records):
            tests_passed += 1
        else:
            tests_failed += 1

        # 测试 6: LLM 辅助层
        if test_llm_helper_mock():
            tests_passed += 1
        else:
            tests_failed += 1

    except Exception as e:
        print(f"\n测试过程发生异常: {e}")
        import traceback
        traceback.print_exc()
        tests_failed += 1

    print("\n" + "=" * 60)
    print(f"集成测试完成: {tests_passed} 通过, {tests_failed} 失败")
    print("=" * 60)

    return tests_failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)