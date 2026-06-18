import random
import datetime
from typing import List, Dict, Optional
from dataclasses import dataclass, field

SENTIMENT_LABELS = ["positive", "negative", "neutral"]

NORMAL_KEYWORDS_BASE = [
    "天气", "高考", "世界杯", "演唱会", "新剧开播",
    "股市", "油价", "航班", "地铁", "美食探店",
    "穿搭", "健身", "旅游攻略", "手机新品", "综艺"
]

HOT_EVENT_TEMPLATES = {
    "enterprise": {
        "positive": [
            "{name}发布新品", "{name}财报超预期", "{name}公益行动",
            "{name}技术突破", "{name}战略合作"
        ],
        "negative": [
            "{name}产品质量问题", "{name}被投诉", "{name}股价大跌",
            "{name}高管离职", "{name}涉嫌违法"
        ],
        "neutral": [
            "{name}人事变动", "{name}季度报告", "{name}召开发布会"
        ]
    },
    "artist": {
        "positive": [
            "{name}新歌发布", "{name}获奖", "{name}官宣代言",
            "{name}演唱会开票", "{name}公益活动"
        ],
        "negative": [
            "{name}绯闻", "{name}被曝黑料", "{name}道歉",
            "{name}作品下架", "{name}粉丝互撕"
        ],
        "neutral": [
            "{name}现身机场", "{name}新造型", "{name}节目录制"
        ]
    },
    "region": {
        "positive": [
            "{name}GDP增长", "{name}旅游火爆", "{name}出台新政",
            "{name}举办活动", "{name}城建突破"
        ],
        "negative": [
            "{name}自然灾害", "{name}疫情通报", "{name}交通拥堵",
            "{name}事故通报", "{name}物价上涨"
        ],
        "neutral": [
            "{name}天气预警", "{name}交通管制", "{name}展会开幕"
        ]
    }
}

SYNONYM_GROUPS = {
    "某科技公司": ["某科技公司", "某科技", "某司", "某集团"],
    "艺人A": ["艺人A", "A先生", "A老师", "某A"],
    "上海": ["上海", "魔都", "上海滩", "大上海"]
}


@dataclass
class HotSearchEntry:
    keyword: str
    rank: int
    timestamp: datetime.datetime
    heat: int
    sentiment: str
    sentiment_score: float
    related_keywords: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "keyword": self.keyword,
            "rank": self.rank,
            "timestamp": self.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            "heat": self.heat,
            "sentiment": self.sentiment,
            "sentiment_score": self.sentiment_score,
            "related_keywords": self.related_keywords
        }


