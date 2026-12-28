"""销售日报指标计算脚本。

对应 Dify 工作流中的「代码执行」节点：输入当日经营原始数据，输出结构化指标与异常提醒。
工作流内版本由 random.seed(42) 生成 30 天模拟数据；这里的 main() 保留了同样的口径，
方便脱离 Dify 单独复现和调试。
"""

import random
from datetime import datetime, timedelta

# 异常判定阈值（可按店铺实际情况调整）
AD_ROI_FLOOR = 2.0            # 广告 ROI 低于此值视为投放效率偏低
STOCK_SAFETY_LINE = 150       # 库存安全线（件）
ORDER_DROP_RATIO = 0.8        # 订单环比低于昨日 80% 视为下滑


def generate_mock_rows(seed=42, rows=30, start_date=datetime(2026, 11, 1)):
    """生成模拟的每日经营数据，用于在没有真实数据源时跑通链路。"""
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


def calc_metrics(today, yesterday):
    """按统一口径计算当日指标，并生成异常提醒。

    口径说明：
    - 净 GMV = 成交金额 - 退款金额（未扣广告费）
    - 转化率 = 支付订单数 / 访客数
    - 广告 ROI = 净 GMV / 广告花费
    """
    net_gmv = today["gmv"] - today["refund_amount"]
    conversion_rate = today["pay_order"] / today["visitor"]
    ad_roi = net_gmv / today["ad_cost"]

    alerts = []
    if ad_roi < AD_ROI_FLOOR:
        alerts.append("广告ROI偏低，建议核查投放")
    if today["stock"] < STOCK_SAFETY_LINE:
        alerts.append("库存低于安全线，需要备货")
    if today["pay_order"] < yesterday["pay_order"] * ORDER_DROP_RATIO:
        alerts.append("订单量环比下滑超20%")

    return {
        "date": today["date"],
        "visitor": today["visitor"],
        "pay_order": today["pay_order"],
        "net_gmv": round(net_gmv, 2),
        "conversion_rate": round(conversion_rate, 4),
        "ad_cost": round(today["ad_cost"], 2),
        "ad_roi": round(ad_roi, 2),
        "stock": today["stock"],
        "yesterday_pay_order": yesterday["pay_order"],
        "alerts": alerts,
    }


def main():
    data = generate_mock_rows()
    today = data[-1]
    yesterday = data[-2]
    return {"metrics": calc_metrics(today, yesterday)}


if __name__ == "__main__":
    import json

    print(json.dumps(main(), ensure_ascii=False, indent=2))
