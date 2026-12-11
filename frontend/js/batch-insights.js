(() => {
    const E = ModelUI.escape;
    const data = batchAnalytics;
    const models = data.models;
    const orders = data.orders;
    const summary = data.summary;
    const pct = DeliveryUI.percent;
    const num = DeliveryUI.number;
    const norm = value => String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const card = (label, value, text = "") => `<article class="executive-card"><span>${E(label)}</span><strong>${E(value)}</strong><small>${E(text)}</small></article>`;
    const tier = row => row.priority === "Crítica" ? "critical" : row.priority === "Alta" ? "high" : row.priority === "Atenção" ? "attention" : "routine";
    const real = row => row.actual === null ? "Não informado" : row.actual ? "Atrasou" : "No prazo";
    const openButton = row => `<button type="button" class="text-button" data-open-order="${row.index}">Abrir #${E(row.pedido_id)} →</button>`;
    document.getElementById("executiveSummary").innerHTML = card("Pedidos analisados", summary.total, "Lote completo") +
        card("Alertas de atraso", summary.delayed_count, "Decisão principal • Árvore de Decisão") +
        card("Decisões divergentes", summary.disagreement_count, `${summary.comparable_count} pedidos comparáveis`);
    document.getElementById("evaluationCoverage").textContent = `${summary.labeled_count} / ${summary.total} com desfecho informado`;
    const scored = models.filter(model => model.f1 !== null);
    const best = scored.length ? Math.max(...scored.map(model => model.f1)) : null;
    const winners = scored.filter(model => Math.abs(model.f1 - best) < 1e-12);
    document.getElementById("evaluationNotice").textContent = !summary.labeled_count ? "Sem resultado real neste lote. As previsões, prioridades e divergências continuam disponíveis. Informe target_real_atraso (1 = atraso) ou delivered_on_time (0 = atraso) para calcular o F1 do CSV."
        : `${winners.length ? `Maior F1 neste CSV: ${winners.map(model => model.name).join(", ")} (${pct(best)}). ` : ""}O F1 compara os alertas de atraso de cada modelo com os resultados reais informados neste CSV. O F1 de teste do TCC foi calculado nos pedidos do conjunto de teste.`;
    document.querySelector("#comparisonTable tbody").innerHTML = models.map(model => `<tr><th scope="row"><span class="model-dot ${ModelUI.modelClass(model)}"></span>${E(model.name)}</th><td>${pct(model.threshold)}</td><td>${model.labeled_count} / ${model.total}</td><td>${pct(model.precision)}</td><td>${pct(model.recall)}</td><td class="metric-emphasis">${pct(model.f1)}</td><td>${pct(model.accuracy)}</td></tr>`).join("");
    const metricDescriptions = {f1: "Equilíbrio entre precisão e recall da classe atraso.", recall: "Proporção dos atrasos reais identificados.", precision: "Proporção dos alertas que realmente atrasaram.", accuracy: "Proporção de acertos entre os pedidos com resultado real."};
    function drawBars() {
        const metric=document.getElementById('comparisonMetric').value;
        const metricName=document.getElementById('comparisonMetric').selectedOptions[0]?.textContent||metric;
        document.getElementById('metricBars').setAttribute('aria-label',`${metricName} por classificador na amostra atual`);
        document.getElementById('metricBars').innerHTML=`<div class="metric-axis" aria-hidden="true"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>`+models.map((m,i)=>{
            const support=DeliveryResearch.support(m,metric),value=m[metric],available=value!==null;
            return `<div class="metric-bar-row"><span><span class="model-symbol model-color ${ModelUI.modelClass(m)}" aria-hidden="true">${DeliveryUI.symbols[i%6]}</span>${E(m.name)}<small>N = ${m.labeled_count} · limiar ${pct(m.threshold)}</small></span><div class="metric-track" aria-hidden="true"><div class="metric-fill ${ModelUI.modelClass(m)}" style="width:${available?value*100:0}%"></div></div><strong>${pct(value)}</strong><small class="metric-support">${E(available?support.text:m.labeled_count?'Denominador igual a zero':'Sem resultado observado disponível')}</small></div>`;
        }).join('')+`<p class="fine-print">${metricDescriptions[metric]} N considera somente os pedidos avaliáveis de cada modelo. Métricas indisponíveis não são comparadas como zero.</p>`;
    }
    document.getElementById("comparisonMetric").addEventListener("change", drawBars);
    drawBars();
    document.getElementById("confusionMatrices").innerHTML = models.map(model => {
        const cell = (key, label) => `<button type="button" class="matrix-cell ${key}" data-matrix-model="${E(model.id)}" data-outcome="${key}" ${model[key] ? "" : "disabled"} aria-label="${E(model.name + ': ' + label + ', ' + model[key] + ' pedidos. Consultar na avaliação.')}"><strong>${model.labeled_count ? model[key] : "—"}</strong><span>${label}</span><small>${pct((key==="tn"||key==="fp" ? model.tn+model.fp : model.tp+model.fn)?model[key]/(key==="tn"||key==="fp"?model.tn+model.fp:model.tp+model.fn):null)} da classe real</small></button>`;
        return `<article class="confusion-card"><div><span class="model-dot ${ModelUI.modelClass(model)}"></span><h4>${E(model.name)}</h4></div><p>${model.labeled_count} resultados reais • limiar ${pct(model.threshold)}</p><div class="confusion-grid"><span></span><span class="matrix-label">Previsto<br>sem alerta</span><span class="matrix-label">Previsto<br>com alerta</span><span class="matrix-label">Real<br>no prazo</span>${cell("tn", "✓ VN • verdadeiro negativo")}${cell("fp", "! FP • falso positivo")}<span class="matrix-label">Real<br>atraso</span>${cell("fn", "! FN • falso negativo")}${cell("tp", "✓ VP • verdadeiro positivo")}</div></article>`;
    }).join("");

    const matrices=[...document.querySelectorAll('.confusion-card')];
    const matrixControl=document.createElement('label');matrixControl.className='matrix-model-control';
    matrixControl.innerHTML=`Modelo para consultar <select id="matrixModel">${models.map((m,i)=>`<option value="${i}">${E(m.name)}</option>`).join('')}</select>`;
    document.getElementById('confusionMatrices').before(matrixControl);
    const chooseMatrix=()=>matrices.forEach((m,i)=>m.hidden=i!==Number(document.getElementById('matrixModel').value));
    matrixControl.querySelector('select').addEventListener('change',chooseMatrix);chooseMatrix();
    const risk=summary.delayed_count,total=summary.total,safe=total-risk,ratio=total?risk/total:0;
    const circumference=2*Math.PI*64;
    document.getElementById('overviewVisual').innerHTML=`<article class="lot-distribution"><h3>Proporção de alertas da Árvore de Decisão</h3><div class="donut-wrap"><svg class="donut" viewBox="0 0 180 180" role="img" aria-label="${risk} pedidos com risco e ${safe} abaixo do limiar, conforme a Árvore de Decisão"><circle cx="90" cy="90" r="64" fill="none" stroke="#d9eae3" stroke-width="17"/><circle cx="90" cy="90" r="64" fill="none" stroke="#ad5128" stroke-width="17" stroke-dasharray="${ratio*circumference} ${circumference}" transform="rotate(-90 90 90)"/><text x="90" y="87" text-anchor="middle" class="value">${pct(ratio)}</text><text x="90" y="108" text-anchor="middle" class="caption">com risco de atraso</text></svg><div class="donut-legend"><span>▲ Com risco de atraso<strong>${DeliveryUI.integer(risk)}</strong></span><span>● Abaixo do limiar<strong>${DeliveryUI.integer(safe)}</strong></span></div></div><p class="fine-print">Distribuição das decisões no limiar original. Não representa a taxa de atrasos efetivamente observada.</p></article><div class="overview-actions"><button class="action-tile" type="button" data-panel-link="priority"><span class="tile-icon" aria-hidden="true">⚑</span><span><strong>Consultar prioridades</strong><small>Consulte a fila ordenada pelo risco de atraso.</small></span><span class="tile-arrow" aria-hidden="true">→</span></button><button class="action-tile" type="button" data-panel-link="comparison"><span class="tile-icon" aria-hidden="true">▥</span><span><strong>Avaliar os classificadores</strong><small>Consulte as métricas e a matriz de confusão de cada modelo.</small></span><span class="tile-arrow" aria-hidden="true">→</span></button><button class="action-tile" type="button" data-panel-link="maps"><span class="tile-icon" aria-hidden="true">⌁</span><span><strong>Investigar padrões do lote</strong><small>Alterne entre previsões, perfis e densidade do lote.</small></span><span class="tile-arrow" aria-hidden="true">→</span></button></div>`;
    const sample=DeliveryResearch.profile(results),I=DeliveryUI.integer;
    document.getElementById('sampleProfile').innerHTML=sample.labeled?`<div class="observed-legend"><span><b class="legend-symbol" style="color:var(--safe)">●</b> No prazo: <strong>${I(sample.onTime)}</strong></span><span><b class="legend-symbol" style="color:var(--risk)">▲</b> Atrasaram: <strong>${I(sample.delayed)}</strong></span><span>Sem resultado: <strong>${I(sample.missing)}</strong></span></div><div class="composition-bar" role="img" aria-label="${sample.onTime} no prazo e ${sample.delayed} atrasados, entre ${sample.labeled} observados"><i style="width:${sample.onTime/sample.labeled*100}%"></i><i style="width:${sample.rate*100}%"></i></div><p class="fine-print">Distribuição <strong>observada</strong> entre ${I(sample.labeled)} entregas, conforme a coluna de avaliação. Ela é diferente da proporção de alertas prevista pela Árvore de Decisão.</p>`:`<p class="insight-note">Os ${I(sample.total)} pedidos não possuem resultado observado informado. É possível consultar as previsões; desempenho e taxa real de atraso não podem ser calculados neste lote.</p>`;
    document.getElementById('sampleProfile').insertAdjacentHTML('beforeend',`<details class="technical-details"><summary>Consultar recorte informado e referência de avaliação</summary><dl class="sample-metadata"><div><dt>Cidades de destino no arquivo</dt><dd>${I(sample.cities)}</dd></div><div><dt>Categorias no arquivo</dt><dd>${I(sample.categories)}</dd></div><div><dt>Datas de coleta informadas</dt><dd>${DeliveryResearch.dateLabel(sample.firstDate)} a ${DeliveryResearch.dateLabel(sample.lastDate)}</dd></div><div><dt>Cobertura de resultado observado</dt><dd>${pct(sample.coverage)}</dd></div></dl><p class="fine-print">O período acima descreve somente os dados enviados; não é o período de treino dos modelos. ${sample.labeled?`Uma classificação fixa pela classe majoritária desta amostra teria ${pct(sample.majorityAccuracy)} de acurácia. Essa referência descritiva usa apenas os rótulos do lote; não é um modelo treinado.`:'Inclua o resultado real para avaliar os classificadores.'}</p></details>`);
    document.getElementById('evaluationContext').innerHTML=`<article><span>Pedidos com desfecho informado</span><strong>${I(sample.labeled)} / ${I(sample.total)}</strong><small>Base disponível para avaliação</small></article><article><span>Taxa de atraso observada</span><strong>${pct(sample.rate)}</strong><small>${I(sample.delayed)} atrasos entre ${I(sample.labeled)} rótulos</small></article><article><span>Acurácia da classe majoritária</span><strong>${pct(sample.majorityAccuracy)}</strong><small>Referência descritiva do lote; confira a cobertura de cada modelo</small></article>`;
    let page = 1;
    const controls = Object.fromEntries(["queueSearch", "queueModel", "queueStatus", "queueCity", "queueCategory", "queuePageSize"].map(id => [id, document.getElementById(id)]));
    controls.queueModel.innerHTML = models.map(model => `<option value="${E(model.id)}">${E(model.name)}</option>`).join("");
    function addOptions(control, key) {
        const options = [...new Set(results.map(result => result.input?.[key]).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt-BR"));
        control.insertAdjacentHTML("beforeend", options.map(value => `<option value="${E(value)}">${E(value)}</option>`).join(""));
    }
    addOptions(controls.queueCity, "customer_city");
    addOptions(controls.queueCategory, "category_name");
    function renderQueue() {
        const query = norm(controls.queueSearch.value).replace(/^#/, "");
        const modelId = controls.queueModel.value;
        const status = controls.queueStatus.value;
        const filtered = data.priority_order.map(index => orders[index]).filter(row => {
            const raw = results[row.index].input || {};
            const model = row.predictions[modelId];
            if (query && !norm(`${row.pedido_id} ${raw.seller_city} ${raw.customer_city} ${raw.category_name}`).includes(query)) return false;
            if (controls.queueCity.value && raw.customer_city !== controls.queueCity.value) return false;
            if (controls.queueCategory.value && raw.category_name !== controls.queueCategory.value) return false;
            return status === "all" || (status === "risk" && model?.prediction === 1) || (status === "safe" && model?.prediction === 0) || (status === "divergent" && row.disagreement);
        });
        const active=[controls.queueCity,controls.queueCategory].filter(c=>c.value).length;
        document.getElementById('activeFilterCount').textContent=active?`${active} ativo${active>1?'s':''}`:'';
        const size = Number(controls.queuePageSize.value);
        const pages = Math.max(1, Math.ceil(filtered.length / size));
        page = Math.min(page, pages);
        const visible = filtered.slice((page - 1) * size, page * size);
        document.getElementById("queueCount").textContent = `${filtered.length} de ${orders.length} pedidos • filtro por ${models.find(model => model.id === modelId)?.name || "classificador"}`;
        document.getElementById("priorityRows").innerHTML = visible.map(row => {
            const raw = results[row.index].input || {};
            return `<tr data-order-index="${row.index}"><td><span class="rank-number">${row.rank}</span><strong>Pedido #${E(row.pedido_id)}</strong></td><td data-label="Rota e categoria"><strong>${E(raw.customer_city || "Destino não informado")}</strong><small>De ${E(raw.seller_city || "origem não informada")} • ${E(raw.category_name || "sem categoria")}</small></td><td data-label="Risco da Árvore"><strong>${pct(row.probability)}</strong><div class="mini-risk"><i style="width:${row.probability * 100}%"></i></div></td><td data-label="Prioridade e votos"><span class="priority-badge ${tier(row)}">${E(row.priority)}</span><small>${row.votes}/${row.voter_count} classificadores indicam risco${row.disagreement ? " • divergência" : ""}</small></td><td>${openButton(row)}</td></tr>`;
        }).join("") || '<tr><td colspan="5" class="table-empty">Nenhum pedido corresponde aos filtros. Ajuste os filtros para consultar outros pedidos.</td></tr>';
        document.getElementById("queuePageLabel").textContent = `Página ${page} de ${pages}`;
        document.getElementById("queuePrev").disabled = page <= 1;
        document.getElementById("queueNext").disabled = page >= pages;
    }
    Object.entries(controls).forEach(([key, control]) => control.addEventListener(key === "queueSearch" ? "input" : "change", () => { page = 1; renderQueue(); }));
    document.getElementById("queuePrev").addEventListener("click", () => { page--; renderQueue(); });
    document.getElementById("queueNext").addEventListener("click", () => { page++; renderQueue(); });
    document.getElementById("queueReset").addEventListener("click", () => {
        controls.queueSearch.value = controls.queueCity.value = controls.queueCategory.value = "";
        controls.queueStatus.value = "all";
        controls.queueModel.value = models.find(model => model.id === "decision_tree")?.id || models[0]?.id;
        page = 1;
        renderQueue();
    });
    function filterQueue(modelId, status) {
        controls.queueSearch.value = controls.queueCity.value = controls.queueCategory.value = "";
        if (modelId) controls.queueModel.value = modelId;
        controls.queueStatus.value = status;
        page = 1;
        renderQueue();
        window.AnalysisWorkspace?.select("priority");
        controls.queueStatus.focus({preventScroll: true});
    }
    const evaluatedPanel = document.getElementById("evaluatedOrders");
    const outcomes = {
        tp: [1, 1, "Verdadeiros positivos"], fn: [1, 0, "Falsos negativos"],
        fp: [0, 1, "Falsos positivos"], tn: [0, 0, "Verdadeiros negativos"]
    };
    let evaluatedRows = [], evaluatedPage = 0, evaluatedModelId;
    const evaluatedPageSize = 10;
    function renderEvaluatedPage() {
        const start = evaluatedPage * evaluatedPageSize;
        document.getElementById("evaluatedRows").innerHTML = evaluatedRows.slice(start, start + evaluatedPageSize)
            .map(row => `<tr><td>${openButton(row)}</td><td>${row.predictions[evaluatedModelId].prediction ? "Alerta de atraso" : "Sem alerta"}</td><td>${real(row)}</td></tr>`).join("");
        document.getElementById("evaluatedPage").textContent = `Página ${evaluatedPage + 1} de ${Math.ceil(evaluatedRows.length / evaluatedPageSize)}`;
        document.getElementById("evaluatedPrev").disabled = evaluatedPage === 0;
        document.getElementById("evaluatedNext").disabled = start + evaluatedPageSize >= evaluatedRows.length;
    }
    document.getElementById("confusionMatrices").addEventListener("click", event => {
        const button = event.target.closest("[data-matrix-model]");
        if (!button) return;
        const [actual, prediction, label] = outcomes[button.dataset.outcome];
        evaluatedModelId = button.dataset.matrixModel;
        evaluatedRows = orders.filter(row => row.actual === actual && row.predictions[evaluatedModelId]?.prediction === prediction);
        evaluatedPage = 0;
        evaluatedPanel.hidden = false;
        const title = document.getElementById("evaluatedTitle");
        title.textContent = `${label} · ${evaluatedRows.length} pedidos`;
        renderEvaluatedPage();
        title.focus();
    });
    matrixControl.querySelector("select").addEventListener("change", () => { evaluatedPanel.hidden = true; });
    document.getElementById("evaluatedPrev").addEventListener("click", () => { evaluatedPage--; renderEvaluatedPage(); });
    document.getElementById("evaluatedNext").addEventListener("click", () => { evaluatedPage++; renderEvaluatedPage(); });
    renderQueue();

    const divergent = orders.filter(row => row.disagreement).sort((a, b) => b.spread - a.spread || a.index - b.index);
    document.getElementById("disagreementCount").textContent = `${divergent.length} casos`;
    document.getElementById("disagreementSummary").innerHTML = card("Decisões divergentes", divergent.length) + card("Decisões unânimes", summary.comparable_count - divergent.length, "Entre pelo menos dois modelos") + card("Sem comparação", summary.total - summary.comparable_count, "Menos de dois classificadores") + card("Maior amplitude", summary.comparable_count ? `${num(Math.max(...orders.filter(row => row.comparable).map(row => row.spread)) * 100)} p.p.` : "—", "Diferença entre probabilidades");
    document.getElementById("agreementGrid").innerHTML = `<table class="analytics-table agreement-table"><caption>Concordância das decisões entre pares</caption><thead><tr><th scope="col">Classificador</th>${models.map(model => `<th scope="col">${E(model.name)}</th>`).join("")}</tr></thead><tbody>${models.map(a => `<tr><th scope="row">${E(a.name)}</th>${models.map(b => {
        if (a.id === b.id) return '<td class="agreement-self">—</td>';
        const pair = data.pairs.find(pair => (pair.a === a.id && pair.b === b.id) || (pair.a === b.id && pair.b === a.id));
        return `<td style="background:hsl(163 28% ${98 - (pair?.agreement || 0) * 18}%)"><strong>${pct(pair?.agreement)}</strong><small>N = ${pair?.compared || 0}</small></td>`;
    }).join("")}</tr>`).join("")}</tbody></table>`;
    let divergenceLimit = 10;
    function renderDivergences() {
        document.querySelector("#disagreementTable thead").innerHTML = `<tr><th scope="col">Pedido</th>${models.map(model => `<th scope="col">${E(model.name)}</th>`).join("")}<th scope="col">Amplitude</th></tr>`;
        document.querySelector("#disagreementTable tbody").innerHTML = divergent.slice(0, divergenceLimit).map(row => `<tr><td>${openButton(row)}</td>${models.map(model => {
            const prediction = row.predictions[model.id];
            return `<td>${prediction ? `<strong>${pct(prediction.probability)}</strong><small class="${prediction.prediction ? "decision-delay" : "decision-safe"}">${prediction.prediction ? "Risco de atraso" : "Abaixo do limiar"}</small>` : "Indisponível"}</td>`;
        }).join("")}<td>${num(row.spread * 100)} p.p.</td></tr>`).join("") || `<tr><td colspan="${models.length + 2}" class="table-empty">Nenhum caso com decisões divergentes entre os classificadores disponíveis.</td></tr>`;
        document.getElementById("moreDivergences").hidden = divergenceLimit >= divergent.length;
    }
    document.getElementById("moreDivergences").addEventListener("click", () => { divergenceLimit += 25; renderDivergences(); });
    document.getElementById("reviewDivergences").addEventListener("click", () => filterQueue(null, "divergent"));
    renderDivergences();
    document.addEventListener("click", event => {
        const button = event.target.closest("[data-open-order]");
        if (!button) return;
        window.openDeliveryOrder(Number(button.dataset.openOrder));
    });
})();
