import json
import os
import datetime
from typing import List, Dict, Optional
from dataclasses import dataclass, field, asdict

from .risk_assessor import RiskAssessment, RiskAssessor
from .anomaly_detector import AnomalyEvent, ANOMALY_TYPES, RISK_LEVELS
from .data_simulator import HotSearchEntry


@dataclass
class MorningReport:
    monitor_target: str
    target_type: str
    report_time: datetime.datetime
    baseline_start: datetime.datetime
    monitor_start: datetime.datetime
    monitor_end: datetime.datetime
    anomalies: List[AnomalyEvent] = field(default_factory=list)
    assessments: List[RiskAssessment] = field(default_factory=list)
    raw_data: List[HotSearchEntry] = field(default_factory=list)
    summary: Dict = field(default_factory=dict)
    follow_up_accounts: List[str] = field(default_factory=list)
    recheck_time: Optional[datetime.datetime] = None

    def to_dict(self) -> Dict:
        return {
            "monitor_target": self.monitor_target,
            "target_type": self.target_type,
            "report_time": self.report_time.strftime("%Y-%m-%d %H:%M:%S"),
            "baseline_period": {
                "start": self.baseline_start.strftime("%Y-%m-%d %H:%M:%S"),
                "end": self.monitor_start.strftime("%Y-%m-%d %H:%M:%S")
            },
            "monitor_period": {
                "start": self.monitor_start.strftime("%Y-%m-%d %H:%M:%S"),
                "end": self.monitor_end.strftime("%Y-%m-%d %H:%M:%S")
            },
            "anomalies": [a.to_dict() for a in self.anomalies],
            "assessments": [a.to_dict() for a in self.assessments],
            "summary": self.summary,
            "follow_up_accounts": self.follow_up_accounts,
            "recheck_time": self.recheck_time.strftime("%Y-%m-%d %H:%M:%S") if self.recheck_time else None
        }


