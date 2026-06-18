import click
import datetime
import sys
import json
from typing import List, Optional
from colorama import init, Fore, Style

from .data_simulator import HotSearchDataSimulator, SYNONYM_GROUPS
from .anomaly_detector import AnomalyDetector, ANOMALY_TYPES, RISK_LEVELS
from .risk_assessor import RiskAssessor, MANUAL_NOTE_OPTIONS
from .report_exporter import ReportExporter, MorningReport

init()

TARGET_TYPES = ["enterprise", "artist", "region"]

RISK_COLORS = {
    "high": Fore.RED,
    "medium": Fore.YELLOW,
    "low": Fore.GREEN
}

SENTIMENT_COLORS = {
    "positive": Fore.GREEN,
    "negative": Fore.RED,
    "neutral": Fore.CYAN
}


def _print_banner():
    banner = f"""
{Fore.CYAN}╔══════════════════════════════════════════════════════════════╗
{Fore.CYAN}║              微博热搜夜间舆情晨报生成器 v1.0                 ║
{Fore.CYAN}║           Morning Hotsearch Anomaly Checker                 ║
{Fore.CYAN}╚══════════════════════════════════════════════════════════════╝
{Style.RESET_ALL}"""
    click.echo(banner)


def _parse_time_window(monitor_date: str, monitor_hours: str, baseline_hours: int) -> tuple:
    date_obj = datetime.datetime.strptime(monitor_date, "%Y-%m-%d").date()
    start_hour, end_hour = map(int, monitor_hours.split("-"))
    
    monitor_start = datetime.datetime.combine(date_obj, datetime.time(start_hour, 0))
    monitor_end = datetime.datetime.combine(date_obj, datetime.time(end_hour, 0))
    
    if end_hour < start_hour:
        monitor_end += datetime.timedelta(days=1)
    
    baseline_start = monitor_start - datetime.timedelta(hours=baseline_hours)
    
    return baseline_start, monitor_start, monitor_end


def _print_risk_indicator(name: str, value: str, desc: str, indent: int = 2):
    prefix = "  " * indent
    click.echo(f"{prefix}{Fore.WHITE}{name}: {Style.RESET_ALL}{Fore.CYAN}{value}{Style.RESET_ALL}")
    click.echo(f"{prefix}  {Fore.LIGHTBLACK_EX}{desc}{Style.RESET_ALL}")


def _print_anomaly_header(idx: int, event):
    risk_color = RISK_COLORS.get(event.risk_level, Fore.WHITE)
    anomaly_desc = ANOMALY_TYPES.get(event.anomaly_type, event.anomaly_type)
    risk_desc = RISK_LEVELS.get(event.risk_level, event.risk_level)
    
    target_marker = f"{Fore.MAGENTA}[监测对象]{Style.RESET_ALL} " if event.monitor_target_match else ""
    
    click.echo(f"\n{Fore.WHITE}{'='*70}{Style.RESET_ALL}")
    click.echo(f"{risk_color}【{idx:02d}】{Style.RESET_ALL} {target_marker}{Fore.WHITE}{event.keyword}{Style.RESET_ALL}")
    click.echo(f"     {risk_color}● {risk_desc}{Style.RESET_ALL} | {Fore.LIGHTBLUE_EX}{anomaly_desc}{Style.RESET_ALL}")
    click.echo(f"     {Fore.LIGHTBLACK_EX}发现时间: {event.detected_time.strftime('%Y-%m-%d %H:%M:%S')}{Style.RESET_ALL}")
    if event.manual_note:
        click.echo(f"     {Fore.MAGENTA}人工判断: {event.manual_note}{Style.RESET_ALL}")


def _display_assessment(assessment, idx: int):
    e = assessment.event
    _print_anomaly_header(idx, e)
    
    for ind in assessment.indicators:
        _print_risk_indicator(ind.name, ind.value, ind.description, indent=2)
    
    if e.related_keywords:
        related = "、".join(e.related_keywords)
        click.echo(f"  {Fore.LIGHTMAGENTA_EX}相关话题: {related}{Style.RESET_ALL}")
    
    click.echo(f"\n  {Fore.YELLOW}风险摘要:{Style.RESET_ALL} {assessment.summary}")
    click.echo(f"  {Fore.GREEN}建议行动:{Style.RESET_ALL} {assessment.suggested_action}")


