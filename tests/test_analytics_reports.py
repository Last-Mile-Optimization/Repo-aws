import copy
import csv
import io
import json
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from api.api import app
from api.analytics import analyze

ROOT = Path(__file__).resolve().parents[1]
CLIENT = TestClient(app)


def fixture_batch():
    rows = []
    for i, (actual, tree, forest) in enumerate([(0, .1, .1), (1, .8, .8), (0, .7, .2), (1, .2, .9)], 1):
        models = [{'id': key, 'name': name, 'probability': value, 'decision_threshold': .5, 'prediction': int(value >= .5)}
                  for key, name, value in [('decision_tree', 'Árvore de Decisão', tree), ('random_forest', 'Random Forest', forest)]]
        rows.append({'pedido_id': i, 'resultado_real': actual, 'models': models,
                     'input': {'customer_city': 'São Paulo', 'seller_city': 'Osasco', 'category_name': 'Teste', 'distance_km': 20}})
    return {'analysis_id': 'ANALISE-TESTE', 'demo_mode': False, 'resultados': rows}


def test_confusion_metrics_and_ordering():
    data = analyze(fixture_batch()['resultados'])
    tree, forest = data['models']
    assert [tree[k] for k in ('tp', 'tn', 'fp', 'fn')] == [1, 1, 1, 1]
    assert all(tree[k] == .5 for k in ('precision', 'recall', 'f1', 'accuracy'))
    assert all(forest[k] == 1 for k in ('precision', 'recall', 'f1', 'accuracy'))
    assert data['priority_order'] == [1, 2, 3, 0]
    assert data['summary']['disagreement_count'] == 2
    assert data['pairs'][0]['agreement'] == .5
    assert data['orders'][2]['spread'] == pytest.approx(.5)


def test_no_labels_and_zero_denominators():
    rows = fixture_batch()['resultados']
    for row in rows:
        row.pop('resultado_real')
    data = analyze(rows)
    assert data['summary']['labeled_count'] == 0
    assert all(m[k] is None for m in data['models'] for k in ('precision', 'recall', 'f1', 'accuracy'))
    for row in rows:
        row['resultado_real'] = 0
        for model in row['models']:
            model['probability'] = 0
    data = analyze(rows)
    assert data['models'][0]['accuracy'] == 1
    assert data['models'][0]['recall'] is None
    assert data['models'][0]['precision'] is None
    assert data['models'][0]['f1'] is None


def test_partial_comparators_and_ties_never_use_real_class():
    rows = fixture_batch()['resultados']
    for row in rows:
        row['models'] = row['models'][:1]
        row['models'][0]['probability'] = .4
    data = analyze(rows)
    assert data['summary']['comparable_count'] == 0
    assert data['summary']['disagreement_count'] == 0
    assert data['priority_order'] == [0, 1, 2, 3]
    for row in rows:
        row['resultado_real'] = 1 - row['resultado_real']
    assert analyze(rows)['priority_order'] == data['priority_order']


def test_frontend_backend_analytics_agree():
    payload = fixture_batch()['resultados']
    for variant in (payload, [dict(row, resultado_real=None) for row in payload], [dict(row, models=row['models'][:1]) for row in payload]):
        script = "let s='';process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>process.stdout.write(JSON.stringify(require('./frontend/js/analytics.js').analyze(JSON.parse(s)))));"
        node = subprocess.run(['node', '-e', script], input=json.dumps(variant), text=True, capture_output=True, cwd=ROOT, check=True)
        assert json.loads(node.stdout) == analyze(variant)


def test_csv_complete_and_ordered_with_formula_protection():
    payload = fixture_batch()
    payload['resultados'][1]['input']['customer_city'] = '  =1+1'
    payload['resultados'][2]['input']['category_name'] = '<script>alert(1)</script>;texto'
    response = CLIENT.post('/reports/csv', json=payload)
    assert response.status_code == 200
    assert response.content.startswith(b'\xef\xbb\xbf')
    rows = list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig')), delimiter=';'))
    assert len(rows) == 4
    assert [r['pedido_id'] for r in rows] == ['2', '3', '4', '1']
    assert rows[0]['cidade_cliente'] == "'  =1+1"
    assert rows[1]['categoria'] == '<script>alert(1)</script>;texto'
    assert rows[0]['decision_tree_previsao_atraso'] == '1'
    assert rows[0]['mlp_probabilidade'] == ''


def test_pdf_real_and_demo():
    for demo in (False, True):
        payload = fixture_batch()
        payload['demo_mode'] = demo
        payload['analysis_id'] = '<ANALISE & EXEMPLO>'
        response = CLIENT.post('/reports/pdf', json=payload)
        assert response.status_code == 200, response.text
        assert response.content.startswith(b'%PDF-')
        reader = PdfReader(io.BytesIO(response.content))
        assert len(reader.pages) == 4
        text = '\n'.join(page.extract_text() for page in reader.pages)
        assert '<ANALISE & EXEMPLO>' in text
        assert 'Metodologia e limites' in text
        assert 'posição original' in text
        assert 'SIMULAÇÃO' in text if demo else 'Previsões geradas pela API' in text
        assert response.headers['cache-control'] == 'no-store'


@pytest.mark.parametrize('mutation', ['duplicate_order', 'duplicate_model', 'invalid_probability', 'invalid_threshold', 'wrong_decision', 'missing_main'])
def test_invalid_report_payload_rejected(mutation):
    payload = fixture_batch()
    row = payload['resultados'][0]
    if mutation == 'duplicate_order': payload['resultados'].append(copy.deepcopy(row))
    if mutation == 'duplicate_model': row['models'].append(copy.deepcopy(row['models'][0]))
    if mutation == 'invalid_probability': row['models'][0]['probability'] = 1.2
    if mutation == 'invalid_threshold': row['models'][0]['decision_threshold'] = -1
    if mutation == 'wrong_decision': row['models'][0]['prediction'] = 1
    if mutation == 'missing_main': row['models'] = row['models'][1:]
    assert CLIENT.post('/reports/pdf', json=payload).status_code == 422


def test_empty_and_unknown_format_rejected():
    assert CLIENT.post('/reports/pdf', json={'resultados': []}).status_code == 422
    assert CLIENT.post('/reports/xlsx', json=fixture_batch()).status_code == 400
