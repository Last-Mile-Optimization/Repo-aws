from __future__ import annotations

import io
import json
import hashlib
from uuid import uuid4
import pickle
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from xgboost import XGBClassifier
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import Response

from .analytics import MAIN_MODEL_ID, analyze
from .report_schema import ReportRequest
from .updated_pipeline import normalize_source, transform_updated_dataframe, calendar_reference
from pydantic import BaseModel

from .feature_pipeline import (
    InputValidationError,
    RAW_COLUMNS,
    validate_raw_dataframe,
)

BASE_DIR = Path(__file__).resolve().parent
app = FastAPI(title="API Previsão de Atrasos - TCC")
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])

@app.middleware("http")
async def prevent_stale_analysis(request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.endswith((".html", ".js", ".css")) or request.url.path in {"/predict", "/predict-batch", "/health"}:
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Predict-Delivery-Version"] = "20261210-modelos-treinados"
    return response


# Identificadores estáveis; os nomes são apenas para apresentação.
MODEL_SPECS = [
    ("decision_tree", "Árvore de Decisão", "arvore_decisao_lastmile_model_v1.pkl", "classification"),
    ("xgboost", "XGBoost", "xgboost_lastmile_model_v4_smotenc.ubj", "classification"),
    ("mlp", "MLP (Rede Neural)", "modelo_mlp_final_relu_sgd.pkl", "classification"),
    ("random_forest", "Random Forest", "random_forest_lastmile_model.pkl", "classification"),
]


def _load_models() -> dict[str, dict[str, Any]]:
    loaded = {}
    for model_id, name, filename, task in MODEL_SPECS:
        entry = {"id": model_id, "name": name, "task": task, "error": None, "file_name": filename}
        try:
            # Somente artefatos confiáveis, distribuídos com o projeto.
            with (BASE_DIR / filename).open("rb") as file:
                artifact_bytes = file.read()
            entry.update(sha256=hashlib.sha256(artifact_bytes).hexdigest(), size_bytes=len(artifact_bytes))
            if model_id == "xgboost":
                model = XGBClassifier()
                model.load_model(bytearray(artifact_bytes))
                artifact = json.loads(model.get_booster().attr("delivery_contract"))
                source = (BASE_DIR / filename).with_suffix(".pkl")
                if hashlib.sha256(source.read_bytes()).hexdigest() != artifact["source_sha256"]:
                    raise ValueError("PKL atualizado. Execute python scripts/export_xgboost.py e reinicie a API.")
            else:
                artifact = pickle.loads(artifact_bytes)
                model = artifact.get("modelo", artifact.get("model"))
            names = artifact.get("feature_names", artifact.get("feature_columns", artifact.get("features")))
            if model is None or not names or "scaler" not in artifact:
                raise ValueError("Artefato sem modelo, colunas de entrada ou scaler.")
            trained_names = getattr(model, "feature_names_in_", names)
            if list(trained_names) != list(names):
                raise ValueError("Ordem das colunas diferente da usada no treino.")
            if task == "classification":
                threshold = float(artifact.get("limiar", artifact.get("threshold", float("nan"))))
                if not np.isfinite(threshold) or not 0 <= threshold <= 1:
                    raise ValueError("Limiar de classificação inválido.")
                if not hasattr(model, "predict_proba") or 1 not in model.classes_:
                    raise ValueError("Classificador sem probabilidade da classe de atraso (1).")
                entry["threshold"] = threshold
            entry.update(artifact=artifact, model=model, type=type(model).__name__)
        except Exception as exc:
            # Uma falha de um comparador não derruba o modelo principal.
            entry["error"] = f"{filename}: {exc}"
        loaded[model_id] = entry
    return loaded


MODELS = _load_models()


def _require_model() -> None:
    if MODELS[MAIN_MODEL_ID]["error"]:
        raise HTTPException(status_code=503, detail=f"Modelo principal indisponível: {MODELS[MAIN_MODEL_ID]['error']}")


def _unavailable_models() -> list[dict[str, Any]]:
    return [{"id": item["id"], "name": item["name"], "detail": item["error"]}
            for item in MODELS.values() if item["error"]]


def _risk_level(probability: float, threshold: float) -> str:
    if probability < threshold:
        return "Baixo"
    if probability < 0.30:
        return "Atenção"
    if probability < 0.61:
        return "Moderado"
    if probability < 0.81:
        return "Alto"
    return "Muito alto"


class DadosEntrega(BaseModel):
    """Dados disponíveis no momento da coleta pela transportadora."""

    purchase_date: str
    purchase_time: str
    carrier_datetime: str
    estimated_delivery_datetime: str
    price: float
    freight_value: float
    product_weight_g: float
    height_cm: float | None = None
    width_cm: float | None = None
    length_cm: float | None = None
    volume_cm3: float | None = None
    distance_km: float
    same_city: int
    customer_city: str
    seller_city: str
    category_name: str


FEATURE_LABELS = {
    "holiday_at_carrier": "Feriado na coleta",
    "days_since_last_holiday": "Dias desde o último feriado",
    "days_until_next_holiday": "Dias até o próximo feriado",
    "ecommerce_event_at_carrier": "Evento de e-commerce na coleta",
    "days_since_last_ecommerce_event": "Dias desde o último evento de e-commerce",
    "days_until_next_ecommerce_event": "Dias até o próximo evento de e-commerce",
    "is_ecommerce_event_in_7_days": "Evento de e-commerce nos próximos 7 dias",
    "is_ecommerce_event_in_14_days": "Evento de e-commerce nos próximos 14 dias",
    "had_ecommerce_event_7_days_ago": "Evento de e-commerce nos últimos 7 dias",
    "had_ecommerce_event_14_days_ago": "Evento de e-commerce nos últimos 14 dias",
    "purchase_hour": "Horário da compra",
    "purchase_day_of_week": "Dia da semana da compra",
    "price": "Valor do produto",
    "freight_value": "Valor do frete",
    "product_weight_g": "Peso do produto",
    "volume_cm3": "Volume do produto",
    "distance_km": "Distância da entrega",
    "same_city": "Mesma cidade",
    "prazo_transportadora_dias": "Prazo restante da transportadora",
    "carrier_month": "Mês da coleta",
    "purchase_month": "Mês da compra",
    "carrier_available_days": "Prazo por data da transportadora",
    "delivery_time_per_km": "Prazo por quilômetro (base)",
    "freight_per_kg": "Frete por quilograma (base)",
    "product_density": "Densidade do produto (base)",
    "prazo_por_km": "Prazo por quilômetro",
    "frete_por_kg": "Frete por quilograma",
    "densidade_produto": "Densidade do produto",
    "customer_city_encoded": "Histórico da cidade do cliente",
    "seller_city_encoded": "Histórico da cidade do vendedor",
    "category_name_encoded": "Histórico da categoria",
}


def _format_factors(names, contributions, *, global_only=False):
    impacts = sorted(((name, float(value)) for name, value in zip(names, contributions) if abs(float(value)) > 1e-12),
                     key=lambda item: abs(item[1]), reverse=True)[:5]
    largest = max((abs(value) for _, value in impacts), default=0)
    if not largest:
        return []
    result = []
    for name, value in impacts:
        direction = "Importância global" if global_only else (
            ("Aumenta o risco" if value > 0 else "Reduz o risco")
        )
        item = {"name": FEATURE_LABELS.get(name, name), "impact": round(abs(value) / largest * 100),
                "direction": direction}
        result.append(item)
    return result


def _positive_probability(entry, features):
    class_position = list(entry["model"].classes_).index(1)
    model = entry["model"]
    inputs = features if hasattr(model, "feature_names_in_") else features.to_numpy()
    return model.predict_proba(inputs)[:, class_position].astype(float)


def _tree_contributions(entry, row):
    """Variação da probabilidade ao percorrer os nós; média entre árvores no RF."""
    model = entry["model"]
    trees = model.estimators_ if entry["id"] == "random_forest" else [model]
    values = row.iloc[0].to_numpy(dtype=np.float32)
    contributions = np.zeros(len(values))
    for estimator in trees:
        tree = estimator.tree_
        # As árvores do RF usam classes codificadas na mesma ordem do ensemble.
        pos = list(model.classes_).index(1)
        def node_probability(node):
            counts = tree.value[node][0]
            return counts[pos] / counts.sum()
        node = 0
        while tree.children_left[node] != tree.children_right[node]:
            feature = tree.feature[node]
            child = tree.children_left[node] if values[feature] <= tree.threshold[node] else tree.children_right[node]
            contributions[feature] += node_probability(child) - node_probability(node)
            node = child
    return contributions / len(trees)


def _factor_group(entry, row, prediction):
    names = list(row.columns)
    model = entry["model"]
    try:
        if entry["id"] == "xgboost":
            import xgboost as xgb
            contributions = model.get_booster().predict(xgb.DMatrix(row), pred_contribs=True)[0][:-1]
            method = "Contribuições locais nativas do XGBoost (escala de log-odds)."
        elif entry["id"] in ("random_forest", "decision_tree"):
            contributions = _tree_contributions(entry, row)
            method = "Variação local da probabilidade ao percorrer os nós das árvores."
        else:
            variants = pd.concat([row] * len(names), ignore_index=True)
            for position, name in enumerate(names):
                variants.loc[position, name] = 0.0
            contributions = prediction - _positive_probability(entry, variants)
            method = "Sensibilidade local: cada variável é comparada à média de treino."
        factors = _format_factors(names, contributions)
    except Exception:
        if hasattr(model, "feature_importances_"):
            factors = _format_factors(names, model.feature_importances_, global_only=True)
            method = "Importância global; a direção do efeito para este pedido não está disponível."
        else:
            factors, method = [], "Fatores indisponíveis para este pedido."
    return {"id": entry["id"], "name": entry["name"], "method": method, "factors": factors}


def _batch_factor_groups(entry, features, predictions):
    """Mesmos fatores locais, calculados em blocos para lotes grandes."""
    names = list(features.columns)
    model = entry['model']
    count = len(features)
    try:
        if entry['id'] == 'xgboost':
            import xgboost as xgb
            contributions = model.get_booster().predict(xgb.DMatrix(features), pred_contribs=True)[:,:-1]
            method = 'Contribuições locais nativas do XGBoost (escala de log-odds).'
        elif entry['id'] in {'random_forest','decision_tree'}:
            trees = model.estimators_ if entry['id']=='random_forest' else [model]
            contributions = np.zeros((count,len(names)))
            matrix = np.asarray(features,dtype=np.float32,order='C')
            pos = list(model.classes_).index(1)
            for estimator in trees:
                tree = estimator.tree_
                node_values = tree.value[:,0,:]
                probs = node_values[:,pos]/node_values.sum(axis=1)
                paths = np.zeros((tree.node_count,len(names)))
                stack = [0]
                while stack:
                    node = stack.pop()
                    if tree.children_left[node] == tree.children_right[node]:continue
                    feature = tree.feature[node]
                    for child in (tree.children_left[node],tree.children_right[node]):
                        paths[child] = paths[node]
                        paths[child,feature] += probs[child]-probs[node]
                        stack.append(child)
                contributions += paths[tree.apply(matrix)]
            contributions /= len(trees)
            method = 'Variação local da probabilidade ao percorrer os nós das árvores.'
        else:
            contributions = np.empty((count,len(names)))
            for position,name in enumerate(names):
                variants=features.copy();variants[name]=0.0
                contributions[:,position] = predictions-_positive_probability(entry,variants)
            method='Sensibilidade local: cada variável é comparada à média de treino.'
        groups=[]
        for values in contributions:
            factors=_format_factors(names,values)
            groups.append({'id':entry['id'],'name':entry['name'],'method':method,'factors':factors})
        return groups
    except Exception:
        return [_factor_group(entry,features.iloc[[i]],float(predictions[i])) for i in range(count)]


def _to_json_value(value):
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def _prepare_features(raw_df, entry):
    return transform_updated_dataframe(raw_df, entry["artifact"], entry["id"])


def _predict_raw_dataframe(raw_df):
    _require_model()
    try:
        clean = validate_raw_dataframe(normalize_source(raw_df)).drop(columns=["purchase_datetime"])
        inputs, predictions, details = {}, {}, {}
        for key, entry in MODELS.items():
            if entry["error"]:
                continue
            _, features = _prepare_features(raw_df, entry)
            inputs[key] = features
            values = _positive_probability(entry, features)
            if not np.isfinite(values).all():
                raise HTTPException(status_code=503, detail=f"{entry['name']} retornou previsão não finita.")
            if entry['task'] == 'classification' and ((values < 0).any() or (values > 1).any()):
                raise HTTPException(status_code=503, detail=f"{entry['name']} retornou probabilidade fora do intervalo de 0 a 1.")
            predictions[key] = values
        if len(clean) > 1:
            for key,entry in MODELS.items():
                if key in predictions and entry['task']=='classification':
                    details.setdefault(key,{})['factors']=_batch_factor_groups(entry,inputs[key],predictions[key])
        return clean, inputs, predictions, details
    except InputValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _build_result(clean, inputs, predictions, position=0, actual=None, batch=False, details=None):
    main = MODELS[MAIN_MODEL_ID]
    probability = float(predictions[MAIN_MODEL_ID][position])
    delayed = probability >= main["threshold"]
    models, groups = [], []
    details = details or {}
    for key, values in predictions.items():
        entry = MODELS[key]
        value = float(values[position])
        group = details[key]['factors'][position] if 'factors' in details.get(key,{}) else _factor_group(entry, inputs[key].iloc[[position]], value)
        if entry["task"] == "classification":
            models.append({"id": key, "name": entry["name"], "task": entry["task"],
                           "probability": value, "prediction": int(value >= entry["threshold"]),
                           "decision_threshold": entry["threshold"]})
            groups.append(group)
    result = {
        "previsao_atraso": delayed, "prediction": int(delayed),
        "probabilidade": probability, "probability": probability,
        "risk_level": _risk_level(probability, main["threshold"]),
        "decision_threshold": main["threshold"], "main_model": main["name"], "main_model_id": MAIN_MODEL_ID,
        "models": models,
        "factors": next(g["factors"] for g in groups if g["id"] == MAIN_MODEL_ID), "factors_by_model": groups,
        "factors_available": any(group["factors"] for group in groups),
        "factors_message": "Os fatores são exibidos separadamente para cada modelo.",
        "unavailable_models": _unavailable_models(),
        "input": {key: _to_json_value(value) for key, value in clean.iloc[position].items()},
    }
    if batch:
        result["pedido_id"] = position + 1
    if actual is not None:
        result["resultado_real"] = actual
    return result


def _actual_labels(raw_df):
    labels = []
    values = raw_df.get("target_real_atraso", [None] * len(raw_df))
    if 'delivered_on_time' in raw_df:
        observed = pd.to_numeric(raw_df['delivered_on_time'], errors='coerce')
        invalid = raw_df['delivered_on_time'].notna() & ~observed.isin([0,1])
        if invalid.any():
            raise HTTPException(status_code=400, detail="'delivered_on_time' deve ser 0 ou 1 (1 = no prazo).")
        inverted = 1-observed
        if 'target_real_atraso' in raw_df:
            explicit = pd.to_numeric(raw_df['target_real_atraso'], errors='coerce')
            if (explicit.notna() & inverted.notna() & (explicit!=inverted)).any():
                raise HTTPException(status_code=400, detail='Os resultados reais de prazo e atraso são contraditórios.')
            values = raw_df['target_real_atraso'].where(raw_df['target_real_atraso'].notna(), inverted)
        else:
            values = inverted
    for position, raw in enumerate(values):
        if pd.isna(raw):
            labels.append(None)
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            value = float("nan")
        if value not in (0.0, 1.0):
            raise HTTPException(status_code=400, detail=f"Linha {position + 2}: 'target_real_atraso' deve ser 0 ou 1.")
        labels.append(int(value))
    return labels


@app.get("/health")
def health_check():
    errors = _unavailable_models()
    return {
        "status": "error" if MODELS[MAIN_MODEL_ID]["error"] else "partial" if errors else "ok",
        "model_loaded": MODELS[MAIN_MODEL_ID]["error"] is None,
        "inference_moment": "carrier_collection", "model_name": MODELS[MAIN_MODEL_ID]["name"], "model_type": "DecisionTreeClassifier",
        "models": [{"id": item["id"], "name": item["name"], "task": item["task"],
                    "type": item.get("type"), "threshold": item.get("threshold"),
                    "loaded": item["error"] is None, "detail": item["error"]} for item in MODELS.values()],
        "batch_contract_version": 1, "raw_columns": RAW_COLUMNS,
        "accepted_csv_formats": ["raw_orders", "prepared_table"],
        "historical_calendar": {"first_date": min(calendar_reference()["by_date"]), "last_date": max(calendar_reference()["by_date"]), "available_dates": sorted(calendar_reference()["by_date"]), "source": calendar_reference()["source_file"]}, "threshold": MODELS[MAIN_MODEL_ID].get("threshold"),
        "detail": errors or None,
    }


@app.post("/predict")
def prever_atraso_individual(dados: DadosEntrega):
    clean, inputs, predictions, details = _predict_raw_dataframe(pd.DataFrame([dados.model_dump(exclude_none=True)]))
    result = _build_result(clean, inputs, predictions, details=details)
    result.update(analysis_id=f"IND-{pd.Timestamp.now().strftime('%Y%m%d%H%M%S')}", demo_mode=False)
    return result


@app.post("/predict-batch")
async def prever_atraso_lote(file: UploadFile = File(...), expected_rows: int | None = Form(None), request_id: str | None = Form(None, max_length=128)):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="O arquivo deve ser um CSV.")
    content = await file.read()
    try:
        raw_df = pd.read_csv(io.StringIO(content.decode("utf-8-sig")))
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="O CSV deve estar codificado em UTF-8.") from exc
    except pd.errors.EmptyDataError as exc:
        raise HTTPException(status_code=400, detail="O CSV está vazio.") from exc
    except pd.errors.ParserError as exc:
        raise HTTPException(status_code=400, detail=f"CSV inválido: {exc}") from exc
    row_count = len(raw_df)
    if expected_rows is not None and (expected_rows < 1 or expected_rows != row_count):
        raise HTTPException(status_code=400, detail=f"O navegador informou {expected_rows} pedidos, mas o arquivo recebido contém {row_count}. Envie o CSV novamente; nenhum pedido foi analisado.")
    labels = _actual_labels(raw_df)
    clean, inputs, predictions, details = _predict_raw_dataframe(raw_df)
    results = [_build_result(clean, inputs, predictions, i, labels[i], batch=True, details=details) for i in range(len(clean))]
    if len(results) != row_count:
        raise HTTPException(status_code=500, detail="A quantidade de resultados difere da quantidade de pedidos recebidos. A análise foi descartada.")
    delayed_count = sum(result["prediction"] for result in results)
    return {
        "analysis_id": f"LOTE-{pd.Timestamp.now().strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:8]}",
        "input_receipt": {"schema_version": 1, "mode": "api", "request_id": request_id or uuid4().hex,
                          "file_name": file.filename, "size_bytes": len(content), "rows": row_count,
                          "sha256": hashlib.sha256(content).hexdigest()},
        "total": len(results), "delayed_count": delayed_count,
        "on_time_count": len(results) - delayed_count,
        "main_model_id": MAIN_MODEL_ID, "main_model": MODELS[MAIN_MODEL_ID]["name"],
        "decision_threshold": MODELS[MAIN_MODEL_ID]["threshold"], "resultados": results,
        "analytics": analyze(results),
        "unavailable_models": _unavailable_models(), "demo_mode": False,
    }


@app.post("/reports/{format}")
def export_report(format: str, payload: ReportRequest):
    if format not in ("csv", "pdf"):
        raise HTTPException(status_code=400, detail="Formato disponível: csv ou pdf.")
    from .reports import build_csv, build_pdf
    data = payload.model_dump()
    analytics = analyze(data["resultados"])
    content = build_csv(data, analytics) if format == "csv" else build_pdf(data, analytics)
    mime = "text/csv; charset=utf-8" if format == "csv" else "application/pdf"
    return Response(content=content, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="predict-delivery-relatorio.{format}"',
        "Cache-Control": "no-store",
    })


# frontend é irmão de api na estrutura do repositório.
frontend_dir = BASE_DIR.parent / "frontend"
if frontend_dir.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
