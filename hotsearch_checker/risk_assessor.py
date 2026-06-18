from typing import Dict, List, Tuple
from dataclasses import dataclass, field

from .anomaly_detector import AnomalyEvent, ANOMALY_TYPES, RISK_LEVELS

SENTIMENT_DESC = {
    "positive": "正面为主",
    "negative": "负面为主",
    "neutral": "中性偏多"
}

MANUAL_NOTE_OPTIONS = [
    ("1", "疑似活动投放", "AD"),
    ("2", "负面投诉扩散", "NEGATIVE_SPREAD"),
    ("3", "与客户无关", "IRRELEVANT"),
    ("4", "粉丝应援行为", "FAN_SUPPORT"),
    ("5", "竞品恶意营销", "COMPETITOR"),
    ("6", "正常热点事件", "NORMAL"),
    ("7", "需要进一步核实", "NEED_CHECK"),
    ("8", "自定义备注", "CUSTOM")
]


@dataclass
class RiskIndicator:
    name: str
    value: str
    description: str
    weight: int

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "value": self.value,
            "description": self.description,
            "weight": self.weight
        }


@dataclass
class RiskAssessment:
    event: AnomalyEvent
    indicators: List[RiskIndicator] = field(default_factory=list)
    summary: str = ""
    suggested_action: str = ""

    def __post_init__(self):
        self.indicators = self._build_indicators()
        self.summary = self._build_summary()
        self.suggested_action = self._build_suggested_action()

    def _build_indicators(self) -> List[RiskIndicator]:
        indicators = []
        e = self.event

        rank_change_desc = self._describe_rank_change(e.rank_change)
        indicators.append(RiskIndicator(
            name="排名变化",
            value=f"+{e.rank_change}位" if e.rank_change > 0 else f"{e.rank_change}位",
            description=rank_change_desc,
            weight=3
        ))

        stay_desc = self._describe_stay_duration(e.stay_duration_minutes)
        indicators.append(RiskIndicator(
            name="停留时长",
            value=f"{e.stay_duration_minutes}分钟",
            description=stay_desc,
            weight=2
        ))

        sentiment_desc = SENTIMENT_DESC.get(e.avg_sentiment, "未知")
        sentiment_detail = self._describe_sentiment(e.avg_sentiment_score)
        indicators.append(RiskIndicator(
            name="相关评论倾向",
            value=f"{sentiment_desc} ({e.avg_sentiment_score:+.2f})",
            description=sentiment_detail,
            weight=3
        ))

        return indicators

    def _describe_rank_change(self, change: int) -> str:
        if change >= 30:
            return "排名飙升超30位，极可能存在异常流量或突发舆情"
        elif change >= 20:
            return "排名大幅跃升，需重点关注是否有事件驱动"
        elif change >= 10:
            return "排名明显上升，建议关注后续走势"
        elif change >= 0:
            return "排名小幅上升，正常波动范围"
        elif change >= -10:
            return "排名小幅下降，持续观察即可"
        else:
            return "排名大幅下滑，可能已过热度峰值"

    def _describe_stay_duration(self, minutes: int) -> str:
        if minutes >= 180:
            return "停留超过3小时，话题热度具有持续性"
        elif minutes >= 120:
            return "停留2-3小时，具备一定传播广度"
        elif minutes >= 60:
            return "停留1-2小时，有一定讨论度"
        elif minutes >= 30:
            return "停留30-60分钟，短期热点"
        else:
            return "停留不足30分钟，可能为瞬时流量"

    def _describe_sentiment(self, score: float) -> str:
        if score >= 0.7:
            return "舆论高度正面，以好评和支持为主"
        elif score >= 0.3:
            return "舆论偏正面，多为中性偏积极评价"
        elif score >= -0.3:
            return "舆论呈中性，正反观点交织或无明显倾向"
        elif score >= -0.7:
            return "舆论偏负面，存在一定比例的批评和质疑"
        else:
            return "舆论高度负面，批评声浪占绝对主导"

    def _build_summary(self) -> str:
        e = self.event
        anomaly_desc = ANOMALY_TYPES.get(e.anomaly_type, e.anomaly_type)
        risk_desc = RISK_LEVELS.get(e.risk_level, e.risk_level)
        sentiment_desc = SENTIMENT_DESC.get(e.avg_sentiment, "未知")

        if e.anomaly_type == "sudden_top10":
            return f"【{risk_desc}】「{e.keyword}」于{e.detected_time.strftime('%H:%M')}夜间突入热搜第{e.peak_rank}位，{sentiment_desc}，需关注是否为突发舆情事件。"
        elif e.anomaly_type == "drop_rebound":
            direction = "回升" if e.rank_change >= 0 else "下滑"
            return f"【{risk_desc}】「{e.keyword}」出现掉榜后快速{direction}现象，{sentiment_desc}，疑似存在控评或热度操作。"
        elif e.anomaly_type == "synonym_dispersion":
            related = "、".join(e.related_keywords) if e.related_keywords else "相关话题"
            return f"【{risk_desc}】检测到同义话题分散上榜：「{e.keyword}」与「{related}」同时在榜，{sentiment_desc}，可能存在分散热度规避监测的情况。"
        else:
            return f"【{risk_desc}】「{e.keyword}」检测到{anomaly_desc}，{sentiment_desc}。"

    def _build_suggested_action(self) -> str:
        e = self.event
        if e.risk_level == "high":
            if e.avg_sentiment == "negative":
                return "立即启动舆情应急响应，追踪负面溯源，评估危机影响范围，准备回应口径。"
            else:
                return "高优先级关注，确认热点性质，评估是否需要借势或引导舆论方向。"
        elif e.risk_level == "medium":
            if e.avg_sentiment == "negative":
                return "纳入重点观察名单，每30分钟刷新一次热度和舆情走向，准备应对预案。"
            else:
                return "持续关注，记录热度变化曲线，评估话题生命周期。"
        else:
            return "常规观察，记录备案即可，如无进一步发酵可转低优先级。"

    def to_dict(self) -> Dict:
        return {
            "event": self.event.to_dict(),
            "indicators": [i.to_dict() for i in self.indicators],
            "summary": self.summary,
            "suggested_action": self.suggested_action
        }


