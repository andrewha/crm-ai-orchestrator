"""
Модуль содержит функцию для автоматизации создания и оценки CRM-кампаний ювелирной сети.

Основные функции:
    run_crm_agent: Основная функция, которая управляет процессом создания и оценки CRM-кампаний.

Пример использования:

```python
from agent import run_crm_agent

task = "Запусти реактивационную акцию на золотые кольца (gold_rings) для спящих клиентов (>90 дней) с uplift >= 0.15."
result = run_crm_agent(task)
print(result)
```
"""

import json

from openai import OpenAI

from evaluation import simulate_and_evaluate_ab
from tools import launch_ab_campaign, query_uplift_segment, simulate_campaign_economics

# Для облачного использования OpenAI API
# client = OpenAI()

# Для локальной отладки используем Ollama API, который эмулирует OpenAI API.
client = OpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama",  # обязательный параметр для SDK, но Ollama его игнорирует
)

TOOLS_MAP = {
    "query_uplift_segment": query_uplift_segment,
    "simulate_campaign_economics": simulate_campaign_economics,
    "launch_ab_campaign": launch_ab_campaign,
    "evaluate_ab_campaign": simulate_and_evaluate_ab,
}

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "query_uplift_segment",
            "description": "Выбирает сегмент клиентов из DWH по давности покупки (дни) и минимальному uplift от LightGBM.",
            "parameters": {
                "type": "object",
                "properties": {
                    "min_recency_days": {"type": "integer"},
                    "min_uplift": {"type": "number"},
                },
                "required": ["min_recency_days", "min_uplift"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "simulate_campaign_economics",
            "description": "Рассчитывает чистую маржу и инкрементальную прибыль кампании.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": ["gold_rings", "silver_chains", "diamonds"],
                    },
                    "discount_pct": {"type": "number"},
                    "segment_size": {"type": "integer"},
                    "avg_check": {"type": "number"},
                    "avg_uplift": {"type": "number"},
                },
                "required": [
                    "category",
                    "discount_pct",
                    "segment_size",
                    "avg_check",
                    "avg_uplift",
                ],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "launch_ab_campaign",
            "description": "Запускает CRM-кампанию с A/B-тестом (treatment vs control).",
            "parameters": {
                "type": "object",
                "properties": {
                    "campaign_name": {"type": "string"},
                    "category": {
                        "type": "string",
                        "enum": ["gold_rings", "silver_chains", "diamonds"],
                    },
                    "discount_pct": {"type": "number"},
                    "min_recency_days": {"type": "integer"},
                    "min_uplift": {"type": "number"},
                    "control_share": {
                        "type": "number",
                        "description": "Доля контрольной группы, например 0.2",
                    },
                    "offer_text": {"type": "string"},
                },
                "required": [
                    "campaign_name",
                    "category",
                    "discount_pct",
                    "min_recency_days",
                    "min_uplift",
                    "control_share",
                    "offer_text",
                ],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "evaluate_ab_campaign",
            "description": "Оценивает итоги A/B-теста: считает p-value (t-тест Уэлча), доверительный интервал и инкрементальную чистую прибыль.",
            "parameters": {
                "type": "object",
                "properties": {
                    "campaign_name": {"type": "string"},
                    "category": {
                        "type": "string",
                        "enum": ["gold_rings", "silver_chains", "diamonds"],
                    },
                    "discount_pct": {"type": "number"},
                    "min_recency_days": {"type": "integer"},
                    "min_uplift": {"type": "number"},
                    "control_share": {"type": "number"},
                },
                "required": [
                    "campaign_name",
                    "category",
                    "discount_pct",
                    "min_recency_days",
                    "min_uplift",
                    "control_share",
                ],
            },
        },
    },
]


def run_crm_agent(goal: str, max_steps: int = 8) -> str:
    messages = [
        {
            "role": "system",
            "content": (
                "Ты автономный AI-архитектор CRM-кампаний ювелирной сети. "
                "Порядок работы: 1) Найди сегмент с высоким uplift через query_uplift_segment. "
                "2) Проверь юнит-экономику через simulate_campaign_economics. "
                "3) Подбери максимальную безопасную скидку (не нарушающую минимальную маржу) и запусти A/B-тест с контрольной группой 20%. "
                "4) После запуска кампании вызови evaluate_ab_campaign, проверь p-value по чистой марже (AMPU). Если эффект статистически незначим или маржа съедается скидкой — предложи корректировку порога uplift или размера скидки."
            ),
        },
        {"role": "user", "content": goal},
    ]

    for step in range(max_steps):
        resp = client.chat.completions.create(
            # model="gpt-4o-mini", # Облачная модель GPT-4o-mini, оптимизированная для задач с ограничением по времени и ресурсам.
            # model="qwen2.5-coder:7b", # Локальная модель Qwen2.5-coder:7b, оптимизированная для генерации кода и работы с инструментами.
            model="gpt-oss:20b",  # Локальная модель GPT-OSS:20b, оптимизированная для генерации кода и работы с инструментами.
            messages=messages,
            tools=TOOLS_SCHEMA,
        )
        msg = resp.choices[0].message
        messages.append(msg)

        if not msg.tool_calls:
            return msg.content

        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments)
            print(f"[Step {step + 1}] {tc.function.name} -> {args}")
            result = TOOLS_MAP[tc.function.name](**args)
            print(f"   Observation: {result}")
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

    return "Превышен лимит итераций."


if __name__ == "__main__":
    task = "Запусти реактивационную акцию на золотые кольца (gold_rings) для спящих клиентов (>90 дней) с uplift >= 0.15."
    print(task)
    print("\n=== ИТОГОВЫЙ ОТЧЁТ АГЕНТА ===\n", run_crm_agent(task))
