"""
Модуль для работы с моделью uplift modeling.
"""

import lightgbm as lgb
import numpy as np
import pandas as pd


class UpliftModel:
    """
    Класс для прогнозирования увеличения конверсии клиентов с использованием метода uplift modeling.

    Методы:
        __init__: Инициализирует модель LightGBM и список признаков.

        generate_mock_dwh: Генерирует симулированные данные для обучения модели.

        fit: Обучает модель на основе данных.

        predict_uplift: Предсказывает увеличение конверсии для новых данных.

    Пример использования:

    ```python
    model = UpliftModel()
    df = model.generate_mock_dwh(n_clients=1000)
    model.fit(df)
    uplift_results = model.predict_uplift(df)
    print(uplift_results.head())
    ```
    """

    def __init__(self):
        self.model = lgb.LGBMClassifier(
            n_estimators=100,
            learning_rate=0.05,
            max_depth=4,
            random_state=42,
            verbose=-1,
        )
        self.features = ["recency_days", "frequency", "avg_check", "gold_affinity"]

    def generate_mock_dwh(self, n_clients: int = 2000) -> pd.DataFrame:
        rng = np.random.default_rng(42)
        df = pd.DataFrame(
            {
                "client_id": [f"CL_{i:05d}" for i in range(n_clients)],
                "recency_days": rng.integers(5, 365, n_clients),
                "frequency": rng.integers(1, 15, n_clients),
                "avg_check": rng.uniform(5000, 80000, n_clients).round(2),
                "gold_affinity": rng.uniform(0, 1, n_clients).round(2),
                "treatment": rng.integers(
                    0, 2, n_clients
                ),  # 1 = давали промокод, 0 = контроль
            }
        )
        # Имитируем реальный отклик: спящие клиенты с высокой лояльностью лучше реагируют на скидку
        logit = (
            -1.5
            - 0.005 * df["recency_days"]
            + 0.1 * df["frequency"]
            + 0.8 * df["gold_affinity"]
            + df["treatment"] * (0.4 + 0.003 * df["recency_days"] * df["gold_affinity"])
        )
        prob = 1 / (1 + np.exp(-logit))
        df["converted"] = rng.binomial(1, prob)
        return df

    def fit(self, df: pd.DataFrame):
        X = df[self.features + ["treatment"]]
        y = df["converted"]
        self.model.fit(X, y)

    def predict_uplift(self, df: pd.DataFrame) -> pd.DataFrame:
        X_treat = df[self.features].copy()
        X_treat["treatment"] = 1
        X_ctrl = df[self.features].copy()
        X_ctrl["treatment"] = 0

        res = df.copy()
        res["p_buy_with_promo"] = self.model.predict_proba(X_treat)[:, 1]
        res["p_buy_no_promo"] = self.model.predict_proba(X_ctrl)[:, 1]
        res["uplift"] = (res["p_buy_with_promo"] - res["p_buy_no_promo"]).round(4)
        return res