class HotSearchDataSimulator:
    def __init__(self, seed: Optional[int] = None):
        if seed is not None:
            random.seed(seed)
        self.history: Dict[str, List[HotSearchEntry]] = {}

    def _generate_related_keywords(self, base_keyword: str, monitor_target: str) -> List[str]:
        synonyms = SYNONYM_GROUPS.get(monitor_target, [])
        related = []
        if synonyms and base_keyword in synonyms:
            related = [s for s in synonyms if s != base_keyword]
        return related[:2]

    def _generate_sentiment(self, category: str, is_anomaly: bool) -> tuple:
        if is_anomaly:
            if random.random() < 0.6:
                sentiment = "negative"
                score = round(random.uniform(-0.9, -0.5), 2)
            elif random.random() < 0.3:
                sentiment = "positive"
                score = round(random.uniform(0.5, 0.9), 2)
            else:
                sentiment = "neutral"
                score = round(random.uniform(-0.3, 0.3), 2)
        else:
            idx = random.choices([0, 1, 2], weights=[0.2, 0.3, 0.5])[0]
            sentiment = SENTIMENT_LABELS[idx]
            if sentiment == "negative":
                score = round(random.uniform(-0.4, -0.1), 2)
            elif sentiment == "positive":
                score = round(random.uniform(0.1, 0.4), 2)
            else:
                score = round(random.uniform(-0.2, 0.2), 2)
        return sentiment, score

    def generate_target_variations(self, target: str, target_type: str, 
                                   count: int = 3) -> List[str]:
        templates = HOT_EVENT_TEMPLATES.get(target_type, HOT_EVENT_TEMPLATES["enterprise"])
        all_templates = templates["positive"] + templates["negative"] + templates["neutral"]
        variations = []
        selected = random.sample(all_templates, min(count, len(all_templates)))
        for tpl in selected:
            variations.append(tpl.format(name=target))
        synonyms = SYNONYM_GROUPS.get(target, [])
        if synonyms:
            for syn in synonyms[:2]:
                variations.append(f"{syn}最新消息")
        return variations

    def simulate(self, monitor_target: str, target_type: str,
                 start_date: datetime.datetime, end_date: datetime.datetime,
                 interval_minutes: int = 30,
                 inject_anomalies: bool = True) -> List[HotSearchEntry]:
        all_entries = []
        current_time = start_date
        
        target_variations = self.generate_target_variations(monitor_target, target_type)
        drop_off_keyword = random.choice(target_variations) if target_variations else f"{monitor_target}话题"
        drop_off_start = start_date + datetime.timedelta(hours=random.randint(2, 4))
        drop_off_end = drop_off_start + datetime.timedelta(minutes=random.randint(60, 120))
        sudden_rank_keyword = random.choice([v for v in target_variations if v != drop_off_keyword]) if target_variations else f"{monitor_target}突发"
        sudden_rank_time = start_date + datetime.timedelta(hours=random.randint(3, 5))
        synonym_group = SYNONYM_GROUPS.get(monitor_target, [])
        
        while current_time <= end_date:
            entries = []
            used_keywords = set()
            
            for rank in range(1, 51):
                is_night = current_time.hour >= 22 or current_time.hour < 6
                anomaly_chance = 0.15 if is_night else 0.03
                
                if inject_anomalies and random.random() < anomaly_chance and rank <= 20:
                    if rank <= 10 and sudden_rank_keyword not in used_keywords:
                        time_diff = abs((current_time - sudden_rank_time).total_seconds() / 3600)
                        if time_diff < 2:
                            keyword = sudden_rank_keyword
                            sentiment, score = self._generate_sentiment(target_type, True)
                            heat = random.randint(800000, 2000000)
                            used_keywords.add(keyword)
                            entries.append(HotSearchEntry(
                                keyword=keyword,
                                rank=rank,
                                timestamp=current_time,
                                heat=heat,
                                sentiment=sentiment,
                                sentiment_score=score,
                                related_keywords=self._generate_related_keywords(keyword, monitor_target)
                            ))
                            continue
                    if drop_off_start <= current_time <= drop_off_end and rank > 30:
                        if drop_off_keyword not in used_keywords:
                            keyword = drop_off_keyword
                            sentiment, score = self._generate_sentiment(target_type, True)
                            heat = random.randint(100000, 300000)
                            used_keywords.add(keyword)
                            entries.append(HotSearchEntry(
                                keyword=keyword,
                                rank=rank,
                                timestamp=current_time,
                                heat=heat,
                                sentiment=sentiment,
                                sentiment_score=score,
                                related_keywords=self._generate_related_keywords(keyword, monitor_target)
                            ))
                            continue
                    if synonym_group and random.random() < 0.3 and rank <= 15:
                        available_syn = [s for s in synonym_group if s not in used_keywords]
                        if available_syn:
                            keyword = random.choice(available_syn)
                            sentiment, score = self._generate_sentiment(target_type, True)
                            heat = random.randint(300000, 800000)
                            used_keywords.add(keyword)
                            entries.append(HotSearchEntry(
                                keyword=keyword,
                                rank=rank,
                                timestamp=current_time,
                                heat=heat,
                                sentiment=sentiment,
                                sentiment_score=score,
                                related_keywords=self._generate_related_keywords(keyword, monitor_target)
                            ))
                            continue
                
                if target_variations and random.random() < 0.08 and rank <= 30:
                    available = [v for v in target_variations if v not in used_keywords]
                    if available:
                        keyword = random.choice(available)
                        is_target_anomaly = inject_anomalies and random.random() < 0.2
                        sentiment, score = self._generate_sentiment(target_type, is_target_anomaly)
                        heat = random.randint(200000, 700000)
                        used_keywords.add(keyword)
                        entries.append(HotSearchEntry(
                            keyword=keyword,
                            rank=rank,
                            timestamp=current_time,
                            heat=heat,
                            sentiment=sentiment,
                            sentiment_score=score,
                            related_keywords=self._generate_related_keywords(keyword, monitor_target)
                        ))
                        continue
                
                keyword = random.choice(NORMAL_KEYWORDS_BASE)
                while keyword in used_keywords:
                    keyword = random.choice(NORMAL_KEYWORDS_BASE) + str(random.randint(1, 99))
                used_keywords.add(keyword)
                sentiment, score = self._generate_sentiment("normal", False)
                base_heat = (51 - rank) * 20000
                heat = base_heat + random.randint(-50000, 50000)
                
                entries.append(HotSearchEntry(
                    keyword=keyword,
                    rank=rank,
                    timestamp=current_time,
                    heat=max(50000, heat),
                    sentiment=sentiment,
                    sentiment_score=score,
                    related_keywords=[]
                ))
            
            all_entries.extend(entries)
            current_time += datetime.timedelta(minutes=interval_minutes)
        
        return all_entries

    def get_history_for_keyword(self, keyword: str, all_entries: List[HotSearchEntry]) -> List[HotSearchEntry]:
        return sorted(
            [e for e in all_entries if e.keyword == keyword],
            key=lambda x: x.timestamp
        )
