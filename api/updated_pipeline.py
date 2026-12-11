"""Inferência dos quatro novos artefatos, conforme os notebooks fornecidos.

Calendário vem da tabela original, sem extrapolar feriados/eventos desconhecidos.
Os PKLs permanecem byte a byte como recebidos; nenhum fit é executado aqui.
"""
from functools import lru_cache
import json
from pathlib import Path
import numpy as np
import pandas as pd
from .feature_pipeline import InputValidationError, RAW_COLUMNS, validate_raw_dataframe

UPDATED_IDS = frozenset({'xgboost', 'random_forest', 'decision_tree', 'mlp'})
ENGLISH_RATIOS = ['carrier_available_days', 'delivery_time_per_km', 'freight_per_kg', 'product_density']
TABLE_DATES = ['order_purchase_timestamp', 'order_delivered_carrier_date', 'order_estimated_delivery_date']

@lru_cache(maxsize=1)
def calendar_reference():
    return json.loads((Path(__file__).parent/'calendar_reference.json').read_text())


def normalize_source(raw):
    """Adapta nomes e datas; preserva o volume sem fabricar três dimensões."""
    df = raw.copy()
    if 'purchase_date' in df:
        return df
    if not all(c in df for c in TABLE_DATES):
        return df  # validação existente explica as colunas ausentes
    parsed = {}
    for name in TABLE_DATES:
        parsed[name] = pd.to_datetime(df[name], errors='coerce', utc=True, format='mixed')
        if parsed[name].isna().any():
            raise InputValidationError(f"'{name}' contém data/hora ausente ou inválida.")
    df['purchase_date'] = parsed['order_purchase_timestamp'].dt.strftime('%Y-%m-%d')
    df['purchase_time'] = parsed['order_purchase_timestamp'].dt.strftime('%H:%M:%S.%f')
    df['carrier_datetime'] = parsed['order_delivered_carrier_date'].astype(str)
    df['estimated_delivery_datetime'] = parsed['order_estimated_delivery_date'].astype(str)
    return df


def numeric_columns(raw, names):
    missing = [c for c in names if c not in raw]
    if missing:
        raise InputValidationError('A tabela preparada não possui as colunas: '+', '.join(missing))
    values = raw[names].apply(pd.to_numeric, errors='coerce')
    if not np.isfinite(values.to_numpy(dtype=float)).all():
        raise InputValidationError('Entradas calculadas ausentes ou não finitas na tabela preparada.')
    return values


def transform_updated_dataframe(raw, artifact, model_id):
    source = normalize_source(raw)
    clean = validate_raw_dataframe(source)
    prepared_table = all(c in raw for c in TABLE_DATES)
    reference = calendar_reference()
    dates = clean['carrier_datetime'].dt.strftime('%Y-%m-%d')
    calendar_cols = reference['columns']
    if prepared_table:
        # Os notebooks leem essas colunas diretamente da base, sem reconstruí-las.
        features = numeric_columns(source, calendar_cols + ['purchase_hour', 'purchase_day_of_week', 'carrier_month'] + ENGLISH_RATIOS).copy()
    else:
        known = dates.isin(reference['by_date'])
        if not known.all():
            absent = ', '.join(dates[~known].unique()[:3])
            raise InputValidationError(f'Calendário de treino indisponível para a coleta em {absent}. Use uma data presente na referência histórica ou envie a tabela preparada, com os indicadores de feriados e eventos originais. O sistema não extrapola o calendário do treino.')
        features = pd.DataFrame([reference['by_date'][d] for d in dates], columns=calendar_cols, index=clean.index)
        features['purchase_hour'] = clean['purchase_datetime'].dt.hour
        # PySpark dayofweek: domingo=1, segunda=2, ..., sábado=7.
        features['purchase_day_of_week'] = (clean['purchase_datetime'].dt.day_of_week+1)%7+1
        features['carrier_month'] = clean['carrier_datetime'].dt.month
    for col in ['price', 'freight_value', 'product_weight_g', 'distance_km', 'same_city']:
        features[col] = clean[col]
    features['volume_cm3'] = clean['volume_cm3'] if 'volume_cm3' in clean else clean['height_cm']*clean['width_cm']*clean['length_cm']
    if not prepared_table:
        calendar_days = (clean['estimated_delivery_datetime'].dt.normalize()-clean['carrier_datetime'].dt.normalize()).dt.days
        features['carrier_available_days'] = calendar_days
        for col, numerator, denominator in [
            ('delivery_time_per_km', calendar_days, features['distance_km']),
            ('freight_per_kg', features['freight_value'], features['product_weight_g']/1000),
            ('product_density', features['product_weight_g'], features['volume_cm3'])]:
            if (denominator == 0).any():
                raise InputValidationError(f'Não é possível calcular {col}: denominador zero. Envie uma distância, peso e volume maiores que zero.')
            features[col] = (numerator/denominator).round(6)
    if not features['purchase_day_of_week'].isin(range(1,8)).all() or not features['purchase_hour'].isin(range(24)).all() or not features['carrier_month'].isin(range(1,13)).all():
        raise InputValidationError('Mês, hora ou dia da semana fora do contrato do treinamento (dia da semana: 1 a 7).')
    for col in calendar_cols:
        if col.startswith(('is_', 'had_')) or col.endswith('_at_carrier'):
            if not features[col].isin([0,1]).all():
                raise InputValidationError(f"'{col}' deve ser 0 ou 1.")
        elif (features[col] < 0).any():
            raise InputValidationError(f"'{col}' não pode ser negativo.")
    if model_id == 'mlp':
        estimated, carrier = clean['estimated_delivery_datetime'], clean['carrier_datetime']
        features['prazo_transportadora_dias'] = (estimated-carrier).dt.days
        features['prazo_por_km'] = features['prazo_transportadora_dias']/(features['distance_km']+1)
        features['frete_por_kg'] = features['freight_value']/(features['product_weight_g']/1000+.1)
        features['densidade_produto'] = features['product_weight_g']/(features['volume_cm3']+1)
    names = list(artifact.get('feature_names', artifact.get('features', [])))
    missing = [n for n in names if n not in features]
    if missing:
        raise RuntimeError('Variáveis do novo artefato não implementadas: '+', '.join(missing))
    features = features[names].copy()
    scaler = artifact.get('scaler')
    if scaler is not None:
        columns = list(getattr(scaler, 'feature_names_in_', names))
        transformed = scaler.transform(features[columns])
        for i,col in enumerate(columns): features[col] = transformed[:,i]
    if not np.isfinite(features.to_numpy(dtype=float)).all():
        raise InputValidationError('As entradas do modelo contêm valores não finitos.')
    return clean.drop(columns=['purchase_datetime']), features