class ReportExporter:
    def __init__(self, output_dir: str = "./reports"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        self.risk_assessor = RiskAssessor()

    def save_full_report(self, report: MorningReport) -> str:
        filename = f"full_report_{report.monitor_target}_{report.report_time.strftime('%Y%m%d_%H%M%S')}.json"
        filepath = os.path.join(self.output_dir, filename)
        
        data = report.to_dict()
        data["raw_data_count"] = len(report.raw_data)
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        return filepath

    def save_raw_data(self, report: MorningReport) -> str:
        filename = f"raw_data_{report.monitor_target}_{report.report_time.strftime('%Y%m%d_%H%M%S')}.json"
        filepath = os.path.join(self.output_dir, filename)
        
        raw_data_dict = [e.to_dict() for e in report.raw_data]
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(raw_data_dict, f, ensure_ascii=False, indent=2)
        
        return filepath

    def load_report(self, filepath: str) -> Dict:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)

    def generate_simple_report(self, report: MorningReport) -> str:
        target = report.monitor_target
        date_str = report.report_time.strftime("%Y年%m月%d日")
        summary = report.summary
        
        lines = []
        
        lines.append(f"📋【{date_str} 晨报 - {target}】")
        lines.append("═══════════════════════════════════")
        lines.append(f"监测时段: {report.monitor_start.strftime('%m-%d %H:%M')} → {report.monitor_end.strftime('%m-%d %H:%M')}")
        lines.append(f"对比基准: {report.baseline_start.strftime('%m-%d %H:%M')} → {report.monitor_start.strftime('%m-%d %H:%M')}")
        lines.append("")
        
        lines.append("📊 整体概览")
        lines.append(f"  异常词条总数: {summary.get('total_anomalies', 0)}")
        lines.append(f"  🔴 高风险: {summary.get('high_risk_count', 0)}")
        lines.append(f"  🟡 中风险: {summary.get('medium_risk_count', 0)}")
        lines.append(f"  🟢 低风险: {summary.get('low_risk_count', 0)}")
        lines.append(f"  ⚠️  负面倾向: {summary.get('negative_sentiment_count', 0)}")
        lines.append("")
        
        high_risk = [a for a in report.assessments if a.event.risk_level == "high"]
        if high_risk:
            lines.append("🔴 高风险词条 (需立即处理)")
            lines.append("───────────────────────────────")
            for i, a in enumerate(high_risk, 1):
                e = a.event
                anomaly_desc = ANOMALY_TYPES.get(e.anomaly_type, e.anomaly_type)
                note = f"「{e.manual_note}」" if e.manual_note else ""
                sentiment_icon = "😠" if e.avg_sentiment == "negative" else ("😊" if e.avg_sentiment == "positive" else "😐")
                lines.append(f"  {i}. {e.keyword}")
                lines.append(f"     类型: {anomaly_desc} | 峰值:#{e.peak_rank} | {sentiment_icon} {e.avg_sentiment_score:+.2f}")
                lines.append(f"     {a.summary}")
                if note:
                    lines.append(f"     人工判断: {note}")
                lines.append("")
        
        medium_risk = [a for a in report.assessments if a.event.risk_level == "medium"]
        if medium_risk:
            lines.append("🟡 中风险词条 (持续关注)")
            lines.append("───────────────────────────────")
            for i, a in enumerate(medium_risk, 1):
                e = a.event
                anomaly_desc = ANOMALY_TYPES.get(e.anomaly_type, e.anomaly_type)
                note = f"「{e.manual_note}」" if e.manual_note else ""
                sentiment_icon = "😠" if e.avg_sentiment == "negative" else ("😊" if e.avg_sentiment == "positive" else "😐")
                lines.append(f"  {i}. {e.keyword}")
                lines.append(f"     类型: {anomaly_desc} | 峰值:#{e.peak_rank} | {sentiment_icon} {e.avg_sentiment_score:+.2f}")
                if note:
                    lines.append(f"     人工判断: {note}")
            lines.append("")
        
        if report.follow_up_accounts:
            lines.append("👀 建议关注账号")
            lines.append("───────────────────────────────")
            for acc in report.follow_up_accounts:
                lines.append(f"  · @{acc}")
            lines.append("")
        
        if report.recheck_time:
            lines.append(f"⏰ 建议复查时间: {report.recheck_time.strftime('%Y-%m-%d %H:%M')}")
            lines.append("")
        
        lines.append("💡 操作建议摘要")
        lines.append("───────────────────────────────")
        if high_risk:
            for a in high_risk[:2]:
                lines.append(f"  · {a.suggested_action}")
        else:
            lines.append("  · 无高风险异常，按日常流程监测即可")
        
        lines.append("")
        lines.append("═══════════════════════════════════")
        lines.append(f"生成时间: {report.report_time.strftime('%H:%M:%S')}")
        lines.append("— 舆情晨报自动生成 —")
        
        return "\n".join(lines)

    def save_simple_report(self, report: MorningReport) -> str:
        content = self.generate_simple_report(report)
        filename = f"morning_report_{report.monitor_target}_{report.report_time.strftime('%Y%m%d_%H%M%S')}.txt"
        filepath = os.path.join(self.output_dir, filename)
        
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        
        return filepath

    def generate_dashboard_text(self, report: MorningReport) -> str:
        target = report.monitor_target
        summary = report.summary
        
        high_risk_keywords = summary.get("high_risk_keywords", [])
        negative_keywords = summary.get("negative_keywords", [])
        
        lines = []
        lines.append("=" * 60)
        lines.append(f"  微博热搜夜间异动晨报 | {target}")
        lines.append("=" * 60)
        lines.append("")
        
        lines.append("【监测范围】")
        lines.append(f"  基准期: {report.baseline_start.strftime('%Y-%m-%d %H:%M')} ~ {report.monitor_start.strftime('%Y-%m-%d %H:%M')}")
        lines.append(f"  监测期: {report.monitor_start.strftime('%Y-%m-%d %H:%M')} ~ {report.monitor_end.strftime('%Y-%m-%d %H:%M')}")
        lines.append("")
        
        lines.append("【风险指标】")
        lines.append(f"  异常总数: {summary.get('total_anomalies', 0)}")
        lines.append(f"  高风险: {summary.get('high_risk_count', 0)} | 中风险: {summary.get('medium_risk_count', 0)} | 低风险: {summary.get('low_risk_count', 0)}")
        lines.append(f"  负面倾向: {summary.get('negative_sentiment_count', 0)} | 已人工标注: {summary.get('with_manual_notes_count', 0)}")
        lines.append("")
        
        if high_risk_keywords:
            lines.append("【高风险词】")
            lines.append("  " + " | ".join(f"🔴{k}" for k in high_risk_keywords))
            lines.append("")
        
        if negative_keywords:
            lines.append("【负面关注】")
            lines.append("  " + " | ".join(f"⚠️{k}" for k in negative_keywords))
            lines.append("")
        
        if report.follow_up_accounts:
            lines.append("【关注账号】")
            lines.append("  " + ", ".join(f"@{a}" for a in report.follow_up_accounts))
            lines.append("")
        
        if report.recheck_time:
            lines.append(f"【复查时间】{report.recheck_time.strftime('%Y-%m-%d %H:%M')}")
            lines.append("")
        
        lines.append("=" * 60)
        
        return "\n".join(lines)

    def save_dashboard(self, report: MorningReport) -> str:
        content = self.generate_dashboard_text(report)
        filename = f"dashboard_{report.monitor_target}_{report.report_time.strftime('%Y%m%d_%H%M%S')}.txt"
        filepath = os.path.join(self.output_dir, filename)
        
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        
        return filepath

    def list_reports(self) -> List[str]:
        files = []
        for f in os.listdir(self.output_dir):
            if f.endswith(".json") and f.startswith("full_report_"):
                files.append(os.path.join(self.output_dir, f))
        return sorted(files, reverse=True)
