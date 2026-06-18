import jieba
import datetime
from typing import List, Dict, Set, Tuple, Optional
from collections import defaultdict
from dataclasses import dataclass, field

from .data_simulator import HotSearchEntry

ANOMALY_TYPES = {
    "sudden_top10": "夜间突入前十",
    "drop_rebound": "掉榜后快速回升",
    "synonym_dispersion": "同义话题分散上榜"
}

RISK_LEVELS = {
    "high": "高风险",
    "medium": "中风险",
    "low": "低风险"
}


@dataclass
class AnomalyEvent:
    keyword: str
    anomaly_type: str
    detected_time: datetime.datetime
    first_seen_time: Optional[datetime.datetime] = None
    peak_rank: int = 999
    rank_change: int = 0
    stay_duration_minutes: int = 0
    avg_sentiment: str = "neutral"
    avg_sentiment_score: float = 0.0
    risk_level: str = "medium"
    related_keywords: List[str] = field(default_factory=list)
    history_snapshot: List[HotSearchEntry] = field(default_factory=list)
    manual_note: Optional[str] = None
    monitor_target_match: bool = False

    def to_dict(self) -> Dict:
        return {
            "keyword": self.keyword,
            "anomaly_type": self.anomaly_type,
            "anomaly_type_desc": ANOMALY_TYPES.get(self.anomaly_type, self.anomaly_type),
            "detected_time": self.detected_time.strftime("%Y-%m-%d %H:%M:%S"),
            "first_seen_time": self.first_seen_time.strftime("%Y-%m-%d %H:%M:%S") if self.first_seen_time else None,
            "peak_rank": self.peak_rank,
            "rank_change": self.rank_change,
            "stay_duration_minutes": self.stay_duration_minutes,
            "avg_sentiment": self.avg_sentiment,
            "avg_sentiment_score": round(self.avg_sentiment_score, 2),
            "risk_level": self.risk_level,
            "risk_level_desc": RISK_LEVELS.get(self.risk_level, self.risk_level),
            "related_keywords": self.related_keywords,
            "manual_note": self.manual_note,
            "monitor_target_match": self.monitor_target_match
        }


