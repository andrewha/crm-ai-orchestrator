"""
Модуль содержит функции для работы с моделю UpliftModel, анализом данных, вычислением маржинальности кампаний и запуском A/B-тестов в CRM.

Основные функции:
    query_uplift_segment: Выбирает целевой сегмент из DWH на основе ML-скоринга.
    simulate_campaign_economics: Считает маржинальность акции с учётом наценки, скидки и каннибализации.
    launch_ab_campaign: Запускает кампанию в CRM с детерминированным A/B-сплитом и жёстким guardrail на маржу.
"""

import hashlib
import json

from data_and_ml import UpliftModel

# Инициализируем витрину и модель при старте среды
ml_engine = UpliftModel()
DWH_CLIENTS = ml_engine.generate_mock_dwh(2000)
ml_engine.fit(DWH_CLIENTS)
SCORED_CLIENTS = ml_engine.predict_uplift(DWH_CLIENTS)

# Справочник себестоимости и наценки по категориям (имитация 1С)
CATALOG_ECONOMICS = {
    "gold_rings": {"markup_pct": 120.0, "min_allowed_margin_pct": 25.0},
    "silver_chains": {"markup_pct": 150.0, "min_allowed_margin_pct": 30.0},
    "diamonds": {"markup_pct": 90.0, "min_allowed_margin_pct": 20.0},
}


def query_uplift_segment(min_recency_days: int, min_uplift: float) -> str:
    """Выбирает целевой сегмент из DWH на основе ML-скоринга."""
    seg = SCORED_CLIENTS[
        (SCORED_CLIENTS["recency_days"] >= min_recency_days)
        & (SCORED_CLIENTS["uplift"] >= min_uplift)
    ]
    return json.dumps(
        {
            "segment_size": len(seg),
            "avg_check": round(seg["avg_check"].mean(), 2) if len(seg) else 0,
            "avg_uplift": round(seg["uplift"].mean(), 4) if len(seg) else 0,
            "sample_client_ids": seg["client_id"].head(5).tolist(),
        },
        ensure_ascii=False,
    )


def simulate_campaign_economics(
    category: str,
    discount_pct: float,
    segment_size: int,
    avg_check: float,
    avg_uplift: float,
) -> str:
    """Считает маржинальность акции с учётом наценки, скидки и каннибализации."""
    if category not in CATALOG_ECONOMICS:
        return json.dumps({"error": f"Категория {category} не найдена в 1С."})

    markup = CATALOG_ECONOMICS[category]["markup_pct"] / 100.0
    min_margin = CATALOG_ECONOMICS[category]["min_allowed_margin_pct"]

    # Базовая доля себестоимости в цене: 1 / (1 + markup)
    cogs_ratio = 1.0 / (1.0 + markup)
    effective_price_ratio = 1.0 - (discount_pct / 100.0)

    # Итоговая валовая маржа после скидки: (Цена_со_скидкой - Себестоимость) / Цена_со_скидкой
    net_margin_pct = (
        (effective_price_ratio - cogs_ratio) / effective_price_ratio
    ) * 100.0
    incremental_orders = int(segment_size * avg_uplift)
    incremental_profit = (
        incremental_orders
        * avg_check
        * effective_price_ratio
        * (net_margin_pct / 100.0)
    )

    return json.dumps(
        {
            "category": category,
            "discount_pct": discount_pct,
            "net_margin_pct": round(net_margin_pct, 2),
            "min_allowed_margin_pct": min_margin,
            "is_margin_valid": net_margin_pct >= min_margin,
            "expected_incremental_orders": incremental_orders,
            "expected_incremental_profit_rub": round(incremental_profit, 2),
        },
        ensure_ascii=False,
    )


def launch_ab_campaign(
    campaign_name: str,
    category: str,
    discount_pct: float,
    min_recency_days: int,
    min_uplift: float,
    control_share: float,
    offer_text: str,
) -> str:
    """Запускает кампанию в CRM с детерминированным A/B-сплитом и жёстким guardrail на маржу."""
    # 1. Hard Guardrail: не даём LLM запустить убыточную акцию в обход расчёта
    markup = CATALOG_ECONOMICS[category]["markup_pct"] / 100.0
    min_margin = CATALOG_ECONOMICS[category]["min_allowed_margin_pct"]
    cogs_ratio = 1.0 / (1.0 + markup)
    eff_price = 1.0 - (discount_pct / 100.0)
    net_margin_pct = ((eff_price - cogs_ratio) / eff_price) * 100.0

    if net_margin_pct < min_margin:
        return json.dumps(
            {
                "status": "REJECTED_BY_GUARDRAIL",
                "reason": f"Маржа {net_margin_pct:.1f}% ниже минимально допустимой ({min_margin}%). Уменьшите скидку.",
            },
            ensure_ascii=False,
        )

    # 2. Детерминированное A/B-сплитование по хэшу (client_id + salt)
    seg = SCORED_CLIENTS[
        (SCORED_CLIENTS["recency_days"] >= min_recency_days)
        & (SCORED_CLIENTS["uplift"] >= min_uplift)
    ].copy()

    def assign_group(cid: str) -> str:
        h = int(hashlib.sha256(f"{campaign_name}:{cid}".encode()).hexdigest(), 16) % 100
        return "control" if h < (control_share * 100) else "treatment"

    seg["ab_group"] = seg["client_id"].apply(assign_group)
    counts = seg["ab_group"].value_counts().to_dict()

    return json.dumps(
        {
            "status": "LAUNCHED",
            "campaign_name": campaign_name,
            "ab_split": counts,
            "offer_preview": offer_text,
        },
        ensure_ascii=False,
    )
