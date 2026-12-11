"""A quantidade e o identificador devem pertencer ao CSV deste envio."""
import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient
from api import api

ROOT=Path(__file__).resolve().parents[1]
CLIENT=TestClient(api.app)

def csv100():
    with (ROOT/'tests/fixtures/amostra_teste_150_pedidos.csv').open(encoding='utf-8-sig',newline='') as file:
        reader=csv.DictReader(file)
        rows=list(reader)[:100]
        out=io.StringIO(newline='')
        writer=csv.DictWriter(out,fieldnames=reader.fieldnames)
        writer.writeheader();writer.writerows(rows)
    return out.getvalue().encode('utf-8-sig')

def test_real_100_receipt_matches_bytes_and_results():
    content=csv100()
    response=CLIENT.post('/predict-batch',files={'file':('amostra_teste_100_pedidos.csv',content,'text/csv')},data={'expected_rows':'100','request_id':'upload-100-atual'})
    assert response.status_code==200,response.text
    data=response.json()
    assert data['total']==len(data['resultados'])==data['analytics']['summary']['total']==100
    assert data['input_receipt']=={'schema_version':1,'mode':'api','request_id':'upload-100-atual','file_name':'amostra_teste_100_pedidos.csv','size_bytes':len(content),'rows':100,'sha256':hashlib.sha256(content).hexdigest()}
    assert response.headers['Cache-Control']=='no-store'

def test_mismatched_count_is_rejected_before_inference(monkeypatch):
    def forbidden(*args,**kwargs):
        raise AssertionError('Não deve executar os modelos quando a contagem diverge.')
    monkeypatch.setattr(api,'_predict_raw_dataframe',forbidden)
    response=CLIENT.post('/predict-batch',files={'file':('pedidos.csv',csv100(),'text/csv')},data={'expected_rows':'150','request_id':'errado'})
    assert response.status_code==400
    assert '150' in response.json()['detail'] and '100' in response.json()['detail']

@pytest.mark.parametrize('path',['/','/index.html','/resultado-lote.html','/js/form.js','/js/batch-contract.js','/health'])
def test_batch_pages_and_scripts_cannot_reuse_cached_responses(path):
    response=CLIENT.get(path)
    assert response.status_code==200
    assert response.headers['Cache-Control']=='no-store'
    assert response.headers['X-Predict-Delivery-Version']=='20261210-modelos-treinados'

def test_frontend_refuses_150_rows_for_100_and_wrong_uploads():
    submission={'name':'amostra_teste_100_pedidos.csv','order_count':100,'size_bytes':999,'request_id':'envio-atual'}
    valid={'total':100,'resultados':[{} for _ in range(100)],'demo_mode':False,'input_receipt':{'schema_version':1,'mode':'api','file_name':submission['name'],'rows':100,'size_bytes':999,'request_id':'envio-atual','sha256':'a'*64}}
    cases=[valid]
    for mutation in ['150','total','request','count','size','name','missing']:
        case=copy.deepcopy(valid)
        if mutation=='150':case['resultados'] += [{} for _ in range(50)];case['total']=150
        if mutation=='total':case['total']=150
        if mutation=='request':case['input_receipt']['request_id']='envio-antigo'
        if mutation=='count':case['input_receipt']['rows']=150
        if mutation=='size':case['input_receipt']['size_bytes']=1000
        if mutation=='name':case['input_receipt']['file_name']='outro.csv'
        if mutation=='missing':case.pop('input_receipt')
        cases.append(case)
    script="""global.window={};require('./frontend/js/batch-contract.js');let s='';process.stdin.on('data',v=>s+=v);process.stdin.on('end',()=>{const {cases,submission}=JSON.parse(s);process.stdout.write(JSON.stringify(cases.map(c=>{try{const v=window.BatchContract.validateResponse(c,submission);return window.BatchContract.validStored(v);}catch{return false;}})));});"""
    result=subprocess.run(['node','-e',script],input=json.dumps({'cases':cases,'submission':submission}),cwd=ROOT,text=True,capture_output=True,check=True)
    assert json.loads(result.stdout)==[True]+[False]*7
