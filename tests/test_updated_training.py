"""Referência independente: fórmulas extraídas dos quatro notebooks enviados."""
from pathlib import Path
import pickle
import warnings
import xgboost
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from api import api
from api.updated_pipeline import normalize_source, calendar_reference

ROOT=Path(__file__).resolve().parents[1]
CLIENT=TestClient(api.app)

@pytest.fixture(scope='module')
def table():
    return pd.read_csv(ROOT/'tests/fixtures/amostra_tabela_100_pedidos.csv')


def notebook_inputs(df,entry):
    # Mantém integralmente as colunas originais lidas no CSV pelos notebooks.
    frame=df.copy()
    estimated=pd.to_datetime(frame.order_estimated_delivery_date,utc=True)
    carrier=pd.to_datetime(frame.order_delivered_carrier_date,utc=True)
    if entry['id'] == 'mlp':
        frame['carrier_month']=carrier.dt.month
        frame['prazo_transportadora_dias']=(estimated-carrier).dt.days
        frame['prazo_por_km']=frame.prazo_transportadora_dias/(frame.distance_km+1)
        frame['frete_por_kg']=frame.freight_value/(frame.product_weight_g/1000+.1)
        frame['densidade_produto']=frame.product_weight_g/(frame.volume_cm3+1)
    names=entry['artifact'].get('feature_names',entry['artifact'].get('features'))
    frame=frame[names]
    if entry['artifact'].get('scaler') is not None:
        frame=pd.DataFrame(entry['artifact']['scaler'].transform(frame),columns=names,index=frame.index)
    return frame


def upload(frame):
    return CLIENT.post('/predict-batch',files={'file':('tabela.csv',frame.to_csv(index=False).encode())})


def test_four_models_match_notebook_features_and_native_predictions(table):
    response=upload(table);assert response.status_code==200,response.text
    results=response.json()['resultados']
    for key in ['xgboost','random_forest','decision_tree','mlp']:
        entry=api.MODELS[key];expected=notebook_inputs(table,entry)
        _,actual=api._prepare_features(table,entry)
        np.testing.assert_array_equal(actual.columns,expected.columns)
        np.testing.assert_allclose(actual,expected,atol=0,rtol=0)
        prob=entry['model'].predict_proba(expected.to_numpy() if key == 'mlp' else expected)[:,list(entry['model'].classes_).index(1)]
        emitted=[next(m for m in r['models'] if m['id']==key)['probability'] for r in results]
        np.testing.assert_allclose(emitted,prob,atol=1e-12)
    assert [r['resultado_real'] for r in results]==(1-table.delivered_on_time).tolist()
    assert len(results)==response.json()['total']==100


def test_xgboost_export_matches_training_pickle(table):
    artifact = pickle.loads((ROOT / 'api/xgboost_lastmile_model_v4_smotenc.pkl').read_bytes())
    original = artifact['modelo']
    active = api.MODELS['xgboost']
    features = table[artifact['feature_names']]
    assert active['threshold'] == artifact['limiar']
    np.testing.assert_array_equal(active['model'].predict_proba(features), original.predict_proba(features))
    matrix = xgboost.DMatrix(features)
    np.testing.assert_array_equal(active['model'].get_booster().predict(matrix, pred_contribs=True),
                                  original.get_booster().predict(matrix, pred_contribs=True))


def test_mlp_named_input_warning_absent_in_predictions_and_explanations(table):
    raw = normalize_source(table.iloc[:1])
    fields = [name for name in api.RAW_COLUMNS + ['volume_cm3'] if name in raw]
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter('always')
        single = CLIENT.post('/predict', json=raw[fields].iloc[0].to_dict())
        batch = upload(table.iloc[:3])
    assert single.status_code == batch.status_code == 200
    for row in [single.json(), *batch.json()['resultados']]:
        group = next(g for g in row['factors_by_model'] if g['id'] == 'mlp')
        assert group['factors']
    assert not any('X has feature names' in str(item.message) for item in seen)


