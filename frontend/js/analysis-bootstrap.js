/* Carrega o lote antes dos scripts que montam os painéis. */
(async () => {
    const status=document.getElementById('workspaceStatus');
    try{
        if(status)status.textContent='Carregando os resultados do lote…';
        await AnalysisStore.load('batchPredictionResult');
        for(const node of document.querySelectorAll('script[data-analysis-src]')){
            await new Promise((resolve,reject)=>{
                const script=document.createElement('script');script.src=node.dataset.analysisSrc;
                script.onload=resolve;script.onerror=()=>reject(new Error('Não foi possível carregar um componente da análise. Recarregue a página.'));
                document.body.append(script);
            });
        }
    }catch(error){
        if(status){status.className='export-status state-error';status.textContent=error.message;}
        document.querySelector('.result-header')?.insertAdjacentHTML('afterend','<p class="model-unavailable" role="alert">'+DeliveryUI.escape(error.message)+' <a href="index.html">Voltar para uma nova análise</a></p>');
    }
})();
