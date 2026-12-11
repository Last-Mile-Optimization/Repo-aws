/* Contexto científico e descrições. Não altera previsões ou limiares. */
window.DeliveryResearch = (() => {
    const models = {
        xgboost: {full:'Extreme Gradient Boosting', role:'Classificador comparador', principle:'Combina árvores em sequência para corrigir erros de previsão.', note:'O XGBoost usa o limiar próprio salvo no artefato V4 SMOTENC.'},
        mlp: {full:'Multilayer Perceptron · rede neural multicamadas', role:'Classificador comparador', principle:'Aprende relações entre as variáveis por meio de camadas de neurônios artificiais.', note:'A explicação local usa sensibilidade à média de treino, e não uma atribuição causal.'},
        random_forest: {full:'Random Forest · floresta aleatória', role:'Classificador comparador', principle:'Agrega as previsões de várias árvores construídas durante o treinamento.', note:'As contribuições acompanham as mudanças de probabilidade nos caminhos das árvores.'},
        decision_tree: {full:'Árvore de Decisão', role:'Classificação principal', principle:'Percorre regras de separação aprendidas no treino até chegar à previsão.', note:'A simplicidade das regras não elimina falsos positivos ou falsos negativos.'},
    };
    function modelInfo(model) {
        if(models[model?.id])return models[model.id];
        const s=String(model?.name||'').toLowerCase();
        const id=/xgboost/.test(s)?'xgboost':/mlp/.test(s)?'mlp':/forest/.test(s)?'random_forest':/árvore|arvore|decision/.test(s)?'decision_tree':null;
        return models[id]||{full:model?.name||'Modelo',role:'Modelo disponível',principle:'Consulte o método informado nesta análise.',note:''};
    }
    function profile(results) {
        const observed=results.filter(r=>r.resultado_real===0||r.resultado_real===1);
        const delayed=observed.filter(r=>r.resultado_real===1).length;
        const dates=results.map(r=>String(r.input?.carrier_datetime||'').slice(0,10)).filter(s=>/^\d{4}-\d{2}-\d{2}$/.test(s)).sort();
        return {total:results.length,labeled:observed.length,delayed,onTime:observed.length-delayed,missing:results.length-observed.length,
            coverage:results.length?observed.length/results.length:null,rate:observed.length?delayed/observed.length:null,
            majorityAccuracy:observed.length?Math.max(delayed,observed.length-delayed)/observed.length:null,
            cities:new Set(results.map(r=>r.input?.customer_city).filter(Boolean)).size,categories:new Set(results.map(r=>r.input?.category_name).filter(Boolean)).size,
            firstDate:dates[0]||null,lastDate:dates.at(-1)||null};
    }
    const dateLabel=s=>s?s.split('-').reverse().join('/'):'Não informado';
    function support(m,metric) {
        const {tp,tn,fp,fn}=m;
        const pairs={precision:[tp,tp+fp,'alertas com resultado conhecido'],recall:[tp,tp+fn,'atrasos observados'],accuracy:[tp+tn,m.labeled_count,'pedidos avaliáveis'],f1:[2*tp,2*tp+fp+fn,'2×VP + FP + FN']};
        const [num,den,label]=pairs[metric]||pairs.f1;
        return {num,den,label,text:metric==='f1'?`VP ${tp} · FP ${fp} · FN ${fn}`:`${num} / ${den} ${label}`};
    }
    function ticks(min,max,count=5,integer=false) {
        const values=Array.from({length:count+1},(_,i)=>min+(max-min)*i/count).map(x=>integer?Math.round(x):x);
        return [...new Set(values)];
    }
    return {models,modelInfo,profile,dateLabel,support,ticks};
})();
