"""构建交互式 Demo 页面：docs/index.html

数据全部由本脚本按与 src/metrics_calc.py 相同的口径生成，随后内联进单文件页面，
页面加载时会用同一套公式重算一遍，并与这里生成的参照值逐条比对。

用法：
    python tools/build_demo.py
"""

import json
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "demo" / "template.html"
OUTPUT = ROOT / "docs" / "index.html"

# 与 src/metrics_calc.py 完全一致的默认阈值
DEFAULT_ROI_FLOOR = 2.0
DEFAULT_STOCK_LINE = 150
DEFAULT_DROP_RATIO = 0.8

# 页面上可调的三组阈值（滑块正好落在这些取值上）
ROI_FLOORS = [round(0.5 + i * 0.5, 1) for i in range(10)]   # 0.5 ~ 5.0
STOCK_LINES = [50 + i * 50 for i in range(12)]              # 50 ~ 600
DROP_RATIOS = [0.6, 0.7, 0.8, 0.9, 1.0]

# 模型小结示例：按 Dify 里 system prompt 的三段式约束撰写，非实时模型调用
SUMMARY_TEXT = (
    "今日概况：当日访客 686 人、支付订单 20 单，净 GMV 1345 元，转化率 2.92%。"
    "广告花费 360 元，广告 ROI 3.74，投放效率高于阈值。\n"
    "异常归因：库存 533 件，高于 150 件的安全线；订单量较昨日 14 单有所回升，"
    "三项阈值均未触发，当日无异常项。\n"
    "明日动作：维持当前投放节奏，重点观察转化率能否回到 3% 以上。库存充足，按常规周期补货即可。"
)


def generate_mock_rows(seed=42, rows=30, start_date=datetime(2026, 11, 1)):
    """与 src/metrics_calc.py 中的同名函数逐行一致，保证数据同源。"""
    random.seed(seed)
    data = []
    for i in range(rows):
        d = start_date + timedelta(days=i)
        visitor = random.randint(200, 800)
        cart_add = random.randint(30, 150)
        pay_order = random.randint(10, 60)
        gmv = random.randint(800, 4000)
        refund_amount = random.randint(0, 600)
        ad_cost = random.randint(50, 400)
        stock = random.randint(100, 800)
        if refund_amount < gmv:
            data.append({
                "date": d.strftime("%Y-%m-%d"),
                "visitor": visitor,
                "pay_order": pay_order,
                "gmv": gmv,
                "refund_amount": refund_amount,
                "ad_cost": ad_cost,
                "stock": stock,
            })
    return data


def round_half_up(value, digits):
    """与页面 JS 的取整方式一致：floor(x * 10^n + 0.5) / 10^n。"""
    factor = 10 ** digits
    return math.floor(value * factor + 0.5) / factor


def build_days(rows):
    days = []
    for i, row in enumerate(rows):
        yesterday = rows[i - 1] if i > 0 else None
        net_gmv = row["gmv"] - row["refund_amount"]
        ad_roi_raw = net_gmv / row["ad_cost"]
        days.append({
            "date": row["date"],
            "visitor": row["visitor"],
            "pay_order": row["pay_order"],
            "gmv": row["gmv"],
            "refund": row["refund_amount"],
            "net_gmv": net_gmv,
            "conversion_rate": round_half_up(row["pay_order"] / row["visitor"], 4),
            "ad_cost": row["ad_cost"],
            "ad_roi": round_half_up(net_gmv / row["ad_cost"], 2),
            "ad_roi_raw": ad_roi_raw,
            "stock": row["stock"],
            "yesterday_pay_order": yesterday["pay_order"] if yesterday else None,
        })
    return days


def alert_mask(day, roi_floor, stock_line, drop_ratio):
    """异常掩码：bit0 广告 ROI 偏低，bit1 库存低于安全线，bit2 订单环比下滑。

    这里用未取整的 ROI 做比较，与 src/metrics_calc.py 里「先比较、后取整」的顺序一致。
    """
    mask = 0
    if day["ad_roi_raw"] < roi_floor:
        mask |= 1
    if day["stock"] < stock_line:
        mask |= 2
    if day["yesterday_pay_order"] is not None and day["pay_order"] < day["yesterday_pay_order"] * drop_ratio:
        mask |= 4
    return mask


def build_masks(days):
    """30 天 × 600 组阈值的异常掩码，每天压成一个 600 字符的串。"""
    masks = []
    for day in days:
        chars = []
        for roi_floor in ROI_FLOORS:
            for stock_line in STOCK_LINES:
                for drop_ratio in DROP_RATIOS:
                    chars.append(str(alert_mask(day, roi_floor, stock_line, drop_ratio)))
        masks.append("".join(chars))
    return masks


def main():
    rows = generate_mock_rows()
    days = build_days(rows)
    masks = build_masks(days)

    combos = len(ROI_FLOORS) * len(STOCK_LINES) * len(DROP_RATIOS)
    data = {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "seed": 42,
        "days": days,
        "roiFloors": ROI_FLOORS,
        "stockLines": STOCK_LINES,
        "dropRatios": DROP_RATIOS,
        "defaults": {
            "roiIdx": ROI_FLOORS.index(DEFAULT_ROI_FLOOR),
            "stockIdx": STOCK_LINES.index(DEFAULT_STOCK_LINE),
            "dropIdx": DROP_RATIOS.index(DEFAULT_DROP_RATIO),
        },
        "masks": masks,
        "summary": {"date": days[-1]["date"], "text": SUMMARY_TEXT},
        "checks": {"days": len(days), "combos": combos, "comparisons": len(days) * combos},
    }

    html = TEMPLATE.read_text(encoding="utf-8")
    if "__DEMO_DATA__" not in html:
        raise SystemExit("模板里找不到 __DEMO_DATA__ 占位符")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    html = html.replace("__DEMO_DATA__", payload)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(html, encoding="utf-8")

    print(f"days={len(days)} combos={combos} comparisons={len(days) * combos}")
    print(f"最后一天 {days[-1]['date']}: 净GMV={days[-1]['net_gmv']} 转化率={days[-1]['conversion_rate']} "
          f"ROI={days[-1]['ad_roi']} 库存={days[-1]['stock']} mask={alert_mask(days[-1], 2.0, 150, 0.8)}")
    print(f"写出 {OUTPUT} ({OUTPUT.stat().st_size} B)")


if __name__ == "__main__":
    main()
