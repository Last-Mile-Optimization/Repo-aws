/* Mesmas regras do módulo api/analytics.py. */
(function (root) {
    const ratio = (n, d) => d ? n / d : null;
    function analyze(results) {
        const models = new Map();
        const orders = results.map((result, index) => {
            const actual = [0, 1].includes(result.resultado_real) ? result.resultado_real : null;
            const predictions = {};
            (result.models || []).forEach(model => {
                const key = model.id || model.name;
                const probability = Number(model.probability);
                const threshold = Number(model.decision_threshold ?? .5);
                const prediction = Number(probability >= threshold);
                predictions[key] = {...model, prediction};
                if (!models.has(key)) models.set(key, {id: key, name: model.name, threshold, total: 0, labeled_count: 0, delayed_count: 0, probability_sum: 0, tp: 0, tn: 0, fp: 0, fn: 0});
                const stats = models.get(key);
                stats.total++;
                stats.delayed_count += prediction;
                stats.probability_sum += probability;
                if (actual !== null) {
                    stats.labeled_count++;
                    stats[actual ? (prediction ? "tp" : "fn") : (prediction ? "fp" : "tn")]++;
                }
            });
            const main = predictions.decision_tree;
            const probability = Number(main?.probability ?? result.probability ?? 0);
            const threshold = Number(main?.decision_threshold ?? result.decision_threshold ?? .35);
            const values = Object.values(predictions);
            const votes = values.reduce((sum, m) => sum + m.prediction, 0);
            const count = values.length;
            const spread = count ? Math.max(...values.map(m => m.probability)) - Math.min(...values.map(m => m.probability)) : 0;
            return {index, pedido_id: result.pedido_id ?? index + 1, probability, prediction: Number(probability >= threshold),
                priority: probability >= .81 ? "Crítica" : probability >= .61 ? "Alta" : probability >= threshold ? "Atenção" : "Acompanhamento",
                votes, voter_count: count, disagreement: count >= 2 && votes > 0 && votes < count, comparable: count >= 2, spread, actual, predictions};
        });
        models.forEach(stats => {
            const {tp, tn, fp, fn} = stats;
            Object.assign(stats, {accuracy: ratio(tp + tn, stats.labeled_count), precision: ratio(tp, tp + fp), recall: ratio(tp, tp + fn),
                f1: ratio(2 * tp, 2 * tp + fp + fn), mean_probability: ratio(stats.probability_sum, stats.total)});
            delete stats.probability_sum;
        });
        const pairs = [];
        const keys = [...models.keys()];
        keys.forEach((a, i) => keys.slice(i + 1).forEach(b => {
            const common = orders.filter(row => row.predictions[a] && row.predictions[b]);
            const disagreements = common.filter(row => row.predictions[a].prediction !== row.predictions[b].prediction).length;
            pairs.push({a, b, compared: common.length, disagreements, agreement: ratio(common.length - disagreements, common.length)});
        }));
        const ranked = [...orders].sort((a, b) => b.probability - a.probability || a.index - b.index);
        ranked.forEach((row, i) => { row.rank = i + 1; });
        return {models: [...models.values()], orders, priority_order: ranked.map(row => row.index), pairs,
            summary: {total: orders.length, labeled_count: orders.filter(row => row.actual !== null).length,
                delayed_count: orders.filter(row => row.prediction).length, disagreement_count: orders.filter(row => row.disagreement).length,
                comparable_count: orders.filter(row => row.comparable).length}};
    }
    root.DeliveryAnalytics = {analyze};
    if (typeof module !== "undefined") module.exports = {analyze};
})(typeof window !== "undefined" ? window : globalThis);
