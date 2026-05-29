"""
模拟 HIS 数据生成器
生成模拟 HIS 结算 CSV 数据，用于测试对齐和台账生成流程
"""
import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any


class MockHISGenerator:
    """模拟 HIS 结算数据生成器"""

    # 科室列表
    DEPARTMENTS = ["内科", "外科", "儿科", "妇科", "骨科", "神经科", "眼科",
                   "耳鼻喉科", "皮肤科", "口腔科", "心内科", "呼吸科", "消化科"]

    # 医保项目目录（与扣款单对应）
    MEDICAL_ITEMS = [
        ("001001", "常规心电图检查", "检查费", 30.0),
        ("001002", "动态心电图检查", "检查费", 120.0),
        ("002001", "血常规检查", "检验费", 25.0),
        ("002002", "尿常规检查", "检验费", 20.0),
        ("002003", "生化全套检查", "检验费", 180.0),
        ("003001", "普通透视", "检查费", 15.0),
        ("003002", "数字化摄影(DR)", "检查费", 60.0),
        ("003003", "CT扫描", "检查费", 350.0),
        ("003004", "核磁共振成像", "检查费", 600.0),
        ("004001", "普通门诊诊察费", "诊察费", 10.0),
        ("004002", "专家门诊诊察费", "诊察费", 30.0),
        ("005001", "肌肉注射", "治疗费", 5.0),
        ("005002", "静脉输液", "治疗费", 15.0),
        ("005003", "静脉采血", "治疗费", 8.0),
    ]

    # 常见姓氏和名字
    SURNAMES = ["王", "李", "张", "刘", "陈", "杨", "赵", "黄", "周", "吴",
                "徐", "孙", "胡", "朱", "高", "林", "何", "郭", "马", "罗"]

    NAMES = ["伟", "芳", "娜", "敏", "静", "丽", "强", "磊", "军", "洋",
             "勇", "艳", "杰", "涛", "明", "超", "秀英", "桂英", "丹", "晨"]

    def __init__(self, output_dir: str = "."):
        self.output_dir = Path(output_dir)

    def generate_patient_id(self) -> str:
        """生成模拟患者ID（18位身份证号）"""
        area = f"{random.randint(110000, 659000):06d}"
        birth_date = date(
            random.randint(1950, 2010),
            random.randint(1, 12),
            random.randint(1, 28)
        )
        birth_str = birth_date.strftime("%Y%m%d")
        seq = f"{random.randint(0, 999):03d}"
        check = f"{random.randint(0, 9)}"
        return f"{area}{birth_str}{seq}{check}"

    def generate_patient_name(self) -> str:
        """生成模拟患者姓名"""
        surname = random.choice(self.SURNAMES)
        name = random.choice(self.NAMES)
        return surname + name

    def generate_hospital_code(self) -> str:
        """生成模拟医院编码"""
        return f"H{random.randint(10000, 99999)}"

    def generate_visit_id(self) -> str:
        """生成就诊ID"""
        return f"V{datetime.now().strftime('%Y%m%d')}{random.randint(1000, 9999)}"

    def generate_record_id(self) -> str:
        """生成记录ID"""
        return f"R{random.randint(100000, 999999)}"

    def generate_records(self, count: int = None) -> List[Dict[str, Any]]:
        """生成模拟 HIS 记录"""
        if count is None:
            count = random.randint(50, 200)

        records = []
        for i in range(count):
            # 选择医疗项目
            item_code, item_name, item_category, base_amount = random.choice(self.MEDICAL_ITEMS)

            # 生成结算日期（最近3个月内）
            days_ago = random.randint(0, 90)
            settlement_date = date.today() - timedelta(days=days_ago)

            # 结算金额（标准金额，可能有小幅浮动）
            settlement_amount = base_amount * random.uniform(0.95, 1.05)

            # 生成患者信息
            patient_id = self.generate_patient_id()
            patient_name = self.generate_patient_name()

            record = {
                'patient_id': patient_id,
                'patient_name': patient_name,
                'settlement_date': settlement_date.strftime('%Y-%m-%d'),
                'settlement_amount': round(settlement_amount, 2),
                'item_code': item_code,
                'item_name': item_name,
                'item_category': item_category,
                'hospital_code': self.generate_hospital_code(),
                'department': random.choice(self.DEPARTMENTS),
                'visit_id': self.generate_visit_id(),
                'record_id': self.generate_record_id(),
            }
            records.append(record)

        return records

    def export_to_csv(self, records: List[Dict[str, Any]], output_path: str = None):
        """导出到 CSV 文件"""
        if output_path is None:
            output_path = self.output_dir / "mock_his_data.csv"

        if not records:
            return

        fieldnames = [
            'patient_id', 'patient_name', 'settlement_date', 'settlement_amount',
            'item_code', 'item_name', 'item_category', 'hospital_code',
            'department', 'visit_id', 'record_id'
        ]

        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(records)

        return output_path

    def export_to_json(self, records: List[Dict[str, Any]], output_path: str = None):
        """导出到 JSON 文件（备用格式）"""
        import json

        if output_path is None:
            output_path = self.output_dir / "mock_his_data.json"

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(records, f, ensure_ascii=False, indent=2)

        return output_path

    def generate_with_deduction_pairs(self, deduction_data: List[Dict[str, Any]],
                                        match_rate: float = 0.7) -> List[Dict[str, Any]]:
        """
        生成与扣款单对应的 HIS 数据

        Args:
            deduction_data: 扣款单数据列表
            match_rate: 匹配率（70%的扣款记录能在HIS中找到对应）
        """
        his_records = []

        for deduction in deduction_data:
            # 按匹配率决定是否生成HIS记录
            if random.random() < match_rate:
                # 查找对应的项目
                item_code = None
                for item_info in self.MEDICAL_ITEMS:
                    if item_info[1] == deduction.get('item_name') or \
                       item_info[0] == deduction.get('item_code'):
                        item_code = item_info[0]
                        item_name = item_info[1]
                        item_category = item_info[2]
                        base_amount = item_info[3]
                        break

                if item_code is None:
                    item_code, item_name, item_category, base_amount = random.choice(self.MEDICAL_ITEMS)

                # 生成略有差异的金额（模拟HIS金额与扣款单金额不一致）
                amount_diff_ratio = random.uniform(-0.2, 0.2)  # -20% 到 +20% 差异
                his_amount = deduction['amount'] * (1 + amount_diff_ratio)

                record = {
                    'patient_id': deduction['patient_id'],
                    'patient_name': deduction['patient_name'],
                    'settlement_date': deduction['settlement_date'].strftime('%Y-%m-%d') \
                        if hasattr(deduction['settlement_date'], 'strftime') else \
                        deduction['settlement_date'],
                    'settlement_amount': round(his_amount, 2),
                    'item_code': item_code,
                    'item_name': item_name,
                    'item_category': item_category,
                    'hospital_code': deduction.get('hospital_code', self.generate_hospital_code()),
                    'department': deduction.get('department', random.choice(self.DEPARTMENTS)),
                    'visit_id': self.generate_visit_id(),
                    'record_id': self.generate_record_id(),
                }
                his_records.append(record)

        # 添加一些HIS有但扣款单没有的记录（约10%）
        extra_count = int(len(his_records) * 0.1)
        for _ in range(extra_count):
            item_code, item_name, item_category, base_amount = random.choice(self.MEDICAL_ITEMS)
            days_ago = random.randint(0, 90)
            record = {
                'patient_id': self.generate_patient_id(),
                'patient_name': self.generate_patient_name(),
                'settlement_date': (date.today() - timedelta(days=days_ago)).strftime('%Y-%m-%d'),
                'settlement_amount': round(base_amount * random.uniform(0.95, 1.05), 2),
                'item_code': item_code,
                'item_name': item_name,
                'item_category': item_category,
                'hospital_code': self.generate_hospital_code(),
                'department': random.choice(self.DEPARTMENTS),
                'visit_id': self.generate_visit_id(),
                'record_id': self.generate_record_id(),
            }
            his_records.append(record)

        return his_records


def main():
    """主函数"""
    script_dir = Path(__file__).parent
    generator = MockHISGenerator(output_dir=script_dir)

    print("正在生成模拟 HIS 数据...")

    # 生成独立随机数据
    records = generator.generate_records(count=100)
    output_path = generator.export_to_csv(records)
    print(f"HIS CSV 已保存到: {output_path}")

    # 同时生成一份 JSON 格式作为备用
    json_path = generator.export_to_json(records)
    print(f"HIS JSON 已保存到: {json_path}")

    print(f"共生成 {len(records)} 条 HIS 记录")


if __name__ == "__main__":
    main()