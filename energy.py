"""energy.py - 業務邏輯層
內容：電器類別、計費策略(Strategy)、電器工廠(Factory)、電費計算與節電建議。
本檔不依賴 PyQt5，可單獨測試。
"""
import calendar
from abc import ABC, abstractmethod


class Appliance:
    """單一電器：名稱、功率(W)、每日使用時數(h)。"""

    def __init__(self, name, watts, hours_per_day):
        self.name = name
        self.watts = float(watts)
        self.hours_per_day = float(hours_per_day)

    def monthly_kwh(self, days=30):
        """月用電度數 = 瓦數 x 每日時數 x 天數 / 1000"""
        return self.watts * self.hours_per_day * days / 1000

    def to_dict(self):
        return {"name": self.name, "watts": self.watts, "hours_per_day": self.hours_per_day}

    @classmethod
    def from_dict(cls, d):
        return cls(d["name"], d["watts"], d["hours_per_day"])


# ---------------- Strategy 模式：計費策略 ----------------
class RateStrategy(ABC):
    """計費策略基底類別，子類別實作 calculate(kwh)。"""
    label = "未命名方案"

    @abstractmethod
    def calculate(self, kwh):
        """輸入月總度數，回傳電費(元)。"""


class FlatRate(RateStrategy):
    """平均電價(概算)：台電並無固定單一電價，此方案僅以住宅平均電價 3.7823 元/度概算，
    資料來源為經濟部公告之住宅平均電價（新聞報導），不是電價表上的正式費率。"""
    label = "平均電價(概算)"

    def __init__(self, price=3.7823):
        self.price = price

    def calculate(self, kwh):
        return kwh * self.price


class TieredRate(RateStrategy):
    """累進費率：用愈多、單價愈高。資料：台電電價表 住宅非時間電價（114年10月1日起實施）。
    夏月 6/1~9/30，非夏月為其餘月份。"""
    # (該級距上限度數, 單價)
    NON_SUMMER = [(120, 1.78), (330, 2.26), (500, 3.13), (700, 4.24), (1000, 5.27), (float("inf"), 7.03)]
    SUMMER = [(120, 1.78), (330, 2.55), (500, 3.80), (700, 5.14), (1000, 6.44), (float("inf"), 8.86)]

    MIN_CHARGE = 100  # 電價表第三章：當月電費未滿 100 元者，以 100 元計收

    def __init__(self, summer=False):
        self.tiers = self.SUMMER if summer else self.NON_SUMMER
        self.label = "累進費率(夏月)" if summer else "累進費率(非夏月)"

    def calculate(self, kwh):
        cost, lower = 0.0, 0.0
        for upper, price in self.tiers:
            if kwh > lower:
                cost += (min(kwh, upper) - lower) * price
            lower = upper
        return max(cost, self.MIN_CHARGE)


# 離峰日(平日但全日離峰)：依台電「時間電價日曆表」115年(2026)、116年(2027)整理
OFFPEAK_WEEKDAYS = {
    2026: {(1, 1), (2, 16), (2, 17), (2, 18), (2, 19), (2, 20), (5, 1), (6, 19), (9, 25), (9, 28), (12, 25)},
    2027: {(1, 1), (2, 4), (2, 5), (2, 8), (2, 9), (2, 10), (4, 5), (6, 9), (9, 15), (9, 28), (10, 25)},
}


def peak_ratio(year, month):
    """簡易型二段式：週一至週五(扣除離峰日)每日 15 小時為尖峰，其餘全為離峰。
    假設每天 24 小時用電量平均分布，回傳該月「尖峰用電占比」。"""
    days = calendar.monthrange(year, month)[1]
    holidays = OFFPEAK_WEEKDAYS.get(year, set())
    peak_days = sum(1 for d in range(1, days + 1)
                    if calendar.weekday(year, month, d) < 5 and (month, d) not in holidays)
    return peak_days * 15 / (days * 24)


