"""Exporta o PKL confiável do projeto usando a versão de XGBoost do treino."""
import hashlib
import json
import pickle
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1] / "api"
SOURCE = API_DIR / "xgboost_lastmile_model_v4_smotenc.pkl"


def export():
    raw = SOURCE.read_bytes()
    artifact = pickle.loads(raw)
    model = artifact.pop("modelo")
    artifact["source_sha256"] = hashlib.sha256(raw).hexdigest()
    artifact["training_parameters"] = {
        key: value for key, value in model.get_params(deep=False).items()
        if key in {"n_estimators", "max_depth", "learning_rate", "random_state"}
    }
    model.get_booster().set_attr(delivery_contract=json.dumps(artifact, allow_nan=False))
    model.save_model(SOURCE.with_suffix(".ubj"))


if __name__ == "__main__":
    export()
