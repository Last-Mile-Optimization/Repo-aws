/* Lista paginada e detalhes sob demanda: um único pedido aberto por vez. */
const savedBatch=window.AnalysisStore?.current || JSON.parse(sessionStorage.getItem('batchPredictionResult')||'null');
const batchResult=BatchContract.validStored(savedBatch)?savedBatch:null;
if(savedBatch&&!batchResult){sessionStorage.removeItem('batchPredictionResult');document.querySelector('main').hidden=true;location.replace('index.html?batch_error=1');}
const results=batchResult?.resultados||batchResult?.results||[];
// Todos os painéis usam os itens deste lote, sem reaproveitar totais pré-calculados.
const batchAnalytics=DeliveryAnalytics.analyze(results);
if(!batchResult&&!savedBatch) location.replace('index.html');
if(batchResult){
    const D=DeliveryUI,M=ModelUI,E=D.escape;
    document.getElementById('batchAnalysisId').textContent=batchResult.analysis_id||'—';
    document.getElementById('batchModeTag').textContent='Modelos treinados';
    document.getElementById('batchDescription').textContent=`${D.integer(results.length)} pedidos processados a partir do arquivo informado.${batchResult.source_file?.name ? ` Arquivo: ${batchResult.source_file.name}.` : ""} Use os painéis para avaliar o lote e inspecionar cada pedido.`;
    if(batchResult.source_file){
        const proof=document.createElement('p');proof.className='result-mode-note';proof.id='batchReceipt';
        proof.textContent=`✓ Quantidade conferida: ${D.integer(batchResult.source_file.order_count)} pedidos no CSV e ${D.integer(results.length)} resultados nesta análise.`;
        document.querySelector('.result-header').after(proof);
    }
    const stats=new Map();
    results.forEach(r=>(r.models||[]).forEach(m=>{const t=stats.get(m.id||m.name)||{...m,total:0,delayed:0,sum:0};t.total++;t.delayed+=Number(Boolean(m.prediction));t.sum+=m.probability;stats.set(m.id||m.name,t);}));
    document.getElementById('batchSummary').innerHTML=M.unavailable(batchResult.unavailable_models)+[...stats.values()].map(m=>`<section class="model-summary-block ${M.modelClass(m)}"><div class="model-summary-heading"><span>Classificador de atraso</span><h3>${E(m.name)}</h3></div><div class="model-summary-metrics"><article class="model-summary-metric"><span>Analisados</span><strong>${D.integer(m.total)}</strong></article><article class="model-summary-metric delay"><span>Com risco de atraso</span><strong>${D.integer(m.delayed)}</strong></article><article class="model-summary-metric ontime"><span>Abaixo do limiar</span><strong>${D.integer(m.total-m.delayed)}</strong></article><article class="model-summary-metric"><span>Probabilidade média</span><strong>${D.percent(m.sum/m.total)}</strong></article></div></section>`).join('');
    const dialog=document.getElementById('orderDialog');let previousFocus=null;
    const rawLabels={purchase_date:'Data da compra',purchase_time:'Hora da compra',carrier_datetime:'Coleta pela transportadora',estimated_delivery_datetime:'Entrega estimada',price:'Valor do produto (R$)',freight_value:'Frete (R$)',product_weight_g:'Peso (g)',volume_cm3:'Volume (cm³)',height_cm:'Altura (cm)',width_cm:'Largura (cm)',length_cm:'Comprimento (cm)',distance_km:'Distância (km)',customer_city:'Cidade de destino',seller_city:'Cidade de origem',category_name:'Categoria',same_city:'Mesma cidade'};
    window.openDeliveryOrder=index=>{
        const r=results[index];if(!r)return;
        if(!dialog.open)previousFocus=document.activeElement;
        document.getElementById('orderDialogTitle').textContent=`Pedido #${r.pedido_id??index+1}`;
        document.getElementById('orderDialogContext').textContent=`Análise com modelos treinados • posição ${index+1} no arquivo`;
        const p=Number(r.probability),primary=(r.models||[]).find(m=>m.id==='decision_tree'),threshold=primary?.decision_threshold??.35;
        const advice=M.recommendation(p,threshold),a=DeliveryAnalytics.analyze([r]).orders[0];
        const nav=[['summary','Diagnóstico'],['models','Modelos'],['factors','Explicações'],['input','Dados']];
        document.getElementById('orderDialogBody').innerHTML=`<div class="subtabs" role="tablist" aria-label="Detalhes do pedido">${nav.map(([id,title],i)=>`<button type="button" id="order-tab-${id}" role="tab" aria-controls="order-view-${id}" aria-selected="${!i}" tabindex="${i?-1:0}" data-order-tab="${id}">${title}</button>`).join('')}</div>
+           <div id="pedido-${index+1}" class="order-detail"><div id="order-view-summary" data-order-view="summary" role="tabpanel" aria-labelledby="order-tab-summary" tabindex="0"><div class="result-grid"><article class="result-card prediction-card ${r.prediction?'delay':'ontime'}"><span class="eyebrow">Decisão principal • Árvore de Decisão</span><div class="prediction-badge">${r.prediction?'▲ Risco de atraso':'● Abaixo do limiar'}</div><h2>${D.percent(p)}</h2><p>Probabilidade de atraso • limiar ${D.percent(threshold)}</p><p class="fine-print">Probabilidade e limiar são saídas do modelo; o desfecho observado pode ser diferente.</p></article><article class="result-card"><span class="eyebrow">Acompanhamento</span><h2>${E(advice.title)}</h2><p class="panel-description">${E(advice.text)}</p></article></div><div class="consensus-banner ${a.disagreement?'split':''}"><strong>${a.disagreement?'⇄ Decisões divergentes':'✓ Comparação dos classificadores'}</strong><p>${a.votes} de ${a.voter_count} classificadores indicam risco. A decisão principal permanece com a Árvore de Decisão.</p></div></div>
+           <div id="order-view-models" data-order-view="models" role="tabpanel" aria-labelledby="order-tab-models" tabindex="0" hidden><section class="panel"><h2>Probabilidades e limiares</h2><p class="panel-description">Cada modelo calcula uma probabilidade e aplica seu próprio ponto de corte.</p>${M.probabilityRows(r.models||[])}</section></div>
+           <div id="order-view-factors" data-order-view="factors" role="tabpanel" aria-labelledby="order-tab-factors" tabindex="0" hidden><section class="panel"><h2>Fatores associados à previsão do modelo</h2>${M.factorExplorer(r,'orderFactors')}</section></div>
+           <div id="order-view-input" data-order-view="input" role="tabpanel" aria-labelledby="order-tab-input" tabindex="0" hidden><section class="panel"><h2>Dados recebidos</h2><p class="panel-description">Valores de entrada deste pedido, antes da preparação específica de cada modelo.</p><dl class="input-data-grid">${Object.entries(r.input||{}).map(([k,v])=>`<div><dt>${E(rawLabels[k]||k)}</dt><dd>${E(k==='same_city'?(Number(v)?'Sim':'Não'):typeof v==='number'?D.number(v,['price','freight_value'].includes(k)?2:1):v)}</dd></div>`).join('')}</dl></section></div></div>`.replace(/^\+/gm,'');
        const tabs=[...dialog.querySelectorAll('[data-order-tab]')];
        function activate(button){tabs.forEach(t=>{const on=t===button;t.setAttribute('aria-selected',String(on));t.tabIndex=on?0:-1;});dialog.querySelectorAll('[data-order-view]').forEach(v=>v.hidden=v.dataset.orderView!==button.dataset.orderTab);dialog.querySelector('.dialog-scroll').scrollTop=0;}
        tabs.forEach((b,i)=>{b.addEventListener('click',()=>activate(b));b.addEventListener('keydown',e=>{let n;if(e.key==='ArrowRight')n=(i+1)%tabs.length;if(e.key==='ArrowLeft')n=(i-1+tabs.length)%tabs.length;if(e.key==='Home')n=0;if(e.key==='End')n=tabs.length-1;if(n!==undefined){e.preventDefault();activate(tabs[n]);tabs[n].focus();}});});
        if(!dialog.open)dialog.showModal();dialog.querySelector('[data-close-dialog]').focus();
    };
    dialog.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();event.stopPropagation();dialog.close();}});
    dialog.addEventListener('close',()=>{previousFocus?.focus({preventScroll:true});});
    dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close();}});
    let page=1;const size=12,search=document.getElementById('orderSearch');
    function render(){
        const query=D.normalize(search.value).replace(/^#/,'');
        const items=results.map((r,index)=>({r,index})).filter(({r,index})=>D.normalize(`${r.pedido_id??index+1} ${r.input?.seller_city||''} ${r.input?.customer_city||''} ${r.input?.category_name||''}`).includes(query));
        const pages=Math.max(1,Math.ceil(items.length/size));page=Math.min(page,pages);
        document.getElementById('orderListCount').textContent=`${D.integer(items.length)} de ${D.integer(results.length)} pedidos`;
        document.getElementById('batchResults').innerHTML=items.slice((page-1)*size,page*size).map(({r,index})=>`<button type="button" class="order-tile" data-open-order="${index}" aria-label="Abrir pedido ${E(r.pedido_id??index+1)}"><div class="order-tile-heading"><strong>Pedido #${E(r.pedido_id??index+1)}</strong><span class="decision-pill ${r.prediction?'risk':''}">${r.prediction?'▲ Risco de atraso':'● Abaixo do limiar'}</span></div><p>${E(r.input?.seller_city||'Origem não informada')} → ${E(r.input?.customer_city||'Destino não informado')}</p><span class="order-risk">${D.percent(r.probability)}</span> <small>risco da Árvore</small><p>${E(r.input?.category_name||'Categoria não informada')} · Ver detalhes →</p></button>`).join('')||'<p class="empty-state">Nenhum pedido encontrado. Tente outro número, cidade ou categoria.</p>';
        document.getElementById('ordersPageLabel').textContent=`Página ${page} de ${pages} • até ${size} pedidos por página`;
        document.getElementById('ordersPrev').disabled=page===1;document.getElementById('ordersNext').disabled=page>=pages;
    }
    search.addEventListener('input',()=>{page=1;render();});document.getElementById('ordersPrev').addEventListener('click',()=>{page--;render();});document.getElementById('ordersNext').addEventListener('click',()=>{page++;render();});render();
}
