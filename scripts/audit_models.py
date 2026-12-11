"""Auditoria reproduzível da inferência. Não realiza treinamento nem validação cruzada.

python scripts/audit_models.py --output-dir docs/auditoria
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from api import api
from api.feature_pipeline import RAW_COLUMNS
from api.updated_pipeline import normalize_source
from api.reproducibility import model_manifest


def output_value(row, key):
    return next(m['probability'] for m in row['models'] if m['id'] == key)


def run(csv_path, output_dir):
    content = csv_path.read_bytes()
    raw = pd.read_csv(csv_path)
    client = TestClient(api.app)
    response = client.post('/predict-batch', files={'file': (csv_path.name, content, 'text/csv')},
                           data={'expected_rows': str(len(raw)), 'request_id': 'auditoria-reproduzivel'})
    response.raise_for_status()
    batch = response.json()
    assert batch['total'] == len(batch['resultados']) == len(raw)
    manifest = model_manifest(api.MODELS)
    checks = []
    variants = [('ordem_invertida', raw.iloc[::-1].reset_index(drop=True)),
                ('alvo_removido', raw.drop(columns='target_real_atraso', errors='ignore'))]
    if 'target_real_atraso' in raw:
        changed = raw.copy()
        changed['target_real_atraso'] = 1 - changed['target_real_atraso']
        variants.append(('alvo_invertido', changed))
    variant_predictions = {name: api._predict_raw_dataframe(frame)[2] for name, frame in variants}
    single_errors = {key: 0.0 for key in api.MODELS}
    single_checked = 0
    single_raw=normalize_source(raw)
    columns=[c for c in RAW_COLUMNS+['volume_cm3'] if c in single_raw]
    # Tabelas preparadas não inventam dimensões; a comparação individual usa volume.
    for i, row in single_raw[columns].iterrows():
        answer = client.post('/predict', json=row.to_dict())
        answer.raise_for_status()
        single = answer.json()
        assert not single['unavailable_models']
        for model in single['models']:
            original=next(m for m in batch['resultados'][i]['models'] if m['id']==model['id'])
            assert model['prediction']==original['prediction'], (i,model['id'],'decisão individual/lote')
        for key in api.MODELS:
            error = abs(output_value(single, key) - output_value(batch['resultados'][i], key))
            single_errors[key] = max(single_errors[key], error)
        single_checked += 1
        if single_checked % 25 == 0:
            print(f'Individual/lote: {single_checked}/{len(raw)}', flush=True)
    for key, entry in api.MODELS.items():
        if entry['error']:
            raise RuntimeError(entry['error'])
        _, features = api._prepare_features(raw, entry)
        assert np.isfinite(features.to_numpy(dtype=float)).all()
        model = entry['model']
        direct = model.predict_proba(features.to_numpy() if key == 'mlp' else features)[:, list(model.classes_).index(1)]
        emitted = np.asarray([output_value(row, key) for row in batch['resultados']])
        native_error = float(np.max(np.abs(direct - emitted)))
        changes = {}
        for name, predictions in variant_predictions.items():
            values = predictions[key][::-1] if name == 'ordem_invertida' else predictions[key]
            changes[name] = float(np.max(np.abs(values - emitted)))
            if entry['task']=='classification':
                np.testing.assert_array_equal(values>=entry['threshold'],emitted>=entry['threshold'])
        tolerance = 1e-6
        assert max([native_error, single_errors[key], *changes.values()]) <= tolerance, key
        threshold_consistent = all(m['prediction'] == int(m['probability'] >= entry['threshold'])
            for row in batch['resultados'] for m in row['models'] if m['id'] == key) if entry['task'] == 'classification' else None
        assert threshold_consistent is not False
        factor_count = sum(bool(next((g for g in row['factors_by_model'] if g['id'] == key), {}).get('factors'))
                           for row in batch['resultados']) if entry['task'] == 'classification' else None
        checks.append({'id': key, 'name': entry['name'], 'task': entry['task'], 'passed': True,
            'rows': len(raw), 'feature_count': features.shape[1], 'native_max_absolute_error': native_error,
            'individual_max_absolute_error': single_errors[key], 'invariance_max_absolute_error': changes,
            'tolerance': tolerance, 'threshold_consistent': threshold_consistent,
            'individual_and_invariance_decisions_equal': True if entry['task']=='classification' else None,
            'factor_available_count': factor_count})
    result = {'schema_version': 1, 'status': 'passed', 'generated_at_utc': datetime.now(timezone.utc).isoformat(),
        'data': {'file_name': csv_path.name, 'sha256': hashlib.sha256(content).hexdigest(),
                 'rows': len(raw), 'size_bytes': len(content)},
        'individual_requests_checked': single_checked, 'manifest': manifest, 'checks': checks,
        'limitations': [
            'Verifica execução e consistência com os artefatos carregados. O preparo é compartilhado; não é uma reconstrução independente do treino.',
            'Não realiza novo fit, validação cruzada, ajuste de limiar, calibração ou certificação de generalização.',
            'As métricas são descritivas do CSV informado; não demonstram independência entre essa amostra e o treino.',
        ]}
    lines = ['# Auditoria de execução dos modelos', '', f"Emitida em UTC: {result['generated_at_utc']}", '',
             f"CSV: `{csv_path.name}` · {len(raw)} registros · SHA-256: `{result['data']['sha256']}`", '',
             f'Foram conferidas {single_checked} requisições individuais contra o lote completo.', '',
             '| Modelo | Variáveis | Maior diferença nativa | Maior diferença individual/lote | Resultado |',
             '| --- | ---: | ---: | ---: | --- |']
    for check in checks:
        lines.append(f"| {check['name']} | {check['feature_count']} | {check['native_max_absolute_error']:.3g} | {check['individual_max_absolute_error']:.3g} | Aprovado |")
    lines += ['', 'A auditoria também confere inversão da ordem, retirada/inversão dos rótulos, valores finitos e decisões nos limiares originais. Tolerância absoluta: 10⁻⁶ nas saídas contínuas; igualdade exata nas decisões.', '',
              '## Identificação dos artefatos', '', '| Modelo | Arquivo | SHA-256 |', '| --- | --- | --- |']
    for m in manifest['models']:
        lines.append(f"| {m['name']} | `{m['artifact']['file_name']}` | `{m['artifact']['sha256']}` |")
    lines += ['', '## Ambiente', '', '```json', json.dumps(manifest['runtime'], indent=2), '```', '', '## Limites', '']
    lines += ['- '+note for note in result['limitations']]
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir/'validacao_modelos.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (output_dir/'validacao_modelos.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(f'Aprovado: {len(checks)} modelos, {single_checked} pedidos individuais. Relatórios em {output_dir}', flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', type=Path, default=ROOT/'tests/fixtures/amostra_teste_150_pedidos.csv')
    parser.add_argument('--output-dir', type=Path, default=ROOT/'docs/auditoria')
    args = parser.parse_args()
    run(args.csv.resolve(), args.output_dir.resolve())
