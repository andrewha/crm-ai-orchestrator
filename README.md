# CRM AI Orchestrator — Автономный ИИ-агент

Прототип (PoC) автономного ИИ-агента для оркестрации персонализированных CRM-кампаний в ювелирном ритейле. Проект объединяет классический ML (Uplift-моделирование на `LightGBM`), расчёт юнит-экономики с жёсткими защитными ограничениями (guardrails), детерминированное A/B-сплитование и статистическую оценку результатов в единый замкнутый цикл.

---

## Ключевые инженерные решения

1. Защита от каннибализации маржи (Uplift vs Propensity)
	В модуле `data_and_ml.py` реализован S-Learner на базе LightGBM, оценивающий чистый прирост вероятности покупки от воздействия: $\displaystyle  \text{Uplift} = P(Y=1 \mid T=1, X) - P(Y=1 \mid T=0, X)$. Скидка выдаётся только клиентам с положительным инкрементальным откликом, исключая сегмент тех, кто купил бы по полной цене.
2. Deterministic Guardrails поверх LLM
	LLM не имеет прямого доступа к запуску акций без проверки экономики. Функция `launch_ab_campaign` пересчитывает валовую маржу после скидки с учётом базовой наценки категории: 
    $\displaystyle \text{Net\ Margin}=\frac{(1-d)-\frac{1}{1+m}}{1-d}$, где $d$ — размер скидки, $m$ — наценка на себестоимость. Если маржа опускается ниже порога категории, харнесс отклоняет вызов и возвращает ошибку в контекст агента для автоматической корректировки условий.
3. Воспроизводимый A/B-сплит
	Разбиение на treatment и control выполняется через криптографическое хэширование с солью кампании (`sha256(campaign_name:client_id)`), что гарантирует детерминированность выборок и отсутствие пересечений при повторных запросах.
4. Оценка эффекта по чистой марже на клиента (AMPU)
	В модуле `evaluation.py` вместо сравнения только конверсии (CR) применяется двухвыборочный t-тест Уэлча (equal_var=False) по реализованной марже на пользователя (Average Margin Per User) с расчётом 95% доверительного интервала. Это исключает ситуации, когда акция статистически значимо растит конверсию, но сжигает прибыль.

---

## Архитектура и цикл работы агента

Вместо слепой раздачи массовых скидок агент работает как детерминированный харнесс (Agent Loop) вокруг LLM, последовательно валидируя каждый шаг через бизнес-правила и статистику:

```mermaid
flowchart TD
    Goal(["Цель маркетолога"]) --> Agent["LLM Agent Harness"]
    Agent -->|1. query_uplift_segment| ML["(DWH + LightGBM S-Learner)"]
    ML -->|Сегмент с высоким uplift| Agent
    Agent -->|2. simulate_campaign_economics| Econ["Расчёт маржи и COGS"]
    Econ -->|Прогноз инкрементальной прибыли| Agent
    Agent -->|3. launch_ab_campaign| Guard{"Guardrail: Маржа >= Порога?"}
    Guard -->|Нет: Ошибка и пересчёт| Agent
    Guard -->|Да: SHA-256 A/B Split| CRM["(Запуск кампании в CRM)"]
    CRM -->|4. evaluate_ab_campaign| Stats["Welch's t-test по AMPU"]
    Stats -->|p-value, 95% CI, рекомендация| Agent
    Agent --> Report("[Итоговый отчёт и корректировки]")
```
---

## Установка

```bash
git clone https://github.com/andrewha/crm-ai-orchestrator.git
cd crm-ai-orchestrator
python -m venv .venv
source .venv/bin/activate # для Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Должна быть установлена локальная модель `gpt-oss:20b` (Ollama):

```bash
ollama pull gpt-oss:20b
```

---

## Запуск агента

```bash
python agent.py
```

## Пример работы агента

<details>
<summary>Лог</summary>

```text
[Step 1] query_uplift_segment -> {'min_recency_days': 90, 'min_uplift': 0.15}
   Observation: {"segment_size": 485, "avg_check": 40185.41, "avg_uplift": 0.2392, "sample_client_ids": ["CL_00013", "CL_00014", "CL_00019", "CL_00021", "CL_00025"]}
[Step 2] simulate_campaign_economics -> {'avg_check': 40185.41, 'avg_uplift': 0.2392, 'category': 'gold_rings', 'discount_pct': 10, 'segment_size': 485}
   Observation: {"category": "gold_rings", "discount_pct": 10, "net_margin_pct": 49.49, "min_allowed_margin_pct": 25.0, "is_margin_valid": true, "expected_incremental_orders": 116, "expected_incremental_profit_rub": 2076489.73}
[Step 3] launch_ab_campaign -> {'campaign_name': 'GoldRingsReactivation90Day', 'category': 'gold_rings', 'control_share': 0.2, 'discount_pct': 10, 'min_recency_days': 90, 'min_uplift': 0.15, 'offer_text': 'Эксклюзивный подарок для вас!'}
   Observation: {"status": "LAUNCHED", "campaign_name": "GoldRingsReactivation90Day", "ab_split": {"treatment": 399, "control": 86}, "offer_preview": "Эксклюзивный подарок для вас!"}
[Step 4] evaluate_ab_campaign -> {'campaign_name': 'GoldRingsReactivation90Day', 'category': 'gold_rings', 'control_share': 0.2, 'discount_pct': 10, 'min_recency_days': 90, 'min_uplift': 0.15}
   Observation: {"campaign_name": "GoldRingsReactivation90Day", "sample_sizes": {"treatment": 399, "control": 86}, "conversion_rate": {"treatment_pct": 50.38, "control_pct": 23.26, "observed_uplift_pp": 27.12}, "margin_per_user_rub": {"treatment_ampu": 10624.96, "control_ampu": 4486.15, "incremental_ampu": 6138.81, "ci_95_rub": [3635.17, 8642.45]}, "statistics": {"t_statistic": 4.806, "p_value": 0.0, "alpha": 0.05, "is_statistically_significant": true}, "total_incremental_profit_rub": 2449384.04, "recommendation": "SCALE: Кампания статистически значимо увеличивает чистую маржу."}
```

</details>

## Disclaimer

Код и документация разработаны с применением модели генеративного ИИ Gemini (Google).