class TimeOfUseRate(RateStrategy):
    """簡易型二段式時間電價。資料：台電電價表（114年10月1日起實施）。
    基本電費每戶每月 75 元；夏月 尖峰 5.16/離峰 2.06、非夏月 尖峰 4.93/離峰 1.99 (元/度)；
    每月總度數超過 2000 度之部分每度加 1.04 元。
    「尖峰用電占比」預設取 116年(2027) 該季各月平均（假設每天用電平均分布），可自行指定。"""

    def __init__(self, summer=False, peak_share=None, year=2027):
        self.summer = summer
        self.peak_price, self.offpeak_price = (5.16, 2.06) if summer else (4.93, 1.99)
        self.base_fee = 75.0
        self.surcharge_kwh, self.surcharge = 2000, 1.04
        if peak_share is None:
            months = [m for m in range(1, 13) if (6 <= m <= 9) == summer]
            peak_share = sum(peak_ratio(year, m) for m in months) / len(months)
        self.peak_ratio = peak_share
        self.label = "時間電價(簡易二段式,夏月)" if summer else "時間電價(簡易二段式,非夏月)"

    def calculate(self, kwh):
        flow = kwh * (self.peak_ratio * self.peak_price + (1 - self.peak_ratio) * self.offpeak_price)
        extra = max(0, kwh - self.surcharge_kwh) * self.surcharge
        return self.base_fee + flow + extra


# 方案名稱 -> 策略物件，UI 的 QComboBox 直接用這份表
RATE_STRATEGIES = {s.label: s for s in (FlatRate(), TieredRate(summer=False), TieredRate(summer=True),
          TimeOfUseRate(summer=False), TimeOfUseRate(summer=True))}


# ---------------- Factory 模式：電器工廠 ----------------
class ApplianceFactory:
    """依電器類型建立物件，並帶入預設功率與時數。"""
    PRESETS = {
        "冷氣": (1000, 8),
        "冰箱": (150, 24),
        "電視": (120, 4),
        "電燈": (30, 6),
        "電風扇": (50, 6),
        "自訂": (100, 1),
    }

    @classmethod
    def types(cls):
        return list(cls.PRESETS)

    @classmethod
    def create(cls, kind, name=None, watts=None, hours=None):
        default_w, default_h = cls.PRESETS[kind]
        return Appliance(name or kind,
                         default_w if watts is None else watts,
                         default_h if hours is None else hours)


# ---------------- 計算與分析 ----------------
def calculate_bill(appliances, strategy):
    """回傳 {"kwh": 總度數, "cost": 電費, "detail": [(名稱, 度數), ...]}"""
    detail = [(a.name, a.monthly_kwh()) for a in appliances]
    total = sum(k for _, k in detail)
    return {"kwh": total, "cost": strategy.calculate(total), "detail": detail}


def yearly_trend(appliances):
    """全年 12 個月的電費趨勢：回傳 [(月份, 電費), ...]。
    假設每月用電量相同，差異來自夏月(6~9月)與非夏月的累進費率不同。"""
    total_kwh = sum(a.monthly_kwh() for a in appliances)
    return [(m, TieredRate(summer=6 <= m <= 9).calculate(total_kwh)) for m in range(1, 13)]


def top_consumer(appliances):
    """耗電最高的電器；清單為空回傳 None。"""
    return max(appliances, key=lambda a: a.monthly_kwh(), default=None)


def saving_suggestion(appliances, strategy, cut_hours=1):
    """試算：耗電最高的電器每天少用 cut_hours 小時可省多少錢。"""
    top = top_consumer(appliances)
    if top is None or top.hours_per_day <= 0:
        return "尚無資料可分析。"
    before = calculate_bill(appliances, strategy)["cost"]
    original = top.hours_per_day
    top.hours_per_day = max(0, original - cut_hours)
    after = calculate_bill(appliances, strategy)["cost"]
    top.hours_per_day = original  # 還原，避免改到使用者資料
    return f"耗電最高：{top.name}。每天少用 {cut_hours} 小時，每月約可省 {before - after:.0f} 元。"


# ---------------- Observer 模式：資料變動自動通知 ----------------
class ApplianceList(list):
    """電器清單（Subject）。新增或刪除時，自動通知所有訂閱者（Observer）。"""

    def __init__(self, items=()):
        super().__init__(items)
        self._observers = []

    def subscribe(self, callback):
        """訂閱：清單改變時會呼叫 callback()。"""
        self._observers.append(callback)

    def _notify(self):
        for cb in self._observers:
            cb()

    def append(self, item):
        super().append(item)
        self._notify()

    def __delitem__(self, index):
        super().__delitem__(index)
        self._notify()