def _interactive_add_notes(assessments, risk_assessor: RiskAssessor) -> List:
    click.echo(f"\n{Fore.CYAN}══════════════════════════════════════════════════════════════{Style.RESET_ALL}")
    click.echo(f"{Fore.CYAN}📝 人工备注环节{Style.RESET_ALL}")
    click.echo(f"{Fore.LIGHTBLACK_EX}您可以逐条为异常事件添加人工判断，按 Enter 跳过当前条目，输入 q 退出{Style.RESET_ALL}")
    
    options = risk_assessor.get_manual_note_options()
    click.echo(f"\n{Fore.WHITE}可用备注选项:{Style.RESET_ALL}")
    for code, desc, _ in options:
        click.echo(f"  {Fore.CYAN}{code}{Style.RESET_ALL}. {desc}")
    
    for i, assessment in enumerate(assessments, 1):
        if assessment.event.manual_note:
            click.echo(f"\n{Fore.LIGHTBLACK_EX}[{i:02d}] 已标注: {assessment.event.keyword} → {assessment.event.manual_note}{Style.RESET_ALL}")
            continue
            
        click.echo(f"\n{Fore.YELLOW}[{i:02d}] 为「{assessment.event.keyword}」添加备注?{Style.RESET_ALL}")
        user_input = click.prompt(
            f"{Fore.LIGHTBLACK_EX}请输入选项编号 (1-8)，Enter 跳过，q 退出{Style.RESET_ALL}",
            default="",
            show_default=False
        )
        
        if user_input.lower() == "q":
            click.echo(f"{Fore.LIGHTBLACK_EX}已退出备注模式{Style.RESET_ALL}")
            break
            
        if not user_input:
            continue
            
        if user_input in [o[0] for o in options]:
            custom_text = ""
            if user_input == "8":
                custom_text = click.prompt("请输入自定义备注内容")
            assessment.event = risk_assessor.apply_manual_note(
                assessment.event, user_input, custom_text
            )
            note_text = custom_text if user_input == "8" else dict((c, d) for c, d, _ in options)[user_input]
            click.echo(f"{Fore.GREEN}✓ 已添加备注: {note_text}{Style.RESET_ALL}")
        else:
            click.echo(f"{Fore.RED}无效选项，已跳过{Style.RESET_ALL}")
    
    return assessments


def _add_follow_up_accounts(report: MorningReport) -> MorningReport:
    click.echo(f"\n{Fore.CYAN}══════════════════════════════════════════════════════════════{Style.RESET_ALL}")
    click.echo(f"{Fore.CYAN}👤 建议关注账号{Style.RESET_ALL}")
    click.echo(f"{Fore.LIGHTBLACK_EX}输入需要关注的微博账号（多个用逗号分隔），Enter 跳过{Style.RESET_ALL}")
    
    accounts_input = click.prompt(
        f"{Fore.LIGHTBLACK_EX}账号列表{Style.RESET_ALL}",
        default="",
        show_default=False
    )
    
    if accounts_input:
        accounts = [acc.strip() for acc in accounts_input.split(",") if acc.strip()]
        report.follow_up_accounts = accounts
        click.echo(f"{Fore.GREEN}✓ 已添加 {len(accounts)} 个关注账号{Style.RESET_ALL}")
    
    return report


def _add_recheck_time(report: MorningReport) -> MorningReport:
    click.echo(f"\n{Fore.CYAN}══════════════════════════════════════════════════════════════{Style.RESET_ALL}")
    click.echo(f"{Fore.CYAN}⏰ 设置复查时间{Style.RESET_ALL}")
    click.echo(f"{Fore.LIGHTBLACK_EX}输入建议复查时间 (格式: HH:MM)，Enter 使用默认值 (当前时间+2小时){Style.RESET_ALL}")
    
    time_input = click.prompt(
        f"{Fore.LIGHTBLACK_EX}复查时间{Style.RESET_ALL}",
        default="",
        show_default=False
    )
    
    if time_input:
        try:
            h, m = map(int, time_input.split(":"))
            now = datetime.datetime.now()
            recheck = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if recheck <= now:
                recheck += datetime.timedelta(days=1)
            report.recheck_time = recheck
            click.echo(f"{Fore.GREEN}✓ 复查时间已设为: {recheck.strftime('%Y-%m-%d %H:%M')}{Style.RESET_ALL}")
        except ValueError:
            click.echo(f"{Fore.RED}时间格式错误，使用默认值{Style.RESET_ALL}")
            report.recheck_time = datetime.datetime.now() + datetime.timedelta(hours=2)
    else:
        report.recheck_time = datetime.datetime.now() + datetime.timedelta(hours=2)
        click.echo(f"{Fore.LIGHTBLACK_EX}使用默认复查时间: {report.recheck_time.strftime('%Y-%m-%d %H:%M')}{Style.RESET_ALL}")
    
    return report


