"""ui.py - 介面層
內容：主視窗、新增電器對話框(QDialog)、Matplotlib 圖表。
"""
from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QComboBox, QTableWidget, QTableWidgetItem, QDialog,
                             QFormLayout, QDialogButtonBox, QMessageBox, QHeaderView,
                             QFrame, QAbstractItemView)
from PyQt5.QtCore import Qt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import matplotlib
matplotlib.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "PingFang TC", "Noto Sans CJK TC", "SimHei", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False

from energy import ApplianceList, ApplianceFactory, RATE_STRATEGIES, calculate_bill, saving_suggestion, yearly_trend
from storage import validate_appliance, save_appliances, load_appliances

DATA_FILE = "appliances.json"

# 配色
PRIMARY, SUMMER, TEXT, MUTED = "#2563eb", "#f97316", "#1f2937", "#6b7280"
PALETTE = ["#2563eb", "#10b981", "#f59e0b", "#8b5cf6", "#ef4444", "#06b6d4", "#ec4899", "#84cc16"]

# 介面樣式表(QSS，語法類似 CSS)
STYLE = f"""
QMainWindow, QDialog, QWidget#root {{ background: #f3f4f6; }}
QWidget {{ font-family: "Microsoft JhengHei UI", "Microsoft JhengHei", "Noto Sans CJK TC"; font-size: 14px; color: {TEXT}; }}
QLabel#title {{ font-size: 24px; font-weight: bold; }}
QLabel#subtitle, QLabel#cardName {{ color: {MUTED}; }}
QLabel#value {{ font-size: 28px; font-weight: bold; color: {PRIMARY}; }}
QFrame#card {{ background: white; border: 1px solid #e5e7eb; border-radius: 10px; }}
QPushButton {{ background: white; border: 1px solid #d1d5db; border-radius: 6px; padding: 7px 16px; }}
QPushButton:hover {{ background: #eff6ff; border-color: {PRIMARY}; }}
QPushButton#primary {{ background: {PRIMARY}; border-color: {PRIMARY}; color: white; font-weight: bold; }}
QPushButton#primary:hover {{ background: #1d4ed8; }}
QLineEdit {{ background: white; border: 1px solid #d1d5db; border-radius: 6px; padding: 6px 8px; }}
QLineEdit:focus {{ border-color: {PRIMARY}; }}
QTableWidget {{ background: white; alternate-background-color: #f9fafb; border: 1px solid #e5e7eb;
               border-radius: 8px; gridline-color: #f3f4f6; selection-background-color: #dbeafe;
               selection-color: {TEXT}; }}
QHeaderView::section {{ background: #f9fafb; border: none; border-bottom: 1px solid #e5e7eb;
                       padding: 7px; font-weight: bold; }}
"""


def make_card(title, content):
    """建立白底卡片：上方小標題、下方內容元件。"""
    card = QFrame()
    card.setObjectName("card")
    box = QVBoxLayout(card)
    box.setContentsMargins(16, 10, 16, 10)
    name = QLabel(title)
    name.setObjectName("cardName")
    box.addWidget(name)
    box.addWidget(content)
    return card