class AnomalyDetector:
    def __init__(self, monitor_target: str, synonyms: Optional[Dict[str, List[str]]] = None):
        self.monitor_target = monitor_target
        self.synonyms = synonyms or {}
        self._init_jieba()
        self.target_tokens = self._tokenize(monitor_target)
        self.target_synonyms_list = self._get_all_synonyms()

    def _init_jieba(self):
        jieba.add_word(self.monitor_target)
        for syn_list in self.synonyms.values():
            for syn in syn_list:
                jieba.add_word(syn)

    def _tokenize(self, text: str) -> Set[str]:
        tokens = jieba.lcut(text)
        return set(t for t in tokens if len(t) > 1)

    def _get_all_synonyms(self) -> List[str]:
        all_syn = [self.monitor_target]
        if self.monitor_target in self.synonyms:
            all_syn.extend(self.synonyms[self.monitor_target])
        return all_syn

    def is_target_related(self, keyword: str) -> bool:
        if keyword == self.monitor_target:
            return True
        for syn in self.target_synonyms_list:
            if syn in keyword:
                return True
        keyword_tokens = self._tokenize(keyword)
        return len(keyword_tokens & self.target_tokens) > 0

    def _group_by_keyword(self, entries: List[HotSearchEntry]) -> Dict[str, List[HotSearchEntry]]:
        grouped = defaultdict(list)
        for entry in entries:
            grouped[entry.keyword].append(entry)
        for key in grouped:
            grouped[key].sort(key=lambda x: x.timestamp)
        return grouped

    def _filter_by_time_window(self, entries: List[HotSearchEntry],
                                start: datetime.datetime,
                                end: datetime.datetime) -> List[HotSearchEntry]:
        return [e for e in entries if start <= e.timestamp <= end]

    def _is_night_hour(self, dt: datetime.datetime) -> bool:
        return dt.hour >= 22 or dt.hour < 6

    def detect_sudden_top10(self, keyword_history: List[HotSearchEntry],
                             baseline_start: datetime.datetime,
                             monitor_start: datetime.datetime) -> Optional[AnomalyEvent]:
        baseline = self._filter_by_time_window(keyword_history, baseline_start, monitor_start)
        monitor = self._filter_by_time_window(keyword_history, monitor_start, 
                                               keyword_history[-1].timestamp if keyword_history else monitor_start)
        
        if not monitor:
            return None
        
        baseline_ranks = [e.rank for e in baseline]
        baseline_avg = sum(baseline_ranks) / len(baseline_ranks) if baseline_ranks else 51
        
        top10_entries = [e for e in monitor if e.rank <= 10 and self._is_night_hour(e.timestamp)]
        if not top10_entries:
            return None
        
        first_top10 = top10_entries[0]
        if baseline_avg > 20 and first_top10.rank <= 10:
            rank_change = int(baseline_avg - first_top10.rank)
            peak_rank = min(e.rank for e in monitor)
            
            night_entries = [e for e in monitor if self._is_night_hour(e.timestamp)]
            if night_entries:
                stay_minutes = (night_entries[-1].timestamp - night_entries[0].timestamp).total_seconds() / 60
                avg_score = sum(e.sentiment_score for e in night_entries) / len(night_entries)
                avg_sentiment = self._calc_sentiment_label(avg_score)
            else:
                stay_minutes = 0
                avg_score = 0
                avg_sentiment = "neutral"
            
            risk = self._calc_risk_level(rank_change, stay_minutes, avg_score)
            
            related = set()
            for e in monitor:
                related.update(e.related_keywords)
            
            return AnomalyEvent(
                keyword=first_top10.keyword,
                anomaly_type="sudden_top10",
                detected_time=first_top10.timestamp,
                first_seen_time=keyword_history[0].timestamp if keyword_history else None,
                peak_rank=peak_rank,
                rank_change=rank_change,
                stay_duration_minutes=int(stay_minutes),
                avg_sentiment=avg_sentiment,
                avg_sentiment_score=avg_score,
                risk_level=risk,
                related_keywords=list(related),
                history_snapshot=monitor,
                monitor_target_match=self.is_target_related(first_top10.keyword)
            )
        return None

    def detect_drop_rebound(self, keyword_history: List[HotSearchEntry],
                             monitor_start: datetime.datetime) -> Optional[AnomalyEvent]:
        monitor = self._filter_by_time_window(keyword_history, monitor_start,
                                               keyword_history[-1].timestamp if keyword_history else monitor_start)
        if len(monitor) < 5:
            return None
        
        dropped = False
        drop_start_idx = -1
        rebound_idx = -1
        
        for i in range(1, len(monitor)):
            prev_rank = monitor[i-1].rank
            curr_rank = monitor[i].rank
            
            if not dropped and prev_rank <= 20 and curr_rank > 30:
                dropped = True
                drop_start_idx = i
            elif dropped and curr_rank <= 25:
                rebound_idx = i
                break
        
        if dropped and rebound_idx > drop_start_idx:
            drop_duration = (monitor[rebound_idx].timestamp - monitor[drop_start_idx].timestamp).total_seconds() / 60
            
            if 30 <= drop_duration <= 180:
                before_drop = monitor[:drop_start_idx]
                after_rebound = monitor[rebound_idx:]
                
                if before_drop and after_rebound:
                    rank_before = min(e.rank for e in before_drop)
                    rank_after = min(e.rank for e in after_rebound)
                    rank_change = rank_before - rank_after
                    
                    all_relevant = before_drop + after_rebound
                    avg_score = sum(e.sentiment_score for e in all_relevant) / len(all_relevant)
                    avg_sentiment = self._calc_sentiment_label(avg_score)
                    
                    stay_minutes = (monitor[-1].timestamp - monitor[0].timestamp).total_seconds() / 60
                    risk = self._calc_risk_level(abs(rank_change), stay_minutes, avg_score)
                    
                    related = set()
                    for e in monitor:
                        related.update(e.related_keywords)
                    
                    return AnomalyEvent(
                        keyword=monitor[0].keyword,
                        anomaly_type="drop_rebound",
                        detected_time=monitor[rebound_idx].timestamp,
                        first_seen_time=keyword_history[0].timestamp if keyword_history else None,
                        peak_rank=min(rank_before, rank_after),
                        rank_change=rank_change,
                        stay_duration_minutes=int(stay_minutes),
                        avg_sentiment=avg_sentiment,
                        avg_sentiment_score=avg_score,
                        risk_level=risk,
                        related_keywords=list(related),
                        history_snapshot=monitor,
                        monitor_target_match=self.is_target_related(monitor[0].keyword)
                    )
        return None

    def detect_synonym_dispersion(self, all_entries: List[HotSearchEntry],
                                    monitor_start: datetime.datetime) -> List[AnomalyEvent]:
        events = []
        monitor = self._filter_by_time_window(all_entries, monitor_start,
                                               all_entries[-1].timestamp if all_entries else monitor_start)
        
        target_related_entries = defaultdict(list)
        for e in monitor:
            if self.is_target_related(e.keyword):
                target_related_entries[e.keyword].append(e)
        
        if len(target_related_entries) >= 2:
            time_windows = defaultdict(list)
            for keyword, entries in target_related_entries.items():
                for e in entries:
                    window_key = e.timestamp.strftime("%Y-%m-%d %H")
                    time_windows[window_key].append((keyword, e))
            
            for window_key, entries_in_window in time_windows.items():
                unique_keywords = set(k for k, _ in entries_in_window)
                if len(unique_keywords) >= 2:
                    keywords_in_window = sorted(unique_keywords)
                    for keyword in keywords_in_window:
                        keyword_entries = [e for k, e in entries_in_window if k == keyword]
                        if keyword_entries:
                            entry = keyword_entries[0]
                            all_entries_for_keyword = target_related_entries[keyword]
                            
                            avg_score = sum(e.sentiment_score for e in all_entries_for_keyword) / len(all_entries_for_keyword)
                            avg_sentiment = self._calc_sentiment_label(avg_score)
                            
                            peak_rank = min(e.rank for e in all_entries_for_keyword)
                            stay_minutes = (all_entries_for_keyword[-1].timestamp - 
                                           all_entries_for_keyword[0].timestamp).total_seconds() / 60
                            
                            other_keywords = [k for k in keywords_in_window if k != keyword]
                            
                            events.append(AnomalyEvent(
                                keyword=keyword,
                                anomaly_type="synonym_dispersion",
                                detected_time=entry.timestamp,
                                first_seen_time=all_entries_for_keyword[0].timestamp,
                                peak_rank=peak_rank,
                                rank_change=0,
                                stay_duration_minutes=int(stay_minutes),
                                avg_sentiment=avg_sentiment,
                                avg_sentiment_score=avg_score,
                                risk_level="medium",
                                related_keywords=other_keywords,
                                history_snapshot=all_entries_for_keyword,
                                monitor_target_match=True
                            ))
        return events

    def detect_all(self, all_entries: List[HotSearchEntry],
                   baseline_start: datetime.datetime,
                   monitor_start: datetime.datetime,
                   monitor_end: datetime.datetime) -> List[AnomalyEvent]:
        events = []
        grouped = self._group_by_keyword(all_entries)
        seen_keywords = set()
        
        for keyword, history in grouped.items():
            if not self.is_target_related(keyword):
                continue
                
            sudden = self.detect_sudden_top10(history, baseline_start, monitor_start)
            if sudden:
                events.append(sudden)
                seen_keywords.add(keyword)
                
            rebound = self.detect_drop_rebound(history, monitor_start)
            if rebound and keyword not in seen_keywords:
                events.append(rebound)
                seen_keywords.add(keyword)
        
        dispersion_events = self.detect_synonym_dispersion(all_entries, monitor_start)
        for evt in dispersion_events:
            if evt.keyword not in seen_keywords:
                events.append(evt)
                seen_keywords.add(evt.keyword)
        
        events.sort(key=lambda x: (x.risk_level != "high", 
                                   x.risk_level != "medium",
                                   x.detected_time))
        return events

    def _calc_sentiment_label(self, score: float) -> str:
        if score >= 0.3:
            return "positive"
        elif score <= -0.3:
            return "negative"
        else:
            return "neutral"

    def _calc_risk_level(self, rank_change: int, stay_minutes: int, sentiment_score: float) -> str:
        score = 0
        if rank_change >= 20:
            score += 2
        elif rank_change >= 10:
            score += 1
            
        if stay_minutes >= 120:
            score += 2
        elif stay_minutes >= 60:
            score += 1
            
        if sentiment_score <= -0.5:
            score += 2
        elif sentiment_score <= -0.3:
            score += 1
            
        if score >= 4:
            return "high"
        elif score >= 2:
            return "medium"
        else:
            return "low"
