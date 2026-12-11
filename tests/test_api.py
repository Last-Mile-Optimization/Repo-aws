from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import api
from api.feature_pipeline import RAW_COLUMNS

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / 'tests' / 'fixtures' / 'amostra_teste_150_pedidos.csv'
CLIENT = TestClient(api.app)


@pytest.fixture(scope='module')
def raw():
    return pd.read_csv(CSV)


@pytest.fixture(scope='module')
def batch():
    response = CLIENT.post('/predict-batch', files={'file': ('pedidos.csv', CSV.read_bytes(), 'text/csv')})
    assert response.status_code == 200, response.text
    return response.json()


def upload(frame):
    return CLIENT.post('/predict-batch', files={'file': ('pedidos.csv', frame.to_csv(index=False).encode(), 'text/csv')})


def test_health_and_frontend():
    body = CLIENT.get('/health').json()
    assert body['status'] == 'ok'
    assert {m['id'] for m in body['models']} == {'decision_tree', 'xgboost', 'random_forest', 'mlp'}
    assert all(model['loaded'] for model in body['models'])
    assert body['threshold'] == pytest.approx(.35)
    assert CLIENT.get('/').status_code == 200
    assert CLIENT.get('/js/batch-chart.js').status_code == 404


def test_150_orders_and_units(batch):
    assert batch['total'] == len(batch['resultados']) == 150
    assert batch['delayed_count'] + batch['on_time_count'] == 150
    assert {'clustering', 'density'}.isdisjoint(batch['analytics'])
    for result in batch['resultados']:
        assert {'cluster', 'dbscan'}.isdisjoint(result)
        assert len(result['models']) == 4
        assert len(result['factors_by_model']) == 4
        assert result['unavailable_models'] == []
        for model in result['models']:
            assert 0 <= model['probability'] <= 1
            assert model['prediction'] == int(model['probability'] >= model['decision_threshold'])


def test_priority_and_top_level_predictions_follow_the_tree(batch):
    differences = []
    for row in batch['resultados']:
        models = {m['id']: m for m in row['models']}
        tree = models['decision_tree']
        assert row['main_model_id'] == tree['id']
        assert row['probability'] == tree['probability']
        assert row['decision_threshold'] == tree['decision_threshold']
        assert row['prediction'] == tree['prediction']
        assert row['factors'] == next(g['factors'] for g in row['factors_by_model'] if g['id'] == tree['id'])
        differences.append(tree['prediction'] != models['xgboost']['prediction'])
    assert any(differences)
    alerts = sum(row['prediction'] for row in batch['resultados'])
    assert alerts == batch['delayed_count'] == batch['analytics']['summary']['delayed_count']
    expected = sorted(range(batch['total']), key=lambda i: -batch['resultados'][i]['probability'])
    assert batch['analytics']['priority_order'] == expected


def test_predictions_match_each_original_artifact(raw, batch):
    # Usa os artefatos de treino diretamente: evita confundir scaler, ordem e limiares.
    for model_id, entry in api.MODELS.items():
        _, features = api._prepare_features(raw, entry)
        expected = entry['model'].predict_proba(features.to_numpy() if model_id == 'mlp' else features)[:, list(entry['model'].classes_).index(1)]
        actual = [next(m for m in r['models'] if m['id'] == model_id)['probability'] for r in batch['resultados']]
        np.testing.assert_allclose(actual, expected, rtol=1e-7)


def test_feature_contracts_and_scaling(raw):
    raw = raw.iloc[:1].copy()
    raw['purchase_date'] = '2018-06-30'
    raw['carrier_datetime'] = '2018-07-02T13:39'
    for key in ('xgboost', 'random_forest', 'decision_tree'):
        _, features = api._prepare_features(raw, api.MODELS[key])
        assert features.shape == (1, 23)
        assert features.iloc[0]['carrier_month'] == 7
        assert features.iloc[0]['price'] == raw.iloc[0]['price']  # Árvores sem padronização.
    _, mlp = api._prepare_features(raw, api.MODELS['mlp'])
    assert mlp.shape == (1, 27)
    assert 'carrier_available_days' in mlp.columns
    assert 'customer_city_encoded' not in mlp.columns