def test_additional_interactions_are_not_aliases(table):
    for key in ['mlp']:
        entry=api.MODELS[key]
        _,values=api._prepare_features(table,{**entry,'artifact':{**entry['artifact'],'scaler':None}})
        assert values.shape[1]==27
        assert not np.allclose(values.delivery_time_per_km,values.prazo_por_km)
        assert not np.allclose(values.freight_per_kg,values.frete_por_kg)
        assert not np.allclose(values.product_density,values.densidade_produto)
    assert api.MODELS['xgboost']['threshold']==pytest.approx(.76)
    assert api.MODELS['random_forest']['threshold']==pytest.approx(.79)
    assert api.MODELS['decision_tree']['threshold']==pytest.approx(.35)
    assert api.MODELS['mlp']['threshold']==pytest.approx(.34)


def test_post_collection_fields_and_labels_never_change_features(table):
    altered=table.copy()
    for col in ['order_delivered_customer_date','review_score','delivery_time_days','interval_code_delivered_customer','delivered_on_time']:
        altered[col]=0
    for entry in api.MODELS.values():
        np.testing.assert_array_equal(api._prepare_features(table,entry)[1],api._prepare_features(altered,entry)[1])


def test_volume_input_has_no_fabricated_dimensions(table):
    one=normalize_source(table.iloc[:1]);columns=[c for c in api.RAW_COLUMNS+['volume_cm3'] if c in one]
    response=CLIENT.post('/predict',json=one[columns].iloc[0].to_dict())
    assert response.status_code==200,response.text
    data=response.json()
    assert data['input']['volume_cm3']==table.iloc[0].volume_cm3
    assert not any(c in data['input'] for c in ['height_cm','width_cm','length_cm'])


def test_calendar_is_historical_and_unknown_date_is_rejected(table):
    one=normalize_source(table.iloc[:1]);columns=[c for c in api.RAW_COLUMNS+['volume_cm3'] if c in one]
    raw=one[columns].copy();raw['carrier_datetime']='2026-11-23T10:00'
    response=upload(raw)
    assert response.status_code==400
    assert 'Calendário de treino indisponível' in response.json()['detail']
    # A prepared table explicitly supplies the original calendar and can use a new date.
    prepared=table.iloc[:1].copy();prepared['order_delivered_carrier_date']='2026-11-23T10:00:00Z'
    assert upload(prepared).status_code==200


@pytest.mark.parametrize('field,value',[('purchase_day_of_week',0),('holiday_at_carrier',2),('freight_per_kg',float('inf')),('volume_cm3',0)])
def test_invalid_prepared_input_is_rejected(table,field,value):
    bad=table.iloc[:1].copy();bad[field]=value
    assert upload(bad).status_code==400


def test_conflicting_observed_labels_are_rejected(table):
    bad=table.iloc[:1].copy();bad['target_real_atraso']=bad.delivered_on_time
    assert upload(bad).status_code==400


def test_block_factor_computation_matches_individual_methods(table):
    clean,inputs,predictions,details=api._predict_raw_dataframe(table.iloc[:12])
    for key in ['xgboost','random_forest','decision_tree','mlp']:
        entry=api.MODELS[key]
        groups=api._batch_factor_groups(entry,inputs[key],predictions[key])
        for i in range(len(clean)):
            native=api._factor_group(entry,inputs[key].iloc[[i]],float(predictions[key][i]))
            assert groups[i]['factors']==native['factors']


def test_export_accepts_a_lot_larger_than_the_previous_5000_limit():
    model={'id':'decision_tree','name':'Árvore de Decisão','probability':.1,'decision_threshold':.35,'prediction':0}
    payload={'analysis_id':'LOTE-GRANDE','resultados':[{'pedido_id':i+1,'models':[model]} for i in range(5001)]}
    response=CLIENT.post('/reports/csv',json=payload)
    assert response.status_code==200,response.text[:300]
    import csv,io
    rows=list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig')),delimiter=';'))
    assert len(rows)==5001
    assert rows[-1]['pedido_id']=='5001'