class RiskAssessor:
    def __init__(self):
        self.assessments: Dict[str, RiskAssessment] = {}

    def assess(self, event: AnomalyEvent) -> RiskAssessment:
        assessment = RiskAssessment(event)
        self.assessments[event.keyword] = assessment
        return assessment

    def assess_all(self, events: List[AnomalyEvent]) -> List[RiskAssessment]:
        return [self.assess(e) for e in events]

    def get_manual_note_options(self) -> List[Tuple[str, str, str]]:
        return MANUAL_NOTE_OPTIONS

    def apply_manual_note(self, event: AnomalyEvent, note_code: str, custom_text: str = "") -> AnomalyEvent:
        note_map = {code: desc for code, desc, _ in MANUAL_NOTE_OPTIONS}
        if note_code == "8" and custom_text:
            event.manual_note = custom_text
        elif note_code in note_map:
            event.manual_note = note_map[note_code]
        return event

    def filter_by_risk(self, assessments: List[RiskAssessment], 
                       min_risk: str = "low") -> List[RiskAssessment]:
        risk_order = {"low": 0, "medium": 1, "high": 2}
        min_level = risk_order.get(min_risk, 0)
        return [a for a in assessments if risk_order.get(a.event.risk_level, 0) >= min_level]

    def generate_daily_summary(self, assessments: List[RiskAssessment]) -> Dict:
        high = [a for a in assessments if a.event.risk_level == "high"]
        medium = [a for a in assessments if a.event.risk_level == "medium"]
        low = [a for a in assessments if a.event.risk_level == "low"]
        
        negative = [a for a in assessments if a.event.avg_sentiment == "negative"]
        with_notes = [a for a in assessments if a.event.manual_note]
        
        return {
            "total_anomalies": len(assessments),
            "high_risk_count": len(high),
            "medium_risk_count": len(medium),
            "low_risk_count": len(low),
            "negative_sentiment_count": len(negative),
            "with_manual_notes_count": len(with_notes),
            "high_risk_keywords": [a.event.keyword for a in high],
            "negative_keywords": [a.event.keyword for a in negative]
        }
