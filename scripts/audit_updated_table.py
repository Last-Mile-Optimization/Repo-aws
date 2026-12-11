"""Compara a API com os artefatos em toda a tabela histórica, em lotes menores."""
import hashlib
import json
import pickle
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api import api


def reference_inputs(frame, entry):
    x = frame.copy()
    if entry['id'] == 'mlp':
        estimated = pd.to_datetime(x.order_estimated_delivery_date, utc=True)
        carrier = pd.to_datetime(x.order_delivered_carrier_date, utc=True)
        x['carrier_month'] = carrier.dt.month
        x['prazo_transportadora_dias'] = (estimated - carrier).dt.days
        x['prazo_por_km'] = x.prazo_transportadora_dias / (x.distance_km + 1)
        x['frete_por_kg'] = x.freight_value / (x.product_weight_g / 1000 + .1)
        x['densidade_produto'] = x.product_weight_g / (x.volume_cm3 + 1)
    artifact = entry['artifact']
    names = artifact['feature_names']
    x = x[names]
    if artifact['scaler'] is not None:
        x = pd.DataFrame(artifact['scaler'].transform(x), columns=names, index=x.index)
    return x


def run():
    start = time.monotonic()
    source = ROOT / 'data/table_orders_holidays_ecommerce_events.csv'
    checks = {}
    xgb_source = ROOT / 'api/xgboost_lastmile_model_v4_smotenc.pkl'
    original_xgb = pickle.loads(xgb_source.read_bytes())['modelo']
    rows = 0
    with TestClient(api.app) as client:
        for frame in pd.read_csv(source, chunksize=500):
            frame = frame.reset_index(drop=True)
            response = client.post('/predict-batch', files={'file': (source.name, frame.to_csv(index=False), 'text/csv')},
                                   data={'expected_rows': str(len(frame))})
            assert response.status_code == 200, response.text[:500]
            batch = response.json()
            results = batch['resultados']
            assert batch['total'] == len(results) == len(frame)
            assert [r['resultado_real'] for r in results] == (1 - frame.delivered_on_time).tolist()
            for key, entry in api.MODELS.items():
                if entry['task'] != 'classification':
                    continue
                x = reference_inputs(frame, entry)
                _, prepared = api._prepare_features(frame, entry)
                np.testing.assert_array_equal(prepared, x)
                reference_model = original_xgb if key == 'xgboost' else entry['model']
                native = reference_model.predict_proba(x.to_numpy() if key == 'mlp' else x)[:, list(entry['model'].classes_).index(1)]
                actual = [next(m['probability'] for m in r['models'] if m['id'] == key) for r in results]
                np.testing.assert_allclose(actual, native, atol=1e-12, rtol=0)
                if key == 'decision_tree':
                    np.testing.assert_allclose([r['probability'] for r in results], native, atol=1e-12, rtol=0)
                    decisions = native >= entry['threshold']
                    np.testing.assert_array_equal([r['prediction'] for r in results], decisions)
                    assert batch['delayed_count'] == decisions.sum()
                check = checks.setdefault(key, {
                    'id': key, 'features': x.shape[1], 'threshold': entry['threshold'],
                    'artifact_sha256': entry['sha256'], 'feature_max_absolute_error': 0.0,
                    'probability_max_absolute_error': 0.0,
                })
                error = float(np.abs(native - actual).max())
                check['probability_max_absolute_error'] = max(error, check['probability_max_absolute_error'])
            rows += len(frame)
    report = {'status': 'passed', 'source_rows': rows, 'batch_size': 500, 'main_model_id': 'decision_tree',
              'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'checks': list(checks.values()), 'elapsed_seconds': round(time.monotonic() - start, 2)}
    target = ROOT / 'docs/auditoria/novos_modelos_tabela_completa.json'
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{rows} pedidos conferidos. Relatório: {target}')


if __name__ == '__main__':
    run()
