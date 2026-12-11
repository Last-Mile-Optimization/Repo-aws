import hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from api import api
from api.feature_pipeline import RAW_COLUMNS
from api.reproducibility import model_manifest

ROOT=Path(__file__).resolve().parents[1]
CLIENT=TestClient(api.app)


def test_additional_evaluation_is_not_exposed():
    content=(ROOT/'tests/fixtures/amostra_teste_150_pedidos.csv').read_bytes()
    response=CLIENT.post('/predict-batch',files={'file':('pedidos.csv',content,'text/csv')})
    assert response.status_code==200
    batch=response.json()
    assert 'scientific_evaluation' not in batch
    assert CLIENT.post('/reports/metrics',json=batch).status_code==400
    assert CLIENT.get('/js/evaluation.js').status_code==404
    page=CLIENT.get('/resultado-lote.html').text
    assert 'scientificEvaluation' not in page and 'evaluationCurve' not in page
    assert 'comparisonTable' in page and 'batchScatter' not in page and 'tab-maps' not in page

def test_manifest_identifies_the_loaded_bytes_and_runtime():
    manifest=model_manifest(api.MODELS)
    assert len(manifest['models'])==4
    for item in manifest['models']:
        assert item['loaded']
        content=(ROOT/'api'/item['artifact']['file_name']).read_bytes()
        assert hashlib.sha256(content).hexdigest()==item['artifact']['sha256']
        assert len(content)==item['artifact']['size_bytes']
        assert item['feature_count']==len(item['feature_names'])
    assert manifest['runtime']['scikit-learn']=='1.8.0'


@pytest.mark.parametrize('bad',[float('nan'),1.01,-.01])
def test_api_refuses_invalid_model_probabilities(monkeypatch,bad):
    original=api._positive_probability
    def patched(entry,features):
        return np.full(len(features),bad) if entry['id']=='random_forest' else original(entry,features)
    monkeypatch.setattr(api,'_positive_probability',patched)
    raw=pd.read_csv(ROOT/'tests/fixtures/amostra_teste_150_pedidos.csv')[RAW_COLUMNS].iloc[0].to_dict()
    response=CLIENT.post('/predict',json=raw)
    assert response.status_code==503
    assert 'Random Forest' in response.json()['detail']


def test_inference_does_not_fit_any_estimator_or_transformer(monkeypatch):
    def forbidden(*args,**kwargs):
        raise AssertionError('A inferência não pode reajustar modelos ou transformações.')
    classes=set()
    for entry in api.MODELS.values():
        classes.add(type(entry['model']))
        for key in ['scaler']:
            obj=entry['artifact'].get(key)
            if obj is not None:classes.add(type(obj))
    for cls in classes:
        for method in ['fit','fit_transform','fit_predict','partial_fit']:
            if hasattr(cls,method):monkeypatch.setattr(cls,method,forbidden)
    raw=pd.read_csv(ROOT/'tests/fixtures/amostra_teste_150_pedidos.csv')[RAW_COLUMNS].iloc[0].to_dict()
    response=CLIENT.post('/predict',json=raw)
    assert response.status_code==200,response.text
