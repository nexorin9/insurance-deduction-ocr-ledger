"""字段提取器测试"""
import pytest
from field_extractor import FieldExtractor, ExtractionResult, extract_fields_from_text


class TestFieldExtractor:
    """字段提取器测试类"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.extractor = FieldExtractor()

    def test_extract_patient_id(self):
        """测试患者ID提取"""
        text = "患者ID：100123456789"
        result = self.extractor.extract(text)
        assert result.patient_id == "100123456789"

    def test_extract_patient_name(self):
        """测试患者姓名提取"""
        text = "患者姓名：张三"
        result = self.extractor.extract(text)
        assert result.patient_name == "张三"

    def test_extract_settlement_date(self):
        """测试结算日期提取"""
        text = "结算日期：2024-01-15"
        result = self.extractor.extract(text)
        assert result.settlement_date is not None
        assert result.settlement_date.year == 2024
        assert result.settlement_date.month == 1
        assert result.settlement_date.day == 15

    def test_extract_settlement_amount(self):
        """测试扣款金额提取"""
        text = "扣款金额：¥1250.00"
        result = self.extractor.extract(text)
        assert result.settlement_amount == 1250.00

    def test_extract_item_code(self):
        """测试项目编码提取"""
        text = "项目编码：310000009"
        result = self.extractor.extract(text)
        assert result.item_code == "310000009"

    def test_extract_deduction_reason(self):
        """测试扣款原因提取"""
        text = "扣款原因：项目适应证不符"
        result = self.extractor.extract(text)
        assert result.deduction_reason_code == "R001"
        assert "适应证" in result.deduction_reason_desc

    def test_extract_department(self):
        """测试科室提取"""
        text = "科室：放射科"
        result = self.extractor.extract(text)
        assert result.department == "放射科"

    def test_extract_hospital_code(self):
        """测试医院编码提取"""
        text = "医院编码：H0001"
        result = self.extractor.extract(text)
        assert result.hospital_code == "H0001"

    def test_extract_complete_deduction(self):
        """测试完整扣款单字段提取"""
        text = """患者姓名：张三
患者ID：100123456789
结算日期：2024-01-15
扣款金额：¥1250.00
项目编码：310000009
项目名称：计算机体层成像（CT）
扣款原因：项目适应证不符
科室：放射科
医院编码：H0001"""

        result = self.extractor.extract(text)

        assert result.patient_id == "100123456789"
        assert result.patient_name == "张三"
        assert result.settlement_date is not None
        assert result.settlement_amount == 1250.00
        assert result.item_code == "310000009"
        assert result.item_name is not None
        assert result.deduction_reason_code == "R001"
        assert result.department == "放射科"
        assert result.hospital_code == "H0001"
        assert result.get_overall_confidence() > 0.5

    def test_extract_with_alternate_formats(self):
        """测试替代格式提取"""
        # 替代ID格式
        text = "ID:100123456789"
        result = self.extractor.extract(text)
        assert result.patient_id == "100123456789"

        # 替代金额格式
        text = "金额：1,250.00元"
        result = self.extractor.extract(text)
        assert result.settlement_amount == 1250.00

    def test_extract_missing_fields(self):
        """测试缺少字段的情况"""
        text = "患者姓名：张三"
        result = self.extractor.extract(text)
        assert not result.success
        assert "缺少必填字段" in result.error_message

    def test_extract_low_confidence(self):
        """测试低置信度情况"""
        text = "测试文本没有有效字段"
        result = self.extractor.extract(text)
        assert not result.success

    def test_to_deduction_item(self):
        """测试转换为 DeductionItem"""
        text = """患者ID：100123456789
患者姓名：张三
结算日期：2024-01-15
扣款金额：1250.00
项目编码：310000009
扣款原因：项目适应证不符"""

        result = self.extractor.extract(text)
        item = self.extractor.to_deduction_item(result, ocr_confidence=0.85)

        assert item.patient_id == "100123456789"
        assert item.patient_name == "张三"
        assert item.settlement_amount == 1250.00
        assert item.item_code == "310000009"
        assert item.ocr_confidence == 0.85

    def test_convenience_function(self):
        """测试便捷函数"""
        text = "患者ID：100123456789"
        result = extract_fields_from_text(text)
        assert result.patient_id == "100123456789"


class TestExtractionConfidence:
    """提取置信度测试"""

    def test_confidence_calculation(self):
        """测试置信度计算"""
        result = ExtractionResult()
        assert result.get_overall_confidence() == 0.0

        result.confidences = []
        # 手动添加置信度
        from field_extractor import ExtractionConfidence
        result.confidences.append(ExtractionConfidence("field1", 0.8))
        result.confidences.append(ExtractionConfidence("field2", 0.6))
        assert abs(result.get_overall_confidence() - 0.7) < 0.01


if __name__ == "__main__":
    pytest.main([__file__, "-v"])