def test_individual_equals_batch(raw, batch):
    response = CLIENT.post('/predict', json=raw[RAW_COLUMNS].iloc[0].to_dict())
    assert response.status_code == 200
    item = response.json()
    assert_models_equal(item['models'], batch['resultados'][0]['models'])


def test_target_is_optional_and_never_used_as_feature(raw, batch):
    without_target = upload(raw.iloc[:1].drop(columns='target_real_atraso')).json()['resultados'][0]
    changed = raw.iloc[:1].copy()
    changed['target_real_atraso'] = 1 - changed['target_real_atraso']
    changed_result = upload(changed).json()['resultados'][0]
    assert 'resultado_real' not in without_target
    assert_models_equal(changed_result['models'], without_target['models'])
    assert_models_equal(without_target['models'], batch['resultados'][0]['models'])


@pytest.mark.parametrize('value', [.5, 1.5, -1, 2, 'texto', float('inf')])
def test_invalid_targets_rejected(raw, value):
    frame = raw.iloc[:1].copy()
    frame['target_real_atraso'] = value
    response = upload(frame)
    assert response.status_code == 400
    assert 'target_real_atraso' in response.json()['detail']


@pytest.mark.parametrize(('column', 'value'), [('price', float('inf')), ('distance_km', -1), ('same_city', 2), ('height_cm', 0), ('purchase_date', 'invalida')])
def test_invalid_inputs_rejected(raw, column, value):
    frame = raw.iloc[:1].copy()
    frame[column] = value
    assert upload(frame).status_code == 400


def test_malformed_csv():
    for name, data in [('vazio.csv', b''), ('pedidos.txt', b'texto'), ('pedidos.csv', b'price\n10'), ('pedidos.csv', b'\xff')]:
        assert CLIENT.post('/predict-batch', files={'file': (name, data)}).status_code == 400


def test_missing_comparator_does_not_break_main(raw, monkeypatch):
    monkeypatch.setitem(api.MODELS, 'random_forest', {'id': 'random_forest', 'name': 'Random Forest', 'task': 'classification', 'error': 'Modelo ausente'})
    assert CLIENT.get('/health').json()['status'] == 'partial'
    body = CLIENT.post('/predict', json=raw[RAW_COLUMNS].iloc[0].to_dict()).json()
    assert len(body['models']) == 3
    assert body['unavailable_models'][0]['id'] == 'random_forest'


def test_missing_main_returns_503(raw, monkeypatch):
    monkeypatch.setitem(api.MODELS, 'decision_tree', {'id': 'decision_tree', 'name': 'Árvore de Decisão', 'task': 'classification', 'error': 'Modelo ausente'})
    assert CLIENT.get('/health').json()['status'] == 'error'
    assert CLIENT.post('/predict', json=raw[RAW_COLUMNS].iloc[0].to_dict()).status_code == 503


def test_local_tree_factors_add_to_probability(raw):
    # A soma das variações no caminho deve reconstruir a previsão a partir da raiz.
    for key in ('decision_tree', 'random_forest'):
        entry = api.MODELS[key]
        _, features = api._prepare_features(raw.iloc[:1], entry)
        trees = entry['model'].estimators_ if key == 'random_forest' else [entry['model']]
        root_prob = np.mean([t.tree_.value[0][0][1] / t.tree_.value[0][0].sum() for t in trees])
        contribution = api._tree_contributions(entry, features)
        predicted = api._positive_probability(entry, features)[0]
        assert root_prob + contribution.sum() == pytest.approx(predicted)


def assert_models_equal(first, second):
    assert len(first) == len(second)
    for a, b in zip(first, second):
        assert a['probability'] == pytest.approx(b['probability'], abs=1e-12)
        assert {k: v for k, v in a.items() if k != 'probability'} == {k: v for k, v in b.items() if k != 'probability'}
