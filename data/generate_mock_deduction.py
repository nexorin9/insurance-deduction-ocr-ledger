"""
模拟扣款单图片生成器
使用 PIL 生成模拟医保扣款单图片，用于测试 OCR 识别流程
"""
import os
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any
from PIL import Image, ImageDraw, ImageFont

# 常用中文字体（回退到默认字体）
DEFAULT_FONT_SIZE = 20
TITLE_FONT_SIZE = 28
SMALL_FONT_SIZE = 16


class MockDeductionGenerator:
    """模拟扣款单图片生成器"""

    # 常见姓氏和名字
    SURNAMES = ["王", "李", "张", "刘", "陈", "杨", "赵", "黄", "周", "吴",
                "徐", "孙", "胡", "朱", "高", "林", "何", "郭", "马", "罗"]

    NAMES = ["伟", "芳", "娜", "敏", "静", "丽", "强", "磊", "军", "洋",
             "勇", "艳", "杰", "涛", "明", "超", "秀英", "桂英", "丹", "晨"]

    # 科室列表
    DEPARTMENTS = ["内科", "外科", "儿科", "妇科", "骨科", "神经科", "眼科",
                   "耳鼻喉科", "皮肤科", "口腔科", "心内科", "呼吸科", "消化科"]

    # 医保项目目录（简化版）
    MEDICAL_ITEMS = [
        ("001001", "常规心电图检查", 30.0),
        ("001002", "动态心电图检查", 120.0),
        ("002001", "血常规检查", 25.0),
        ("002002", "尿常规检查", 20.0),
        ("002003", "生化全套检查", 180.0),
        ("003001", "普通透视", 15.0),
        ("003002", "数字化摄影(DR)", 60.0),
        ("003003", "CT扫描", 350.0),
        ("003004", "核磁共振成像", 600.0),
        ("004001", "普通门诊诊察费", 10.0),
        ("004002", "专家门诊诊察费", 30.0),
        ("005001", "肌肉注射", 5.0),
        ("005002", "静脉输液", 15.0),
        ("005003", "静脉采血", 8.0),
    ]

    # 扣款原因代码和描述
    DEDUCTION_REASONS = [
        ("A1", "项目与医保目录不符"),
        ("A2", "适应证不符合"),
        ("A3", "金额超标准"),
        ("A4", "项目限定人群不符"),
        ("A5", "需先申请后使用"),
        ("A6", "非急诊使用限制项目"),
        ("A7", "超出限定次数"),
        ("A8", "分解住院"),
    ]

    def __init__(self, output_dir: str = "."):
        self.output_dir = Path(output_dir)
        self.width = 800
        self.height = 1100

    def generate_patient_id(self) -> str:
        """生成模拟患者ID（18位身份证号）"""
        # 地区码（随机）
        area = f"{random.randint(110000, 659000):06d}"
        # 出生日期
        birth_date = date(
            random.randint(1950, 2010),
            random.randint(1, 12),
            random.randint(1, 28)
        )
        birth_str = birth_date.strftime("%Y%m%d")
        # 顺序码
        seq = f"{random.randint(0, 999):03d}"
        # 校验码（随机）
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

    def select_random_items(self, count: int = None) -> List[tuple]:
        """随机选择医疗项目"""
        if count is None:
            count = random.randint(3, 8)
        items = []
        selected = set()
        for _ in range(count):
            item = random.choice(self.MEDICAL_ITEMS)
            if item[0] not in selected:
                items.append(item)
                selected.add(item[0])
        return items

    def select_deduction_reason(self) -> tuple:
        """随机选择扣款原因"""
        return random.choice(self.DEDUCTION_REASONS)

    def draw_header(self, draw: ImageDraw.ImageDraw, title: str = "医保扣款通知单"):
        """绘制表头"""
        # 标题
        draw.text(
            (self.width // 2 - 80, 30),
            title,
            fill=(0, 0, 0),
            font=ImageFont.load_default()
        )
        # 分隔线
        draw.line([(50, 70), (self.width - 50, 70)], fill=(0, 0, 0), width=2)

    def draw_patient_info(self, draw: ImageDraw.ImageDraw, data: Dict[str, Any]):
        """绘制患者信息区域"""
        y = 90
        draw.text((50, y), "【患者信息】", fill=(0, 0, 0))
        y += 30

        info_items = [
            ("患者姓名:", data['patient_name']),
            ("患者ID:", data['patient_id']),
            ("医院编码:", data['hospital_code']),
            ("科  室:", data['department']),
        ]

        for label, value in info_items:
            draw.text((70, y), label, fill=(50, 50, 50))
            draw.text((180, y), value, fill=(0, 0, 0))
            y += 28

        return y

    def draw_items_table(self, draw: ImageDraw.ImageDraw, data: List[Dict[str, Any]], start_y: int):
        """绘制扣款项目表格"""
        y = start_y
        draw.text((50, y), "【扣款明细】", fill=(0, 0, 0))
        y += 30

        # 表头
        headers = ["项目编码", "项目名称", "扣款金额", "扣款原因"]
        header_x = [50, 150, 420, 520]
        draw.line([(40, y), (self.width - 40, y)], fill=(100, 100, 100))
        for i, header in enumerate(headers):
            draw.text((header_x[i], y), header, fill=(0, 0, 0))
        y += 25

        # 数据行
        for item in data:
            draw.text((header_x[0], y), item['item_code'], fill=(0, 0, 0))
            # 项目名称超长截断
            item_name = item['item_name'][:10] + "..." if len(item['item_name']) > 10 else item['item_name']
            draw.text((header_x[1], y), item_name, fill=(0, 0, 0))
            draw.text((header_x[2], y), f"¥{item['amount']:.2f}", fill=(0, 0, 0))
            draw.text((header_x[3], y), item['reason_code'], fill=(80, 80, 80))
            y += 25
            draw.line([(40, y), (self.width - 40, y)], fill=(200, 200, 200))

        return y

    def draw_footer(self, draw: ImageDraw.ImageDraw, settlement_date: date, start_y: int):
        """绘制页脚"""
        y = start_y + 20
        draw.line([(40, y), (self.width - 40, y)], fill=(100, 100, 100))
        y += 15
        draw.text((50, y), f"结算日期: {settlement_date.strftime('%Y年%m月%d日')}", fill=(0, 0, 0))
        y += 30
        draw.text((50, y), f"生成时间: {datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')}", fill=(100, 100, 100))

    def generate_single_image(self, output_path: str = None) -> Dict[str, Any]:
        """生成一张模拟扣款单图片"""
        # 生成随机数据
        patient_name = self.generate_patient_name()
        patient_id = self.generate_patient_id()
        hospital_code = self.generate_hospital_code()
        department = random.choice(self.DEPARTMENTS)
        settlement_date = date(
            random.randint(2024, 2025),
            random.randint(1, 12),
            random.randint(1, 28)
        )

        # 生成扣款项目
        items = self.select_random_items()
        item_data = []
        for item_code, item_name, base_amount in items:
            reason = self.select_deduction_reason()
            # 模拟扣款金额（原价的10%-50%）
            deduction_amount = base_amount * random.uniform(0.1, 0.5)
            item_data.append({
                'item_code': item_code,
                'item_name': item_name,
                'amount': deduction_amount,
                'reason_code': reason[0],
                'reason_desc': reason[1],
            })

        # 创建图片
        img = Image.new('RGB', (self.width, self.height), color='white')
        draw = ImageDraw.Draw(img)

        # 绘制各区域
        self.draw_header(draw)
        y = self.draw_patient_info(draw, {
            'patient_name': patient_name,
            'patient_id': patient_id,
            'hospital_code': hospital_code,
            'department': department,
        })
        y = self.draw_items_table(draw, item_data, y)
        self.draw_footer(draw, settlement_date, y)

        # 保存图片
        if output_path is None:
            output_path = self.output_dir / "mock_deduction_sample.png"
        img.save(output_path)

        return {
            'patient_name': patient_name,
            'patient_id': patient_id,
            'hospital_code': hospital_code,
            'department': department,
            'settlement_date': settlement_date,
            'items': item_data,
        }

    def generate_batch(self, count: int, output_prefix: str = "deduction"):
        """批量生成扣款单图片"""
        results = []
        for i in range(count):
            output_path = self.output_dir / f"{output_prefix}_{i+1:03d}.png"
            result = self.generate_single_image(str(output_path))
            results.append(result)
        return results


def main():
    """主函数"""
    script_dir = Path(__file__).parent
    generator = MockDeductionGenerator(output_dir=script_dir)

    print("正在生成模拟扣款单图片...")
    result = generator.generate_single_image()

    print(f"图片已保存到: {script_dir / 'mock_deduction_sample.png'}")
    print(f"患者姓名: {result['patient_name']}")
    print(f"患者ID: {result['patient_id']}")
    print(f"结算日期: {result['settlement_date']}")
    print(f"扣款项目数: {len(result['items'])}")


if __name__ == "__main__":
    main()