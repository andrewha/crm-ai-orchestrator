---
title: Прототип (PoC) автономного ИИ-агента для оркестрации персонализированных CRM-кампаний в ювелирном ритейле
description: Прототип (PoC) автономного ИИ-агента для оркестрации персонализированных CRM-кампаний в ювелирном ритейле
date: 2026-12-23
author: Андрей Батыров <andrey_batyrov@hotmail.com>
tags: [Ювелирный ритейл]
marp: true
theme: default
paginate: true
header: "Прототип (PoC) автономного ИИ-агента для оркестрации персонализированных CRM-кампаний в ювелирном ритейле"
footer: "(C) Андрей Батыров, andrey_batyrov@hotmail.com, 23.12.2026"
---

<style>
section {
  font-size: 20px;
  align-content: start;
}
h1 {
  font-size: 30px;
}
h2 {
  font-size: 25px;
}
h3 {
  font-size: 23px;
}
code {
   font-size: 14px;
  }
</style>

<!-- _paginate: false -->
<!-- Slide1 -->
# Демонстрация работы автономного ИИ-агента для CRM-кампании

---

<!-- Slide2 -->
## Задание агенту

«Запусти реактивационную акцию на золотые кольца для спящих клиентов (>90 дней) с uplift ≥ 0.15».

---

<!-- Slide3 -->
## Работа агента

<code>[Step 1] query_uplift_segment -> {'min_recency_days': 90, 'min_uplift': 0.15}
   Observation: {"segment_size": 485, "avg_check": 40185.41, "avg_uplift": 0.2392, "sample_client_ids": ["CL_00013", "CL_00014", "CL_00019", "CL_00021", "CL_00025"]}
[Step 2] simulate_campaign_economics -> {'avg_check': 40185.41, 'avg_uplift': 0.2392, 'category': 'gold_rings', 'discount_pct': 10, 'segment_size': 485}
   Observation: {"category": "gold_rings", "discount_pct": 10, "net_margin_pct": 49.49, "min_allowed_margin_pct": 25.0, "is_margin_valid": true, "expected_incremental_orders": 116, "expected_incremental_profit_rub": 2076489.73}
[Step 3] launch_ab_campaign -> {'campaign_name': 'GoldRingsReactivation90Day', 'category': 'gold_rings', 'control_share': 0.2, 'discount_pct': 10, 'min_recency_days': 90, 'min_uplift': 0.15, 'offer_text': 'Эксклюзивный подарок для вас!'}
   Observation: {"status": "LAUNCHED", "campaign_name": "GoldRingsReactivation90Day", "ab_split": {"treatment": 399, "control": 86}, "offer_preview": "Эксклюзивный подарок для вас!"}
[Step 4] evaluate_ab_campaign -> {'campaign_name': 'GoldRingsReactivation90Day', 'category': 'gold_rings', 'control_share': 0.2, 'discount_pct': 10, 'min_recency_days': 90, 'min_uplift': 0.15}
   Observation: {"campaign_name": "GoldRingsReactivation90Day", "sample_sizes": {"treatment": 399, "control": 86}, "conversion_rate": {"treatment_pct": 50.38, "control_pct": 23.26, "observed_uplift_pp": 27.12}, "margin_per_user_rub": {"treatment_ampu": 10624.96, "control_ampu": 4486.15, "incremental_ampu": 6138.81, "ci_95_rub": [3635.17, 8642.45]}, "statistics": {"t_statistic": 4.806, "p_value": 0.0, "alpha": 0.05, "is_statistically_significant": true}, "total_incremental_profit_rub": 2449384.04, "recommendation": "SCALE: Кампания статистически значимо увеличивает чистую маржу."}</code>

---

<!-- Slide4 -->
## Параметры реактивационной акции

| Параметр               | Значение                        |
|------------------------|---------------------------------|
| **Название кампании**  | GoldRingsReactivation90Day      |
| **Категория**          | gold_rings                      |
| **Порог recency**      | > 90 дней                       |
| **Минимальный uplift** | ≥ 0.15                          |
| **Скидка**             | 10 %                            |
| **Контрольная группа** | 20 % (86 клиентов из 485)       |
| **Оффер**              | «Эксклюзивный подарок для вас!» |

---

<!-- Slide5 -->
## Этапы

1. **Выбор сегмента**
   ```json
   query_uplift_segment(min_recency_days=90, min_uplift=0.15)
   ```
   *Результат*: 485 клиентов (средний чек ≈ 40 185 RUB, средний uplift ≈ 24 %).
2. **Проверка юнит‑экономики**
   ```json
   simulate_campaign_economics(
     avg_check=40185.41,
     avg_uplift=0.2392,
     category="gold_rings",
     discount_pct=10,
     segment_size=485)
   ```
   *Результат*:
   - Маржа при скидке 10 % равна 49,5 %, что больше минимальной допустимой (25 %).
   - Ожидаемый прирост заказов ≈ 116 за весь сегмент.
   - Прибыль: ≈ 2 076 489 RUB.

---

<!-- Slide6 -->
## Этапы (продолж.)

3. **Запуск A/B‑теста**
   ```json
   launch_ab_campaign(
     campaign_name="GoldRingsReactivation90Day",
     category="gold_rings",
     control_share=0.20,
     discount_pct=10,
     min_recency_days=90,
     min_uplift=0.15,
     offer_text="Эксклюзивный подарок для вас!")
   ```
4. **Оценка результата**
   ```json
   evaluate_ab_campaign(
     campaign_name="GoldRingsReactivation90Day",
     category="gold_rings",
     control_share=0.20,
     discount_pct=10,
     min_recency_days=90,
     min_uplift=0.15)
   ```

---

<!-- Slide7 -->
## Этапы (продолж.)

*Ключевые выводы*:
- **Конверсия**: тестовая группа (treatment): 50,4 %; контрольная группа (control): 23,3 %.
- **Прирост конверсии (uplift)**: 27,1 п.п.
- **AMPU**: treatment ≈ 10 625 RUB, control ≈ 4 486 RUB, т.е. uplift ≈ 6 139 RUB.
- **Инкрементальная прибыль за сегмент** ≈ 2 449 384 RUB.
- **p‑значение** < 0,05, т.е. эффект статистически значим.

---

<!-- Slide8 -->
## Рекомендация

Кампания успешно увеличивает чистую маржу и приносит значительный прирост прибыли.
- Перейти к масштабированию на остальные 120 дней (или аналогичный сегмент).
- Продолжать использовать скидку 10 %. Если в будущих кампаниях понадобится дальнейшая оптимизация, можно сместить порог uplift до 0,20‑0,25 и/или протестировать более гибкую структуру скидки (2‑уровневую: 5 % + бонус).

Если появятся новые данные о разнице маржинальности по конкретным клиентам, можно будет откорректировать минимальный uplift или размер скидки в рамках будущих A/B‑тестов.