class AddApplianceDialog(QDialog):
    """新增電器對話框：選類型會自動帶入預設功率與時數（Factory）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("新增電器")
        self.kind = QComboBox()
        self.kind.addItems(ApplianceFactory.types())
        self.name = QLineEdit()
        self.watts = QLineEdit()
        self.hours = QLineEdit()
        form = QFormLayout(self)
        form.addRow("類型", self.kind)
        form.addRow("名稱", self.name)
        form.addRow("功率 (W)", self.watts)
        form.addRow("每日使用時數", self.hours)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.kind.currentTextChanged.connect(self.fill_defaults)
        self.fill_defaults(self.kind.currentText())

    def fill_defaults(self, kind):
        """依電器類型帶入預設名稱、功率與時數。"""
        a = ApplianceFactory.create(kind)
        self.name.setText(a.name)
        self.watts.setText(str(int(a.watts)))
        self.hours.setText(str(int(a.hours_per_day)))

    def get_appliance(self):
        """驗證對話框輸入並回傳 Appliance。"""
        return validate_appliance(self.name.text(), self.watts.text(), self.hours.text())


class ChartCanvas(FigureCanvasQTAgg):
    """內嵌 Matplotlib：左上圓餅圖(用電占比)、右上長條圖(各電器度數)、下方全年電費趨勢。"""

    def __init__(self):
        self.fig = Figure(figsize=(9, 5))
        super().__init__(self.fig)
        self.setMinimumHeight(420)
        self.update_chart([])

    def update_chart(self, detail, trend=None):
        """依最新計算結果重畫三張圖。"""
        self.fig.clear()
        if not detail or sum(k for _, k in detail) <= 0:
            ax = self.fig.add_subplot(111)
            ax.text(0.5, 0.5, "按「計算」後顯示圖表", ha="center", va="center", color=MUTED)
            ax.axis("off")
            self.draw()
            return
        names, kwhs = zip(*detail)
        colors = [PALETTE[i % len(PALETTE)] for i in range(len(names))]
        ax1, ax2 = self.fig.add_subplot(221), self.fig.add_subplot(222)
        ax3 = self.fig.add_subplot(212)

        wedges, _ = ax1.pie(kwhs, colors=colors, startangle=90,
                            wedgeprops={"width": 0.4, "edgecolor": "white"})
        total = sum(kwhs)  # 名稱與百分比放在圖例，避免小區塊文字重疊
        ax1.legend(wedges, [f"{n}  {k / total:.1%}" for n, k in detail],
                   loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False)
        ax1.set_title("用電占比")

        positions = range(len(names))  # 用序號定位，同名電器才不會疊在一起
        bars = ax2.bar(positions, kwhs, color=colors, width=0.6)
        ax2.bar_label(bars, fmt="%.0f", padding=2)
        ax2.set_xticks(positions)
        ax2.set_xticklabels(names)
        ax2.set_title("各電器月用電度數")
        ax2.margins(y=0.15)

        if trend:
            months, costs = zip(*trend)
            month_colors = [SUMMER if 6 <= m <= 9 else PRIMARY for m in months]
            bars = ax3.bar([str(m) for m in months], costs, color=month_colors, width=0.6)
            ax3.bar_label(bars, fmt="%.0f", padding=2, fontsize=9)
            ax3.set_title("全年每月電費趨勢（累進費率，橘色為夏月 6~9 月）")
            ax3.set_xlabel("月份")
            ax3.set_ylabel("電費(元)")
            ax3.margins(y=0.18)

        for ax in (ax2, ax3):
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
        self.fig.tight_layout()
        self.draw()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("智慧家庭能源管理系統")
        self.resize(1000, 900)
        self.appliances = ApplianceList(load_appliances(DATA_FILE))

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["名稱", "功率(W)", "每日時數", "月用電(度)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)  # 表格唯讀
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setFixedHeight(150)
        self.rate_box = QComboBox()
        self.rate_box.setMinimumHeight(32)
        self.rate_box.addItems(list(RATE_STRATEGIES))
        self.budget = QLineEdit()
        self.budget.setPlaceholderText("每月電費預算(元)，可留空")
        self.usage = QLabel("—")    # 月用電度數
        self.result = QLabel("—")   # 預估電費
        self.usage.setObjectName("value")
        self.result.setObjectName("value")
        self.tip = QLabel("請新增電器後按「計算」")
        self.tip.setWordWrap(True)
        self.canvas = ChartCanvas()

        btn_add, btn_del, btn_calc = QPushButton("新增電器"), QPushButton("刪除選取"), QPushButton("計算")
        btn_add.clicked.connect(self.add_appliance)
        btn_del.clicked.connect(self.delete_selected)
        btn_calc.clicked.connect(self.calculate)
        self.rate_box.currentTextChanged.connect(lambda _: self.update_results())

        btn_calc.setObjectName("primary")

        title = QLabel("智慧家庭能源管理系統")
        title.setObjectName("title")
        subtitle = QLabel("輸入家中電器，估算每月用電與電費")
        subtitle.setObjectName("subtitle")

        top = QHBoxLayout()
        top.addWidget(btn_add)
        top.addWidget(btn_del)
        top.addStretch()
        top.addWidget(QLabel("電價方案"))
        top.addWidget(self.rate_box)
        self.budget.setFixedWidth(220)
        top.addWidget(self.budget)
        top.addWidget(btn_calc)

        cards = QHBoxLayout()
        cards.addWidget(make_card("月總用電", self.usage), 1)
        cards.addWidget(make_card("預估電費", self.result), 1)
        cards.addWidget(make_card("節電建議", self.tip), 2)

        chart_card = QFrame()
        chart_card.setObjectName("card")
        QVBoxLayout(chart_card).addWidget(self.canvas)

        root = QWidget()
        root.setObjectName("root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addLayout(top)
        layout.addWidget(self.table)
        layout.addLayout(cards)
        layout.addWidget(chart_card, 1)
        self.setCentralWidget(root)
        self.setStyleSheet(STYLE)
        self.appliances.subscribe(self.refresh_table)  # Observer：清單一變就自動重繪
        self.refresh_table()

    # ---- 事件處理 ----
    def add_appliance(self):
        """開啟新增對話框，輸入錯誤時顯示警告。"""
        dlg = AddApplianceDialog(self)
        if dlg.exec_() == QDialog.Accepted:
            try:
                self.appliances.append(dlg.get_appliance())
            except ValueError as e:
                QMessageBox.warning(self, "輸入錯誤", str(e))
                return

    def delete_selected(self):
        """確認後刪除表格中選取的電器。"""
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "提示", "請先選取要刪除的電器")
            return
        if QMessageBox.question(self, "確認", f"確定刪除「{self.appliances[row].name}」？") == QMessageBox.Yes:
            del self.appliances[row]

    def update_results(self):
        """依目前清單與電價方案更新卡片和圖表；清單為空時清除舊結果。"""
        if not self.appliances:
            self.usage.setText("—")
            self.result.setText("—")
            self.tip.setText("請新增電器後按「計算」")
            self.canvas.update_chart([])
            return None
        strategy = RATE_STRATEGIES[self.rate_box.currentText()]
        r = calculate_bill(self.appliances, strategy)
        self.usage.setText(f"{r['kwh']:.1f} 度")
        self.result.setText(f"{r['cost']:,.0f} 元")
        self.tip.setText(saving_suggestion(self.appliances, strategy))
        self.canvas.update_chart(r["detail"], yearly_trend(self.appliances))
        return r

    def calculate(self):
        """按下「計算」：更新結果，並檢查是否超過預算。"""
        r = self.update_results()
        if r is None:
            QMessageBox.warning(self, "無資料", "請先新增電器")
            return
        text = self.budget.text().strip()
        if text:
            try:
                if r["cost"] > float(text):
                    QMessageBox.warning(self, "超出預算", f"預估電費 {r['cost']:.0f} 元，已超過預算 {text} 元！")
            except ValueError:
                QMessageBox.warning(self, "輸入錯誤", "預算必須是數字")

    def refresh_table(self):
        """重繪表格並存檔（由 Observer 觸發）。"""
        self.table.setRowCount(len(self.appliances))
        for i, a in enumerate(self.appliances):
            for j, v in enumerate((a.name, a.watts, a.hours_per_day, f"{a.monthly_kwh():.1f}")):
                item = QTableWidgetItem(str(v))
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, j, item)
        save_appliances(self.appliances, DATA_FILE)
        self.update_results()  # 清單變動後，下方資訊與圖表同步更新

    def closeEvent(self, event):
        """關閉視窗前存檔。"""
        save_appliances(self.appliances, DATA_FILE)
        super().closeEvent(event)