@click.group()
@click.version_option(version="1.0.0")
def cli():
    """微博热搜夜间舆情晨报生成器"""
    pass


@cli.command()
@click.option("--target", "-t", required=True, help="监测对象名称（企业名/艺人名/地区名）")
@click.option("--type", "-T", "target_type", type=click.Choice(TARGET_TYPES), default="enterprise", 
              help="监测对象类型")
@click.option("--date", "-d", "monitor_date", default=datetime.date.today().strftime("%Y-%m-%d"),
              help="监测日期 (YYYY-MM-DD)，默认今天")
@click.option("--hours", "-H", "monitor_hours", default="22-06",
              help="监测时段 (HH-HH)，默认 22-06（夜间）")
@click.option("--baseline", "-b", "baseline_hours", default=6, type=int,
              help="基准对比时长（小时），默认6小时")
@click.option("--seed", "-s", type=int, default=42, help="随机种子，用于复现数据")
@click.option("--no-anomaly", is_flag=True, help="不注入异常数据，用于测试")
@click.option("--output-dir", "-o", default="./reports", help="报告输出目录")
@click.option("--no-interactive", is_flag=True, help="非交互模式，跳过人工备注环节")
@click.option("--min-risk", type=click.Choice(["low", "medium", "high"]), default="low",
              help="显示的最低风险等级")
def generate(target, target_type, monitor_date, monitor_hours, baseline_hours, 
             seed, no_anomaly, output_dir, no_interactive, min_risk):
    """生成微博热搜夜间舆情晨报"""
    _print_banner()
    
    click.echo(f"\n{Fore.CYAN}【配置信息】{Style.RESET_ALL}")
    click.echo(f"  监测对象: {Fore.WHITE}{target}{Style.RESET_ALL} ({target_type})")
    click.echo(f"  监测日期: {Fore.WHITE}{monitor_date}{Style.RESET_ALL}")
    click.echo(f"  监测时段: {Fore.WHITE}{monitor_hours}{Style.RESET_ALL}")
    click.echo(f"  基准时长: {Fore.WHITE}{baseline_hours}小时{Style.RESET_ALL}")
    click.echo(f"  随机种子: {Fore.WHITE}{seed}{Style.RESET_ALL}")
    click.echo(f"  异常注入: {Fore.RED if no_anomaly else Fore.GREEN}{'关闭' if no_anomaly else '开启'}{Style.RESET_ALL}")
    
    try:
        baseline_start, monitor_start, monitor_end = _parse_time_window(
            monitor_date, monitor_hours, baseline_hours
        )
    except ValueError as e:
        click.echo(f"{Fore.RED}时间格式错误: {e}{Style.RESET_ALL}")
        sys.exit(1)
    
    click.echo(f"\n{Fore.LIGHTBLACK_EX}基准期: {baseline_start.strftime('%Y-%m-%d %H:%M')} → {monitor_start.strftime('%Y-%m-%d %H:%M')}{Style.RESET_ALL}")
    click.echo(f"{Fore.LIGHTBLACK_EX}监测期: {monitor_start.strftime('%Y-%m-%d %H:%M')} → {monitor_end.strftime('%Y-%m-%d %H:%M')}{Style.RESET_ALL}")
    
    click.echo(f"\n{Fore.CYAN}【1/5】正在生成模拟热搜数据...{Style.RESET_ALL}")
    simulator = HotSearchDataSimulator(seed=seed)
    all_data = simulator.simulate(
        monitor_target=target,
        target_type=target_type,
        start_date=baseline_start,
        end_date=monitor_end,
        interval_minutes=30,
        inject_anomalies=not no_anomaly
    )
    click.echo(f"{Fore.GREEN}✓ 已生成 {len(all_data)} 条热搜记录{Style.RESET_ALL}")
    
    click.echo(f"\n{Fore.CYAN}【2/5】正在检测异常事件...{Style.RESET_ALL}")
    synonyms = SYNONYM_GROUPS if target in SYNONYM_GROUPS else {}
    detector = AnomalyDetector(monitor_target=target, synonyms=synonyms)
    anomalies = detector.detect_all(
        all_entries=all_data,
        baseline_start=baseline_start,
        monitor_start=monitor_start,
        monitor_end=monitor_end
    )
    click.echo(f"{Fore.GREEN}✓ 检测到 {len(anomalies)} 个异常事件{Style.RESET_ALL}")
    
    if not anomalies:
        click.echo(f"\n{Fore.GREEN}✅ 未检测到任何异常，舆情平稳。{Style.RESET_ALL}")
        return
    
    click.echo(f"\n{Fore.CYAN}【3/5】正在进行风险评估...{Style.RESET_ALL}")
    risk_assessor = RiskAssessor()
    assessments = risk_assessor.assess_all(anomalies)
    
    filtered = risk_assessor.filter_by_risk(assessments, min_risk)
    click.echo(f"{Fore.GREEN}✓ 完成风险评估，显示 {len(filtered)} 条 (≥{min_risk}){Style.RESET_ALL}")
    
    click.echo(f"\n{Fore.CYAN}════════════════════ 异常事件详情 ════════════════════{Style.RESET_ALL}")
    for i, assessment in enumerate(filtered, 1):
        _display_assessment(assessment, i)
    
    if not no_interactive:
        filtered = _interactive_add_notes(filtered, risk_assessor)
    
    report = MorningReport(
        monitor_target=target,
        target_type=target_type,
        report_time=datetime.datetime.now(),
        baseline_start=baseline_start,
        monitor_start=monitor_start,
        monitor_end=monitor_end,
        anomalies=anomalies,
        assessments=filtered,
        raw_data=all_data,
        summary=risk_assessor.generate_daily_summary(filtered),
        follow_up_accounts=[],
        recheck_time=None
    )
    
    if not no_interactive:
        report = _add_follow_up_accounts(report)
        report = _add_recheck_time(report)
    
    click.echo(f"\n{Fore.CYAN}【4/5】正在保存报告...{Style.RESET_ALL}")
    exporter = ReportExporter(output_dir=output_dir)
    full_path = exporter.save_full_report(report)
    raw_path = exporter.save_raw_data(report)
    simple_path = exporter.save_simple_report(report)
    dashboard_path = exporter.save_dashboard(report)
    
    click.echo(f"{Fore.GREEN}✓ 完整报告: {full_path}{Style.RESET_ALL}")
    click.echo(f"{Fore.GREEN}✓ 原始数据: {raw_path}{Style.RESET_ALL}")
    click.echo(f"{Fore.GREEN}✓ 晨报文本: {simple_path}{Style.RESET_ALL}")
    click.echo(f"{Fore.GREEN}✓ 概览看板: {dashboard_path}{Style.RESET_ALL}")
    
    click.echo(f"\n{Fore.CYAN}【5/5】生成完成！{Style.RESET_ALL}")
    click.echo(f"\n{Fore.WHITE}════════════════════ 晨报预览 ════════════════════{Style.RESET_ALL}")
    click.echo(exporter.generate_dashboard_text(report))
    
    click.echo(f"\n{Fore.CYAN}💡 下一步操作:{Style.RESET_ALL}")
    click.echo(f"  查看完整晨报: {Fore.WHITE}hotsearch export {simple_path}{Style.RESET_ALL}")
    click.echo(f"  查看历史报告: {Fore.WHITE}hotsearch list{Style.RESET_ALL}")


