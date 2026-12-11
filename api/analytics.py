"""Métricas e priorização determinísticas, sem usar o resultado real para ordenar."""
from itertools import combinations

MAIN_MODEL_ID = "decision_tree"
MODEL_LABELS = {'xgboost': 'XGBoost', 'mlp': 'MLP (Rede Neural)', 'random_forest': 'Random Forest', 'decision_tree': 'Árvore de Decisão'}


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def analyze(results):
    models = {}
    orders = []
    for index, result in enumerate(results):
        actual = result.get('resultado_real')
        predictions = {}
        for model in result.get('models', []):
            key = model['id']
            probability = float(model['probability'])
            threshold = float(model['decision_threshold'])
            prediction = int(probability >= threshold)
            predictions[key] = {**model, 'prediction': prediction}
            stats = models.setdefault(key, {'id': key, 'name': model['name'], 'threshold': threshold,
                'total': 0, 'labeled_count': 0, 'delayed_count': 0, 'probability_sum': 0,
                'tp': 0, 'tn': 0, 'fp': 0, 'fn': 0})
            stats['total'] += 1
            stats['probability_sum'] += probability
            stats['delayed_count'] += prediction
            if actual in (0, 1):
                stats['labeled_count'] += 1
                stats['tp' if actual and prediction else 'fn' if actual else 'fp' if prediction else 'tn'] += 1
        main = predictions.get(MAIN_MODEL_ID)
        probability = float(main['probability']) if main else float(result.get('probability', 0))
        threshold = float(main['decision_threshold']) if main else float(result.get('decision_threshold', .35))
        votes = sum(item['prediction'] for item in predictions.values())
        count = len(predictions)
        spread = max((m['probability'] for m in predictions.values()), default=0) - min((m['probability'] for m in predictions.values()), default=0)
        priority = 'Crítica' if probability >= .81 else 'Alta' if probability >= .61 else 'Atenção' if probability >= threshold else 'Acompanhamento'
        orders.append({'index': index, 'pedido_id': result.get('pedido_id', index + 1), 'probability': probability,
            'prediction': int(probability >= threshold), 'priority': priority,
            'votes': votes, 'voter_count': count, 'disagreement': count >= 2 and 0 < votes < count,
            'comparable': count >= 2, 'spread': spread, 'actual': actual, 'predictions': predictions})
    for stats in models.values():
        tp, tn, fp, fn = (stats[key] for key in ('tp', 'tn', 'fp', 'fn'))
        stats.update(accuracy=ratio(tp + tn, stats['labeled_count']), precision=ratio(tp, tp + fp),
                     recall=ratio(tp, tp + fn), f1=ratio(2 * tp, 2 * tp + fp + fn),
                     mean_probability=ratio(stats.pop('probability_sum'), stats['total']))
    pairs = []
    for a, b in combinations(models, 2):
        common = [row for row in orders if a in row['predictions'] and b in row['predictions']]
        disagree = sum(row['predictions'][a]['prediction'] != row['predictions'][b]['prediction'] for row in common)
        pairs.append({'a': a, 'b': b, 'compared': len(common), 'disagreements': disagree,
                      'agreement': ratio(len(common) - disagree, len(common))})
    ranked = sorted(orders, key=lambda row: (-row['probability'], row['index']))
    for rank, row in enumerate(ranked, 1):
        row['rank'] = rank
    return {'models': list(models.values()), 'orders': orders, 'priority_order': [row['index'] for row in ranked],
            'pairs': pairs, 'summary': {'total': len(orders), 'labeled_count': sum(row['actual'] in (0, 1) for row in orders),
                'delayed_count': sum(row['prediction'] for row in orders),
                'disagreement_count': sum(row['disagreement'] for row in orders),
                'comparable_count': sum(row['comparable'] for row in orders)}}
