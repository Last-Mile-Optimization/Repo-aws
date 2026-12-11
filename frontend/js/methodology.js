(() => {
    if (sessionStorage.getItem("batchPredictionResult")) document.getElementById("lastBatchLink").hidden = false;
    const E=DeliveryUI.escape;
    document.getElementById('modelMethodCards').innerHTML=Object.entries(DeliveryResearch.models).map(([id,m])=>`<article class="method-model-card"><span>${E(m.role)}</span><h3>${E(id==='random_forest'?'Random Forest':id==='decision_tree'?'Árvore de Decisão':id==='xgboost'?'XGBoost':id.toUpperCase())}</h3><small>${E(m.full)}</small><p>${E(m.principle)}</p><details><summary>Interpretação no projeto</summary><p>${E(m.note)}</p></details></article>`).join('');
    const api = window.PREDICT_API_URL || (location.protocol === "file:" ? "http://127.0.0.1:3000" : location.origin);
    fetch(`${api}/health`, {signal: AbortSignal.timeout(3000)}).then(response => {
        if (!response.ok) throw new Error("Backend indisponível");
        return response.json();
    }).then(health => {
        health.models.forEach(model => {
            const cell = document.querySelector(`[data-threshold="${model.id}"]`);
            if (cell && Number.isFinite(model.threshold)) cell.textContent = DeliveryUI.percent(model.threshold);
        });
        const loaded = health.models.filter(model => model.loaded).length;
        document.getElementById("methodModelStatus").textContent = `API conectada • ${loaded} de ${health.models.length} modelos carregados • limiares consultados no backend`;
    }).catch(() => {
        document.getElementById("methodModelStatus").textContent = "Backend não consultado • configuração documentada dos artefatos fornecidos";
    });
})();