@cli.command()
@click.argument("report_file")
@click.option("--format", "-f", "fmt", type=click.Choice(["simple", "dashboard", "full"]), 
              default="simple", help="导出格式")
def export(report_file, fmt):
    """导出报告为适合粘贴的简版文本"""
    _print_banner()
    
    exporter = ReportExporter()
    
    try:
        data = exporter.load_report(report_file)
    except FileNotFoundError:
        click.echo(f"{Fore.RED}错误: 找不到报告文件 {report_file}{Style.RESET_ALL}")
        sys.exit(1)
    except json.JSONDecodeError:
        click.echo(f"{Fore.RED}错误: 报告文件格式损坏{Style.RESET_ALL}")
        sys.exit(1)
    
    if fmt == "full":
        import json
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
    elif fmt == "dashboard":
        report = _dict_to_report(data)
        text = exporter.generate_dashboard_text(report)
        click.echo(text)
    else:
        report = _dict_to_report(data)
        text = exporter.generate_simple_report(report)
        click.echo(text)


def _dict_to_report(data: dict) -> MorningReport:
    from .anomaly_detector import AnomalyEvent
    
    def parse_dt(s):
        return datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S") if s else None
    
    anomalies = []
    for a in data.get("anomalies", []):
        anomalies.append(AnomalyEvent(
            keyword=a["keyword"],
            anomaly_type=a["anomaly_type"],
            detected_time=parse_dt(a["detected_time"]),
            first_seen_time=parse_dt(a.get("first_seen_time")),
            peak_rank=a["peak_rank"],
            rank_change=a["rank_change"],
            stay_duration_minutes=a["stay_duration_minutes"],
            avg_sentiment=a["avg_sentiment"],
            avg_sentiment_score=a["avg_sentiment_score"],
            risk_level=a["risk_level"],
            related_keywords=a.get("related_keywords", []),
            manual_note=a.get("manual_note"),
            monitor_target_match=a.get("monitor_target_match", False)
        ))
    
    from .risk_assessor import RiskAssessment, RiskIndicator
    assessments = []
    risk_assessor = RiskAssessor()
    for a in anomalies:
        assessments.append(risk_assessor.assess(a))
    
    return MorningReport(
        monitor_target=data["monitor_target"],
        target_type=data["target_type"],
        report_time=parse_dt(data["report_time"]),
        baseline_start=parse_dt(data["baseline_period"]["start"]),
        monitor_start=parse_dt(data["monitor_period"]["start"]),
        monitor_end=parse_dt(data["monitor_period"]["end"]),
        anomalies=anomalies,
        assessments=assessments,
        summary=data.get("summary", {}),
        follow_up_accounts=data.get("follow_up_accounts", []),
        recheck_time=parse_dt(data.get("recheck_time"))
    )


