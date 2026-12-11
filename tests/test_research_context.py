"""Os textos de avaliação devem preservar a base real de cada indicador."""
import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


def research(payload):
    script = """
global.window={};require('./frontend/js/research.js');
let s='';process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>{
const p=JSON.parse(s),r=window.DeliveryResearch;
process.stdout.write(JSON.stringify({profile:r.profile(p.rows),
support:Object.fromEntries(['precision','recall','accuracy','f1'].map(k=>[k,r.support(p.model,k)])),
singleTicks:r.ticks(1,1,5,true),smallTicks:r.ticks(1,3,5,true)}));});
"""
    result = subprocess.run(['node', '-e', script], input=json.dumps(payload),
                            text=True, capture_output=True, cwd=ROOT, check=True)
    return json.loads(result.stdout)


def test_observed_context_uses_labels_not_predictions_or_filename():
    result = research({'rows': [
        {'prediction': 0, 'resultado_real': 1, 'input': {'carrier_datetime': '2018-07-02T13:39', 'customer_city': 'A'}},
        {'prediction': 1, 'resultado_real': 0, 'input': {'carrier_datetime': '2018-06-01T10:00', 'customer_city': 'B'}},
        {'prediction': 1, 'resultado_real': 0}, {'prediction': 1, 'resultado_real': None},
    ], 'model': {'tp': 2, 'tn': 3, 'fp': 1, 'fn': 4, 'labeled_count': 10}})
    profile = result['profile']
    assert (profile['total'], profile['labeled'], profile['delayed'], profile['onTime'], profile['missing']) == (4, 3, 1, 2, 1)
    assert profile['coverage'] == .75
    assert profile['rate'] == pytest.approx(1 / 3)
    assert profile['majorityAccuracy'] == pytest.approx(2 / 3)
    assert (profile['firstDate'], profile['lastDate'], profile['cities']) == ('2018-06-01', '2018-07-02', 2)
    assert [(result['support'][key]['num'], result['support'][key]['den'])
            for key in ['precision', 'recall', 'accuracy', 'f1']] == [(2, 3), (2, 6), (5, 10), (4, 9)]
    assert result['singleTicks'] == [1]
    assert result['smallTicks'] == [1, 2, 3]


def test_absent_observations_do_not_invent_a_baseline():
    result = research({'rows': [{'prediction': 1}, {'prediction': 0}],
                       'model': {'tp': 0, 'tn': 0, 'fp': 0, 'fn': 0, 'labeled_count': 0}})
    assert result['profile']['labeled'] == 0
    assert result['profile']['rate'] is None
    assert result['profile']['majorityAccuracy'] is None
    assert result['profile']['coverage'] == 0
    assert all(item['den'] == 0 for item in result['support'].values())
