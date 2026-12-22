"""
Модуль содержит функцию для симуляции пост-кампании и оценки статистической значимости инкрементальной конверсии и чистой прибыли на клиента (ARPU / AMPU).

Основные функции:
    simulate_and_evaluate_ab: Симулирует пост-кампанию и оценивает статистическую значимость инкрементальной конверсии и чистой прибыли на клиента (ARPU / AMPU).
"""

import hashlib
import json

import numpy as np
from scipy import stats

from tools import CATALOG_ECONOMICS, SCORED_CLIENTS


def simulate_and_evaluate_ab(
    campaign_name: str,
    category: str,
    discount_pct: float,
    min_recency_days: int,
    min_uplift: float,
    control_share: float = 0.2,
    alpha: float = 0.05,
) -> str:
    """
    Симулирует пост-кампанию (7 дней после запуска) и оценивает статистическую
    значимость инкрементальной конверсии и чистой прибыли на клиента (ARPU / AMPU).
    """
    if category not in CATALOG_ECONOMICS:
        return json.dumps({"error": f"Категория {category} не найдена."})

    # 1. Восстанавливаем тот же сегмент и детерминированный сплит по хэшу
    seg = SCORED_CLIENTS[
        (SCORED_CLIENTS["recency_days"] >= min_recency_days)
        & (SCORED_CLIENTS["uplift"] >= min_uplift)
    ].copy()

    if len(seg) < 30:
        return json.dumps(
            {"error": "Недостаточный размер выборки для A/B-оценки (< 30 клиентов)."}
        )

    def assign_group(cid: str) -> str:
        h = int(hashlib.sha256(f"{campaign_name}:{cid}".encode()).hexdigest(), 16) % 100
        return "control" if h < (control_share * 100) else "treatment"

    seg["ab_group"] = seg["client_id"].apply(assign_group)

    # 2. Симулируем фактические покупки и чистую маржу (AMPU — Average Margin Per User)
    rng = np.random.default_rng(abs(hash(campaign_name)) % (2**32))
    markup = CATALOG_ECONOMICS[category]["markup_pct"] / 100.0
    cogs_ratio = 1.0 / (1.0 + markup)

    # Истинная вероятность покупки с учётом затухания эффекта скидки в реальности
    true_prob = np.where(
        seg["ab_group"] == "treatment",
        seg["p_buy_with_promo"],
        seg["p_buy_no_promo"],
    )
    seg["purchased"] = rng.binomial(1, np.clip(true_prob, 0, 1))

    # Считаем фактическую валовую маржу с каждого клиента (0, если не купил)
    eff_price_ratio = np.where(
        seg["ab_group"] == "treatment", 1.0 - discount_pct / 100.0, 1.0
    )
    margin_rate = (eff_price_ratio - cogs_ratio) / eff_price_ratio
    seg["realized_margin_rub"] = seg["purchased"] * seg["avg_check"] * margin_rate

    treat = seg[seg["ab_group"] == "treatment"]
    ctrl = seg[seg["ab_group"] == "control"]

    # 3. Статистический тест по марже на пользователя (Welch's t-test — устойчив к разным дисперсиям и размерам групп)
    t_stat, p_val_margin = stats.ttest_ind(
        treat["realized_margin_rub"], ctrl["realized_margin_rub"], equal_var=False
    )

    # 4. Доверительный интервал (95% CI) для разницы средней маржи на клиента
    diff_ampu = treat["realized_margin_rub"].mean() - ctrl["realized_margin_rub"].mean()
    se_diff = np.sqrt(
        treat["realized_margin_rub"].var(ddof=1) / len(treat)
        + ctrl["realized_margin_rub"].var(ddof=1) / len(ctrl)
    )
    ci_low, ci_high = stats.norm.interval(1 - alpha, loc=diff_ampu, scale=se_diff)

    # 5. Итоговые бизнес-метрики
    cr_treat = treat["purchased"].mean()
    cr_ctrl = ctrl["purchased"].mean()
    total_incremental_margin = diff_ampu * len(treat)
    is_significant = bool(p_val_margin < alpha and diff_ampu > 0)

    return json.dumps(
        {
            "campaign_name": campaign_name,
            "sample_sizes": {"treatment": len(treat), "control": len(ctrl)},
            "conversion_rate": {
                "treatment_pct": round(cr_treat * 100, 2),
                "control_pct": round(cr_ctrl * 100, 2),
                "observed_uplift_pp": round((cr_treat - cr_ctrl) * 100, 2),
            },
            "margin_per_user_rub": {
                "treatment_ampu": round(treat["realized_margin_rub"].mean(), 2),
                "control_ampu": round(ctrl["realized_margin_rub"].mean(), 2),
                "incremental_ampu": round(diff_ampu, 2),
                "ci_95_rub": [round(ci_low, 2), round(ci_high, 2)],
            },
            "statistics": {
                "t_statistic": round(float(t_stat), 3),
                "p_value": round(float(p_val_margin), 4),
                "alpha": alpha,
                "is_statistically_significant": is_significant,
            },
            "total_incremental_profit_rub": round(total_incremental_margin, 2),
            "recommendation": (
                "SCALE: Кампания статистически значимо увеличивает чистую маржу."
                if is_significant
                else "STOP / ADJUST: Статистически значимого прироста чистой маржи не выявлено (возможна каннибализация)."
            ),
        },
        ensure_ascii=False,
    )