@cli.command()
@click.option("--output-dir", "-o", default="./reports", help="报告目录")
def list(output_dir):
    """列出历史报告"""
    _print_banner()
    
    exporter = ReportExporter(output_dir=output_dir)
    reports = exporter.list_reports()
    
    if not reports:
        click.echo(f"{Fore.YELLOW}未找到历史报告{Style.RESET_ALL}")
        return
    
    click.echo(f"\n{Fore.CYAN}历史报告列表 ({len(reports)} 份):{Style.RESET_ALL}")
    click.echo(f"{Fore.LIGHTBLACK_EX}{'-'*80}{Style.RESET_ALL}")
    
    for i, report_path in enumerate(reports, 1):
        try:
            data = exporter.load_report(report_path)
            target = data.get("monitor_target", "未知")
            report_time = data.get("report_time", "未知")
            summary = data.get("summary", {})
            high = summary.get("high_risk_count", 0)
            medium = summary.get("medium_risk_count", 0)
            low = summary.get("low_risk_count", 0)
            
            click.echo(f"{Fore.WHITE}[{i:02d}]{Style.RESET_ALL} {target} | {report_time}")
            click.echo(f"     {Fore.RED}高:{high}{Style.RESET_ALL} {Fore.YELLOW}中:{medium}{Style.RESET_ALL} {Fore.GREEN}低:{low}{Style.RESET_ALL}")
            click.echo(f"     {Fore.LIGHTBLACK_EX}{report_path}{Style.RESET_ALL}")
        except Exception as e:
            click.echo(f"{Fore.WHITE}[{i:02d}]{Style.RESET_ALL} {Fore.RED}损坏的报告: {report_path}{Style.RESET_ALL}")
    
    click.echo(f"\n{Fore.LIGHTBLACK_EX}使用 'hotsearch export <路径>' 查看报告详情{Style.RESET_ALL}")


@cli.command()
def demo():
    """运行演示，快速体验完整流程"""
    _print_banner()
    
    click.echo(f"{Fore.CYAN}🚀 启动演示模式...{Style.RESET_ALL}")
    click.echo(f"{Fore.LIGHTBLACK_EX}将使用默认参数生成一份完整的晨报{Style.RESET_ALL}")
    
    demo_targets = [
        ("某科技公司", "enterprise"),
        ("艺人A", "artist"),
        ("上海", "region")
    ]
    
    click.echo(f"\n{Fore.WHITE}选择演示对象:{Style.RESET_ALL}")
    for i, (name, t) in enumerate(demo_targets, 1):
        click.echo(f"  {Fore.CYAN}{i}{Style.RESET_ALL}. {name} ({t})")
    
    choice = click.prompt(f"{Fore.LIGHTBLACK_EX}请输入编号{Style.RESET_ALL}", default="1", type=str)
    idx = int(choice) - 1 if choice.isdigit() and 1 <= int(choice) <= len(demo_targets) else 0
    target, target_type = demo_targets[idx]
    
    today = datetime.date.today().strftime("%Y-%m-%d")
    
    from click.testing import CliRunner
    runner = CliRunner()
    result = runner.invoke(generate, [
        "--target", target,
        "--type", target_type,
        "--date", today,
        "--hours", "22-06",
        "--baseline", "6",
        "--seed", "42",
        "--output-dir", "./reports",
        "--no-interactive"
    ])
    
    click.echo(result.output)


def main():
    cli()


if __name__ == "__main__":
    main()
