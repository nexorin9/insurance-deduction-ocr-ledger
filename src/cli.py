"""
医保扣款单 OCR 异议台账生成器 - CLI 彩色界面
支持引导式操作：导入扣款单 → OCR 识别 → 选择对齐文件 → 生成台账
"""
import sys
import os
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.panel import Panel
from rich.table import Table
from rich import box

from src.models import DeductionItem, HISRecord, DifferenceRecord
from src.preprocessor import ImagePreprocessor
from src.ocr_engine import OCREngine
from src.field_extractor import FieldExtractor
from src.his_reader import HISReader, read_his_data_chunked, get_memory_usage_mb
from src.alignment_engine import AlignmentEngine, AlignmentConfig, align_deductions_streaming
from src.rule_engine import RuleEngine
from src.llm_helper import LLMHelper, create_llm_helper
from src.ledger_exporter import LedgerExporter
from src.html_report_generator import HtmlReportGenerator
from src.ocr_cache import BatchOCRProcessor


console = Console()


def print_banner():
    """打印横幅"""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║         医保扣款单 OCR 异议台账生成器  v1.0                    ║
║         Insurance Deduction OCR Ledger Generator             ║
╚══════════════════════════════════════════════════════════════╝
    """
    console.print(banner, style="bold cyan")


def print_step(step_num: int, total: int, description: str):
    """打印步骤信息"""
    console.print(f"\n[bold cyan]步骤 {step_num}/{total}:[/bold cyan] {description}")


def confirm(message: str) -> bool:
    """确认提示"""
    return click.confirm(f"[yellow]{message}[/yellow]", default=True)


@click.group()
@click.version_option(version="1.0.0")
def cli():
    """医保扣款单 OCR 异议台账生成器

    对纸质/扫描件医保扣款单进行 OCR 识别，与 HIS 结算数据对齐，
    自动生成异议台账（申诉可行性评分 + 申诉理由草稿）。
    """
    pass


@cli.command()
@click.option('--image', '-i', type=click.Path(exists=True), required=True,
              help='扣款单图片或 PDF 文件路径')
@click.option('--his-data', '-h', type=click.Path(exists=True), required=True,
              help='HIS 结算数据文件（CSV/JSON/Excel）')
@click.option('--output', '-o', type=click.Path(), default='./output',
              help='输出目录路径（默认：./output）')
@click.option('--format', '-f', type=click.Choice(['csv', 'html', 'both']), default='both',
              help='输出格式（默认：both）')
@click.option('--use-llm', is_flag=True, default=False,
              help='启用 LLM 生成申诉理由（如未设置 API key 则使用 mock 模式）')
@click.option('--catalog', '-c', type=click.Path(exists=True),
              help='医保目录 YAML 文件路径（可选）')
@click.option('--large-file', is_flag=True, default=False,
              help='启用大文件模式（分块处理，避免 OOM）')
@click.option('--chunk-size', type=int, default=10000,
              help='大文件模式下的分块大小（默认：10000）')
def process(image: str, his_data: str, output: str, format: str, use_llm: bool, catalog: str, large_file: bool, chunk_size: int):
    """处理扣款单并生成异议台账"""
    print_banner()

    output_path = Path(output)
    output_path.mkdir(parents=True, exist_ok=True)

    try:
        # 步骤 1：图像预处理
        print_step(1, 5, "图像预处理")
        console.print("[dim]正在加载并预处理图像...[/dim]")

        preprocessor = ImagePreprocessor()
        processed_image = preprocessor.process(image)

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task("预处理完成", total=1)
            progress.update(task, completed=1)

        console.print(f"[green]✓[/green] 图像预处理完成")

        # 步骤 2：OCR 识别
        print_step(2, 5, "OCR 文字识别")

        ocr_engine = OCREngine()
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:
            task = progress.add_task("OCR 识别中...", total=100)
            ocr_result = ocr_engine.recognize(processed_image)
            progress.update(task, completed=100)

        console.print(f"[green]✓[/green] OCR 识别完成，检测到 {len(ocr_result.text_blocks)} 个文本块")

        # 步骤 3：字段提取
        print_step(3, 5, "关键字段提取")

        field_extractor = FieldExtractor()
        deduction_items = field_extractor.extract(ocr_result)

        console.print(f"[green]✓[/green] 提取到 {len(deduction_items)} 条扣款记录")

        if not deduction_items:
            console.print("[yellow]警告：未能从图像中提取到扣款记录，请检查图片质量[/yellow]")
            if confirm("是否继续处理？"):
                pass
            else:
                console.print("[red]操作已取消[/red]")
                return

        # 步骤 4：HIS 数据读取与对齐
        print_step(4, 5, "HIS 数据读取与差异对齐")

        if large_file:
            console.print(f"[dim]大文件模式：分块大小 {chunk_size}[/dim]")
            try:
                mem_before = get_memory_usage_mb()
                console.print(f"[dim]处理前内存使用：{mem_before:.1f} MB[/dim]")
            except Exception:
                mem_before = None

            # 流式对齐模式
            his_chunk_gen = read_his_data_chunked(his_data, chunk_size)
            difference_records = list(align_deductions_streaming(
                deduction_items,
                his_chunk_gen,
                AlignmentConfig()
            ))

            try:
                mem_after = get_memory_usage_mb()
                if mem_before:
                    console.print(f"[dim]处理后内存使用：{mem_after:.1f} MB（增量：{mem_after - mem_before:.1f} MB）[/dim]")
            except Exception:
                pass

            console.print(f"[green]✓[/green] 发现 {len(difference_records)} 条差异记录（流式处理）")
        else:
            his_reader = HISReader()
            his_records = his_reader.read(his_data)
            console.print(f"[dim]已加载 {len(his_records)} 条 HIS 记录[/dim]")

            alignment_engine = AlignmentEngine(AlignmentConfig())
            difference_records = alignment_engine.align(deduction_items, his_records)
            console.print(f"[green]✓[/green] 发现 {len(difference_records)} 条差异记录")

        # 统计差异类型
        diff_stats = {}
        for record in difference_records:
            diff_type = record.difference_type.value
            diff_stats[diff_type] = diff_stats.get(diff_type, 0) + 1

        # 显示差异统计表
        stats_table = Table(title="差异类型统计", box=box.ROUNDED)
        stats_table.add_column("差异类型", style="cyan")
        stats_table.add_column("数量", justify="right", style="green")
        for diff_type, count in diff_stats.items():
            stats_table.add_row(diff_type, str(count))
        console.print(stats_table)

        # 步骤 5：申诉评分与报告生成
        print_step(5, 5, "申诉评分与台账生成")

        # 初始化规则引擎
        rule_engine = RuleEngine(catalog_yaml_path=catalog)

        # LLM 辅助器
        llm_helper = create_llm_helper() if use_llm else None

        # 计算申诉评分
        scored_records = []
        for record in difference_records:
            score = rule_engine.apply_rules(record)
            record.appeal_score = score.total_score

            # 生成申诉理由
            if record.appeal_score >= 50:
                if llm_helper:
                    reason_draft = llm_helper.generate_appeal_reason(record, score, use_llm=True)
                else:
                    reason_draft = llm_helper.generate_appeal_reason(record, score, use_llm=False)
                record.appeal_reason = reason_draft.reason
            else:
                record.appeal_reason = score.recommendation

            scored_records.append(record)

        # 排序：按申诉评分降序
        scored_records.sort(key=lambda r: r.appeal_score, reverse=True)

        # 输出结果
        console.print("\n[bold]生成台账报告...[/bold]")

        if format in ('csv', 'both'):
            exporter = LedgerExporter()
            csv_path = output_path / 'deduction_ledger.csv'
            exporter.export_to_csv(scored_records, str(csv_path))
            console.print(f"[green]✓[/green] CSV 台账已保存至: {csv_path}")

        if format in ('html', 'both'):
            html_gen = HtmlReportGenerator()
            html_path = output_path / 'deduction_ledger_report.html'
            html_gen.generate_report(scored_records, str(html_path))
            console.print(f"[green]✓[/green] HTML 报告已保存至: {html_path}")

        # 最终摘要
        console.print("\n[bold green]处理完成！[/bold green]")
        summary_table = Table(title="处理摘要", box=box.ROUNDED)
        summary_table.add_column("指标", style="cyan")
        summary_table.add_column("数值", justify="right", style="green")
        summary_table.add_row("扣款记录总数", str(len(deduction_items)))
        summary_table.add_row("HIS 记录总数", str(len(his_records)))
        summary_table.add_row("差异记录总数", str(len(difference_records)))
        summary_table.add_row("高可行性申诉（≥70分）", str(sum(1 for r in scored_records if r.appeal_score >= 70)))
        summary_table.add_row("中可行性申诉（40-69分）", str(sum(1 for r in scored_records if 40 <= r.appeal_score < 70)))
        summary_table.add_row("低可行性申诉（<40分）", str(sum(1 for r in scored_records if r.appeal_score < 40)))
        console.print(summary_table)

    except Exception as e:
        console.print(f"[bold red]错误：[/bold red] {str(e)}")
        console.print("[dim]请检查输入文件是否正确，或添加 --verbose 参数查看详细错误信息[/dim]")
        raise


@cli.command()
def wizard():
    """交互式配置向导（首次运行时引导用户设置）"""
    console.print(Panel.fit(
        "[bold cyan]医保扣款单异议台账生成器 - 配置向导[/bold cyan]\n\n"
        "本向导将帮助您配置系统参数。",
        title="欢迎"
    ))

    config = {}

    # 配置 HIS 数据路径
    console.print("\n[bold]第一步：HIS 数据配置[/bold]")
    his_path = click.prompt("请输入 HIS 数据文件路径（或直接回车跳过）", default="", show_default=False)
    config['his_data_path'] = his_path if his_path else None

    # 配置医保目录
    console.print("\n[bold]第二步：医保目录配置[/bold]")
    catalog_path = click.prompt("请输入医保目录 YAML 文件路径（或直接回车跳过）", default="", show_default=False)
    config['catalog_path'] = catalog_path if catalog_path else None

    # 配置 LLM API Key
    console.print("\n[bold]第三步：LLM 配置[/bold]")
    use_llm = confirm("是否启用 LLM 生成申诉理由？")
    config['use_llm'] = use_llm

    if use_llm:
        api_key = click.prompt("请输入 Anthropic API Key（或直接回车使用环境变量）",
                               default="", show_default=False, hide_input=True)
        config['api_key'] = api_key if api_key else None

    # 保存配置
    config_file = Path.home() / '.insurance_deduction_ocr_ledger' / 'config.yaml'
    if confirm("是否保存配置以便下次使用？"):
        config_file.parent.mkdir(parents=True, exist_ok=True)
        import yaml
        with open(config_file, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, allow_unicode=True)
        console.print(f"[green]✓[/green] 配置已保存至: {config_file}")

    console.print("\n[bold green]配置完成！[/bold green]")
    console.print("您可以使用以下命令开始处理扣款单：")
    console.print("[cyan]python main.py process --image <图片路径> --his-data <HIS数据路径>[/cyan]")


@cli.command()
@click.option('--image', '-i', type=click.Path(exists=True), help='扣款单图片路径（预览模式）')
def preview(image: str):
    """预览扣款单图片（CLI 模式下）"""
    if not image:
        console.print("[red]错误：需要提供图片路径（--image）[/red]")
        return

    console.print(f"[dim]正在加载图片: {image}[/dim]")

    try:
        preprocessor = ImagePreprocessor()
        processed = preprocessor.process(image)

        ocr_engine = OCREngine()
        result = ocr_engine.recognize(processed)

        console.print(f"\n[green]检测到 {len(result.blocks)} 个文本区域：[/green]\n")

        for i, block in enumerate(result.blocks[:10], 1):
            console.print(f"[cyan]{i}.[/cyan] {block.text[:80]}...")

        if len(result.blocks) > 10:
            console.print(f"\n[dim]... 还有 {len(result.blocks) - 10} 个文本区域[/dim]")

    except Exception as e:
        console.print(f"[red]预览失败: {str(e)}[/red]")


@cli.command()
@click.option('--batch-dir', '-d', type=click.Path(exists=True), required=True,
              help='包含扣款单图片的目录路径')
@click.option('--his-data', '-h', type=click.Path(exists=True), required=True,
              help='HIS 结算数据文件（CSV/JSON/Excel）')
@click.option('--output', '-o', type=click.Path(), default='./output',
              help='输出目录路径（默认：./output）')
@click.option('--format', '-f', type=click.Choice(['csv', 'html', 'both']), default='both',
              help='输出格式（默认：both）')
@click.option('--use-llm', is_flag=True, default=False,
              help='启用 LLM 生成申诉理由（如未设置 API key 则使用 mock 模式）')
@click.option('--catalog', '-c', type=click.Path(exists=True),
              help='医保目录 YAML 文件路径（可选）')
@click.option('--workers', '-w', type=int, default=4,
              help='最大并发数（默认：4）')
@click.option('--no-cache', is_flag=True, default=False,
              help='禁用 OCR 缓存')
def batch(batch_dir: str, his_data: str, output: str, format: str, use_llm: bool, catalog: str, workers: int, no_cache: bool):
    """批量处理多个扣款单图片，生成汇总台账"""
    print_banner()

    output_path = Path(output)
    output_path.mkdir(parents=True, exist_ok=True)

    try:
        # 批量 OCR 处理
        print_step(1, 4, "批量 OCR 识别")
        console.print(f"[dim]正在扫描目录: {batch_dir}[/dim]")

        batch_processor = BatchOCRProcessor(max_workers=workers)
        if no_cache:
            batch_processor.cache = None

        results = batch_processor.process_directory(batch_dir, show_progress=True)
        console.print(f"[green]✓[/green] 完成 {len(results)} 张图片的 OCR 识别")

        # 显示缓存统计
        if batch_processor.cache:
            stats = batch_processor.get_cache_stats()
            console.print(f"[dim]缓存统计: {stats['entries']} 条记录，约 {stats['cache_size_mb']:.2f} MB[/dim]")

        # 汇总所有扣款记录
        all_deduction_items = []
        for image_path, ocr_result in results:
            if not ocr_result.success:
                console.print(f"[yellow]警告：图片 {image_path} OCR 识别失败[/yellow]")
                continue

            field_extractor = FieldExtractor()
            deduction_items = field_extractor.extract(ocr_result)
            for item in deduction_items:
                item.source_image = image_path
            all_deduction_items.extend(deduction_items)

        console.print(f"[green]✓[/green] 共提取到 {len(all_deduction_items)} 条扣款记录")

        if not all_deduction_items:
            console.print("[red]错误：未能从任何图片中提取到扣款记录[/red]")
            return

        # 步骤 2：HIS 数据读取与对齐
        print_step(2, 4, "HIS 数据读取与差异对齐")

        his_reader = HISReader()
        his_records = his_reader.read(his_data)
        console.print(f"[dim]已加载 {len(his_records)} 条 HIS 记录[/dim]")

        alignment_engine = AlignmentEngine(AlignmentConfig())
        difference_records = alignment_engine.align(all_deduction_items, his_records)
        console.print(f"[green]✓[/green] 发现 {len(difference_records)} 条差异记录")

        # 统计差异类型
        diff_stats = {}
        for record in difference_records:
            diff_type = record.difference_type.value
            diff_stats[diff_type] = diff_stats.get(diff_type, 0) + 1

        stats_table = Table(title="差异类型统计", box=box.ROUNDED)
        stats_table.add_column("差异类型", style="cyan")
        stats_table.add_column("数量", justify="right", style="green")
        for diff_type, count in diff_stats.items():
            stats_table.add_row(diff_type, str(count))
        console.print(stats_table)

        # 步骤 3：申诉评分
        print_step(3, 4, "申诉评分计算")

        rule_engine = RuleEngine(catalog_yaml_path=catalog)
        llm_helper = create_llm_helper() if use_llm else None

        scored_records = []
        for record in difference_records:
            score = rule_engine.apply_rules(record)
            record.appeal_score = score.total_score

            if record.appeal_score >= 50:
                if llm_helper:
                    reason_draft = llm_helper.generate_appeal_reason(record, score, use_llm=True)
                else:
                    reason_draft = llm_helper.generate_appeal_reason(record, score, use_llm=False)
                record.appeal_reason = reason_draft.reason
            else:
                record.appeal_reason = score.recommendation

            scored_records.append(record)

        scored_records.sort(key=lambda r: r.appeal_score, reverse=True)

        # 评分分布统计
        score_dist_table = Table(title="申诉评分分布", box=box.ROUNDED)
        score_dist_table.add_column("评分区间", style="cyan")
        score_dist_table.add_column("数量", justify="right", style="green")
        score_dist_table.add_row("高可行性（≥70分）", str(sum(1 for r in scored_records if r.appeal_score >= 70)))
        score_dist_table.add_row("中可行性（40-69分）", str(sum(1 for r in scored_records if 40 <= r.appeal_score < 70)))
        score_dist_table.add_row("低可行性（<40分）", str(sum(1 for r in scored_records if r.appeal_score < 40)))
        console.print(score_dist_table)

        # 步骤 4：生成台账报告
        print_step(4, 4, "生成台账报告")

        if format in ('csv', 'both'):
            exporter = LedgerExporter()
            csv_path = output_path / 'batch_deduction_ledger.csv'
            exporter.export_to_csv(scored_records, str(csv_path))
            console.print(f"[green]✓[/green] CSV 台账已保存至: {csv_path}")

        if format in ('html', 'both'):
            html_gen = HtmlReportGenerator()
            html_path = output_path / 'batch_deduction_ledger_report.html'
            html_gen.generate_report(scored_records, str(html_path))
            console.print(f"[green]✓[/green] HTML 报告已保存至: {html_path}")

        console.print("\n[bold green]批量处理完成！[/bold green]")
        summary_table = Table(title="批量处理摘要", box=box.ROUNDED)
        summary_table.add_column("指标", style="cyan")
        summary_table.add_column("数值", justify="right", style="green")
        summary_table.add_row("处理图片数", str(len(results)))
        summary_table.add_row("扣款记录总数", str(len(all_deduction_items)))
        summary_table.add_row("差异记录总数", str(len(difference_records)))
        summary_table.add_row("高可行性申诉（≥70分）", str(sum(1 for r in scored_records if r.appeal_score >= 70)))
        console.print(summary_table)

    except Exception as e:
        console.print(f"[bold red]错误：[/bold red] {str(e)}")
        console.print("[dim]请检查输入文件是否正确[/dim]")
        raise


if __name__ == '__main__':
    cli()