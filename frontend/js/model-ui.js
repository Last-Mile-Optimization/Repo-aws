/* Apresentação compartilhada dos classificadores. */
window.ModelUI = (() => {
    const escape = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"})[c]);
    function modelClass(model) {
        const name = String(model.id || model.name || "").toLowerCase();
        if (/xgboost/.test(name)) return "xgboost";
        if (/random|forest/.test(name)) return "random-forest";
        if (/decision|árvore|arvore/.test(name)) return "decision-tree";
        return "mlp";
    }
    function unavailable(items) {
        if (!items?.length) return "";
        return `<p class="model-unavailable" role="status">Modelos indisponíveis nesta análise: ${items.map(item => escape(item.name)).join(", ")}. A análise utiliza os modelos disponíveis. Tente uma nova análise para atualizar a disponibilidade.</p>`;
    }
    const number = DeliveryUI.number;
    const percent = DeliveryUI.percent;
    function recommendation(probability, threshold = .35) {
        if (probability >= .81) return {title:'Prioridade crítica', text:'A Árvore de Decisão sinalizou risco muito alto. Priorize a revisão da entrega e confirme a situação com a transportadora.'};
        if (probability >= .61) return {title:'Prioridade alta', text:'A Árvore de Decisão sinalizou risco elevado. Acompanhe a coleta e o prazo prometido para planejar ações preventivas.'};
        if (probability >= threshold) return {title:'Atenção recomendada', text:'A probabilidade atingiu o limiar da Árvore de Decisão. Inclua o pedido no acompanhamento preventivo e observe a evolução da entrega.'};
        return {title:'Acompanhamento de rotina', text:'A probabilidade ficou abaixo do limiar da Árvore de Decisão. Mantenha o acompanhamento normal; a ausência de alerta não garante a entrega no prazo.'};
    }
    function probabilityRows(models) {
        return models.map((m,i) => `<div class="model-row"><span class="model-name"><span class="model-symbol model-color ${modelClass(m)}" aria-hidden="true">${DeliveryUI.symbols[i%6]}</span>${escape(m.name)}<small class="model-threshold">Limiar ${percent(m.decision_threshold ?? .5)}</small></span><div class="model-track" role="img" aria-label="${escape(m.name)}: probabilidade ${percent(m.probability)}, limiar ${percent(m.decision_threshold??.5)}"><div class="model-fill ${modelClass(m)}" style="width:${Math.max(0,Math.min(100,m.probability*100))}%"></div><i class="comparison-threshold" style="left:${(m.decision_threshold??.5)*100}%" aria-hidden="true"></i></div><strong>${percent(m.probability)}</strong><span class="model-prediction ${m.prediction ? 'delay':'ontime'}">${m.prediction ? '▲ Risco de atraso':'● Abaixo do limiar'}</span></div>`).join('');
    }
    function factorExplorer(result, id) {
        const groups=(result.models||[]).map(m => (result.factors_by_model||[]).find(g => g.name===m.name) || {name:m.name,factors:m.id==="decision_tree"?result.factors||[]:[]});
        if (!groups.length) return '<p class="empty-state">Explicações indisponíveis nesta análise. Faça uma nova análise para consultar os fatores dos modelos.</p>';
        const magnitude=(factor,group)=>{const max=Math.max(0,...(group.factors||[]).map(f=>Number(f.impact)||0));return max?(Number(factor.impact)||0)/max*100:0;};
        const descriptions = group => /global/i.test(group.method||'') ? 'Importância global das variáveis no modelo. Não é uma contribuição específica deste pedido e não indica direção do risco.' : /mlp/i.test(group.name) ? 'A sensibilidade compara o pedido com a média de treino, alterando uma variável por vez. Não representa uma relação causal.' : /xgboost/i.test(group.name) ? 'As contribuições locais são calculadas na escala log-odds (logaritmo da razão de chances). O índice de magnitude é relativo ao maior fator exibido.' : 'As contribuições acompanham as mudanças da previsão nos caminhos das árvores. O índice de magnitude é relativo ao maior fator exibido.';
        return `<div class="factor-model-control"><label for="${id}-select">Modelo para explicar</label><select id="${id}-select" data-factor-select="${id}">${groups.map((g,i)=>`<option value="${i}">${escape(g.name)}</option>`).join('')}</select><button type="button" class="text-button" data-glossary>Entender os termos ?</button></div><div class="model-factors-grid" id="${id}">${groups.map((g,i)=>`<article class="model-factors-card ${modelClass(g)}" data-factor-card="${i}" ${i?'hidden':''}><div class="model-factors-heading"><span>Explicação deste pedido</span><h3>${escape(g.name)}</h3><small class="model-full-name">${escape(DeliveryResearch.modelInfo(g).full)}</small></div><p class="method-principle">${escape(DeliveryResearch.modelInfo(g).principle)}</p><p class="model-factors-method">${descriptions(g)}</p><details class="fine-print"><summary>Consultar método técnico</summary><p>${escape(g.method||'Método não informado nesta análise.')}</p></details><div class="bar-chart">${(g.factors||[]).map(f=>`<div class="bar-row"><div class="factor-label"><strong>${escape(f.name)}</strong><small class="factor-effect ${f.direction==='Aumenta o risco'?'increase':f.direction==='Reduz o risco'?'decrease':'neutral'}">${f.direction==='Aumenta o risco'?'↑ ':f.direction==='Reduz o risco'?'↓ ':'↔ '}${escape(f.direction||'Impacto relativo')}</small></div><div class="bar-track"><div class="bar-value" style="width:${Math.max(0,Math.min(100,magnitude(f,g)))}%"></div></div><span class="bar-percent" title="Índice de magnitude relativa, de 0 a 100">${DeliveryUI.number(magnitude(f,g))}</span></div>`).join('')||'<p class="empty-state">Fatores indisponíveis para este modelo nesta análise.</p>'}</div><p class="fine-print">Índice relativo: o maior fator exibido recebe 100; os demais são proporcionais à sua magnitude. Não é porcentagem de probabilidade e não permite comparar efeitos absolutos entre modelos. As setas indicam direção apenas quando o método a fornece.</p></article>`).join('')}</div>`;
    }
    document.addEventListener('change',event=>{
        const select=event.target.closest('[data-factor-select]');
        if(select) document.getElementById(select.dataset.factorSelect)?.querySelectorAll('[data-factor-card]').forEach(card=>{card.hidden=card.dataset.factorCard!==select.value;});
    });
    return {escape, modelClass, unavailable, recommendation, probabilityRows, factorExplorer};
})();
