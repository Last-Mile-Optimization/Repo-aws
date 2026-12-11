"""Contrato limitado dos relatórios: recebe resultados e recalcula os indicadores."""
from typing import Literal
from .analytics import MAIN_MODEL_ID
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

class ModelResult(BaseModel):
    id: Literal['xgboost', 'mlp', 'random_forest', 'decision_tree']
    name: str = Field(max_length=100)
    probability: FiniteFloat = Field(ge=0, le=1)
    decision_threshold: FiniteFloat = Field(ge=0, le=1)
    prediction: Literal[0, 1] | None = None

    @model_validator(mode='after')
    def check_decision(self):
        if self.prediction is not None and self.prediction != int(self.probability >= self.decision_threshold):
            raise ValueError('Classificação diferente da probabilidade e do limiar informados.')
        return self

class OrderInput(BaseModel):
    customer_city: str = Field(default='', max_length=160)
    seller_city: str = Field(default='', max_length=160)
    category_name: str = Field(default='', max_length=160)
    distance_km: FiniteFloat | None = Field(default=None, ge=0)

class OrderResult(BaseModel):
    pedido_id: int = Field(ge=1)
    resultado_real: Literal[0, 1] | None = None
    models: list[ModelResult] = Field(min_length=1, max_length=4)
    input: OrderInput = Field(default_factory=OrderInput)

    @model_validator(mode='after')
    def unique_models(self):
        if len({model.id for model in self.models}) != len(self.models):
            raise ValueError('Modelos duplicados no pedido.')
        if not any(model.id == MAIN_MODEL_ID for model in self.models):
            raise ValueError('O resultado principal da Árvore de Decisão é obrigatório.')
        return self

class ReportRequest(BaseModel):
    model_config = ConfigDict(extra='ignore')
    analysis_id: str = Field(default='ANALISE', min_length=1, max_length=100)
    demo_mode: bool = False
    resultados: list[OrderResult] = Field(min_length=1, max_length=50000)

    @model_validator(mode='after')
    def unique_orders(self):
        if len({row.pedido_id for row in self.resultados}) != len(self.resultados):
            raise ValueError('Identificadores de pedidos duplicados.')
        return self
