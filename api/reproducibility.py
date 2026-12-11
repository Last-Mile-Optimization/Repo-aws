"""Inventário dos artefatos efetivamente carregados, sem novo treinamento."""
from datetime import datetime, timezone
from importlib.metadata import version
import xgboost
import platform


def json_value(value):
    if hasattr(value, 'item'):
        value = value.item()
    if isinstance(value, (tuple, list)):
        return [json_value(v) for v in value]
    return value if value is None or isinstance(value, (str, int, float, bool)) else str(value)


def model_manifest(models):
    inventory = []
    keys = ['n_estimators', 'max_depth', 'learning_rate', 'learning_rate_init', 'solver', 'hidden_layer_sizes', 'activation', 'alpha',
            'weights', 'metric', 'p', 'random_state']
    for entry in models.values():
        artifact = entry.get('artifact', {})
        model = entry.get('model')
        names = list(artifact.get('feature_names', artifact.get('feature_columns', artifact.get('features', []))))
        params = model.get_params(deep=False) if model is not None else {}
        params.update(artifact.get('training_parameters', {}))
        inventory.append({'id': entry['id'], 'name': entry['name'], 'task': entry['task'],
            'loaded': entry['error'] is None, 'detail': entry['error'], 'estimator': entry.get('type'),
            'artifact': {'file_name': entry.get('file_name'), 'sha256': entry.get('sha256'),
                         'size_bytes': entry.get('size_bytes'), 'schema_version': artifact.get('schema_version')},
            'feature_count': len(names), 'feature_names': names,
            'scaler': type(artifact['scaler']).__name__ if artifact.get('scaler') is not None else None,
            'imputer': type(artifact['imputer']).__name__ if artifact.get('imputer') is not None else None,
            'threshold': entry.get('threshold'),
            'effective_metric': getattr(model, 'effective_metric_', None),
            'parameters': {key: json_value(params[key]) for key in keys if key in params and params[key] is not None},
            'training_scope': artifact.get('training_scope')})
    return {'schema_version': 1, 'generated_at_utc': datetime.now(timezone.utc).isoformat(),
        'application_release': '20261210-modelos-treinados', 'inference_moment': 'carrier_collection',
        'runtime': {'python': platform.python_version(), **{name: version(name) for name in ['numpy', 'pandas', 'scipy', 'scikit-learn']}, 'xgboost': xgboost.__version__},
        'scope_note': 'Identifica os arquivos carregados e a execução atual. Não certifica origem dos dados, validade do treinamento ou desempenho fora da amostra.',
        'models': inventory}
