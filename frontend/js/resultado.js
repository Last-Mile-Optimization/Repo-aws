/* Resultado individual: a decisão usa o valor original; arredondamento só na tela. */
const storedPrediction = JSON.parse(sessionStorage.getItem('predictionResult') || 'null');
const result = storedPrediction?.demo_mode ? null : storedPrediction;
if (!result) {
    sessionStorage.removeItem('predictionResult');
    location.replace('index.html');
}
if (result) {
    const D=DeliveryUI, M=ModelUI;
    const models=result.models?.length?result.models:[{id:'decision_tree',name:result.main_model||'Árvore de Decisão',probability:result.probability,prediction:result.prediction,decision_threshold:.35}];
    const primary=models.find(m=>m.id==='decision_tree'||/árvore de decisão/i.test(m.name)) || models[0];
    const probability=Number(result.probability), delayed=Boolean(result.prediction);
    document.getElementById('analysisId').textContent=result.analysis_id||'—';
    document.getElementById('mainModelName').textContent=result.main_model||'Árvore de Decisão';
    document.getElementById('predictionCard').classList.add(delayed?'delay':'ontime');
    document.getElementById('predictionBadge').textContent=delayed?'▲ RISCO DE ATRASO':'● ABAIXO DO LIMIAR';
    document.getElementById('predictionTitle').textContent=delayed?'Limiar de alerta atingido.':'Probabilidade abaixo do limiar de alerta.';
    document.getElementById('predictionDescription').textContent=`Probabilidade de atraso: ${D.percent(probability)}. Limiar da Árvore de Decisão: ${D.percent(primary.decision_threshold??.35)}. ${delayed?'A probabilidade atingiu o limiar e gerou um alerta.':'A probabilidade ficou abaixo do limiar. Isso não garante a entrega no prazo.'}`;
    document.getElementById('probabilityNumber').textContent=D.percent(probability);
    document.getElementById('riskFill').style.width=`${probability*100}%`;
    document.querySelector('.risk-level').innerHTML=`Limiar do alerta: <strong id="riskLevel">${D.percent(primary.decision_threshold??.35)}</strong>`;
    document.querySelector('.risk-scale').innerHTML='<span>0%</span><span>50%</span><span>100%</span>';
    document.querySelector('.risk-track').insertAdjacentHTML('beforeend',`<i class="risk-threshold-marker" style="left:${(primary.decision_threshold??.35)*100}%" title="Limiar de alerta da Árvore de Decisão"></i>`);
    const advice=M.recommendation(probability,primary.decision_threshold??.35);
    document.getElementById('recommendation').innerHTML=`<strong>${D.escape(advice.title)}</strong>${D.escape(advice.text)}`;
    document.getElementById('modelsChart').innerHTML=M.probabilityRows(models);
    document.getElementById('modelsChart').insertAdjacentHTML('afterend','<p class="fine-print">Escala de probabilidade: 0% a 100%. Barras = estimativas; traços = limiares. Não há resultado observado nesta entrada individual, portanto não se calculam métricas de desempenho.</p>');
    document.getElementById('factorsChart').innerHTML=M.factorExplorer(result,'singleFactors');
    document.getElementById('modelAvailability').innerHTML=M.unavailable(result.unavailable_models);
}
