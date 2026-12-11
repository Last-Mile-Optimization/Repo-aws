/* Descarta análises de versões anteriores após uma alteração do conjunto de modelos. */
(() => {
    const release = '20261210-modelos-treinados';
    if (sessionStorage.getItem('predictDeliveryRelease') !== release) {
        sessionStorage.removeItem('predictionResult');
        sessionStorage.removeItem('batchPredictionResult');
        sessionStorage.setItem('predictDeliveryRelease', release);
    }
})();
/* Convenções de apresentação: valores ausentes nunca se tornam zero. */
window.DeliveryUI = (() => {
    const finite = x => x !== null && x !== undefined && x !== '' && Number.isFinite(Number(x));
    const number = (x, digits = 1) => finite(x) ? Number(x).toLocaleString('pt-BR', {minimumFractionDigits: digits, maximumFractionDigits: digits}) : '—';
    const integer = x => number(x, 0);
    const percent = x => finite(x) ? `${number(Number(x) * 100)}%` : '—';
    const escape = x => String(x ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
    const glossary = [
        ['XGBoost', 'Extreme Gradient Boosting', 'Combina árvores em sequência para corrigir erros anteriores.'],
        ['MLP', 'Multilayer Perceptron • perceptron multicamadas', 'Rede neural que aprende relações entre as características do pedido e o atraso.'],
        ['Árvore de Decisão', 'Regras organizadas em uma árvore', 'Classificador principal do sistema. Separa pedidos por regras aprendidas durante o treino para estimar a probabilidade de atraso.'],
        ['Machine Learning / TCC', 'Aprendizado de máquina / trabalho de conclusão de curso', 'Aprendizado de máquina usa dados para ajustar modelos. Este sistema é parte de um trabalho de conclusão de curso.'],
        ['Random Forest', 'Floresta aleatória', 'Combina várias árvores de decisão para estimar o risco de atraso.'],
        ['VP / VN', 'Verdadeiro positivo / verdadeiro negativo', 'VP: atraso real identificado. VN: pedido realmente no prazo classificado sem alerta.'],
        ['FP / FN', 'Falso positivo / falso negativo', 'FP: alerta de atraso para um pedido que chegou no prazo. FN: atraso real que o classificador não identificou.'],
        ['Precisão', 'Qualidade dos alertas', 'Entre os pedidos sinalizados, qual proporção realmente atrasou?'],
        ['Recall', 'Sensibilidade • cobertura dos atrasos', 'Entre todos os atrasos reais, qual proporção o modelo identificou?'],
        ['F1', 'F1-score • medida F1', 'Média harmônica entre precisão e recall. Ajuda a avaliar o equilíbrio entre identificar atrasos e emitir alertas corretos.'],
        ['Acurácia', 'Proporção total de acertos', 'Inclui acertos das duas classes. Pode ser alta mesmo quando poucos atrasos são identificados.'],
        ['Limiar', 'Ponto de corte para emitir um alerta', 'Probabilidade igual ou superior a esse valor gera um alerta. Cada classificador mantém seu próprio limiar treinado.'],
        ['p.p.', 'Pontos percentuais', 'Diferença entre porcentagens: de 20% para 30% são 10 pontos percentuais.'],
        ['CSV / PDF', 'Comma-Separated Values / Portable Document Format', 'CSV organiza os dados em tabela. PDF preserva a apresentação do relatório para leitura e compartilhamento.'],
        ['API', 'Application Programming Interface • interface de programação', 'Serviço que recebe os dados, executa os modelos treinados e gera os relatórios.'],
        ['Padronização / encoding', 'Ajuste de escala / codificação de categorias', 'Prepara números e categorias no formato esperado por cada modelo, usando os parâmetros salvos no treinamento.'],
        ['N / suporte', 'Número de observações que sustentam um indicador', 'N considera apenas pedidos com resultado observado e modelo disponível. Precisão usa os alertas avaliáveis; recall usa os atrasos reais.'],
        ['Classe positiva', 'Evento que se deseja identificar', 'Neste sistema, a classe positiva é atraso (1). Entrega no prazo é a classe negativa (0).'],
        ['Desbalanceamento', 'Proporções diferentes entre as classes', 'Quando uma classe domina a amostra, a acurácia pode parecer alta mesmo que a outra classe seja pouco identificada.'],
        ['Calibração', 'Correspondência entre probabilidade e frequência observada', 'Uma probabilidade estimada só pode ser lida como frequência esperada após avaliar essa correspondência em dados representativos.'],
        ['Baseline', 'Referência de comparação', 'A referência majoritária mostra a acurácia obtida ao escolher sempre a classe mais frequente do lote. Não é um novo modelo treinado.'],
        ['Validação temporal', 'Avaliação que respeita a ordem dos eventos', 'Separa períodos de treino e de avaliação para aproximar o cenário de prever eventos futuros a partir de dados anteriores.'],
        ['Vazamento de dados', 'Uso indevido de informação da avaliação no aprendizado', 'Pode ocorrer ao ajustar escalas, categorias ou parâmetros com dados que deveriam estar reservados para validação ou teste.'],
        ['Imputação / scaler', 'Preenchimento de ausências / ajuste de escala', 'Aplicam parâmetros aprendidos no treino, como medianas e médias. Cada artefato mantém sua própria preparação.'],
        ['Artefato', 'Arquivo que armazena o modelo e sua preparação', 'Os arquivos PKL do projeto guardam modelos, colunas, transformações e metadados necessários para a inferência.'],
        ['Log-odds', 'Logaritmo da razão de chances', 'Escala das contribuições locais do XGBoost. As barras são normalizadas para comparação visual; não somam diretamente a probabilidade.']
    ];
    // Símbolos redundantes com as cores: identidade legível também sem distinguir tons.
    const symbols = ['●', '◆', '■', '▲', '✚', '⬟'];
    const marker = (x, y, kind, attrs = '', size = 5) => {
        const k = ((kind % 4) + 4) % 4;
        if (k === 1) return `<path d="M ${x} ${y-size-1} l ${size+1} ${size+1} l -${size+1} ${size+1} l -${size+1} -${size+1} Z" ${attrs}/>`;
        if (k === 2) return `<path d="M ${x} ${y-size-1} l ${size+1} ${2*size+2} h -${2*size+2} Z" ${attrs}/>`;
        if (k === 3) return `<path d="M ${x-size} ${y-size} l ${size*2} ${size*2} M ${x+size} ${y-size} l -${size*2} ${size*2}" fill="none" stroke-width="2.5" ${attrs}/>`;
        return `<circle cx="${x}" cy="${y}" r="${size}" ${attrs}/>`;
    };
    function mountGlossary() {
        const dialog = document.createElement('dialog');
        dialog.id = 'glossaryDialog'; dialog.className = 'app-dialog glossary-dialog';
        dialog.setAttribute('aria-labelledby', 'glossaryTitle');
        dialog.innerHTML = `<div class="dialog-heading"><div><span class="eyebrow">Ajuda durante a análise</span><h2 id="glossaryTitle">Siglas e conceitos</h2></div><button type="button" class="icon-button" data-close-dialog aria-label="Fechar glossário">✕</button></div><div class="dialog-scroll"><label class="search-label">Buscar um termo<input type="search" id="glossarySearch" placeholder="Ex.: XGBoost, precisão, recall" autocomplete="off"></label><div id="glossaryList"></div></div>`;
        document.body.append(dialog);
        const render = () => {
            const q = normalize(dialog.querySelector('input').value);
            const list = glossary.filter(row => normalize(row.join(' ')).includes(q));
            dialog.querySelector('#glossaryList').innerHTML = list.map(([term, full, meaning]) => `<article class="glossary-entry"><h3>${escape(term)}</h3><strong>${escape(full)}</strong><p>${escape(meaning)}</p></article>`).join('') || '<p class="empty-state">Nenhum termo encontrado. Tente outra palavra.</p>';
        };
        dialog.querySelector('input').addEventListener('input', render); render();
        document.addEventListener('click', event => {
            if (event.target.closest('[data-glossary]')) { if (!dialog.open) dialog.showModal(); }
            if (event.target.closest('[data-close-dialog]')) event.target.closest('dialog')?.close();
        });
        dialog.addEventListener('keydown', event => {if(event.key==='Escape'){event.preventDefault();event.stopPropagation();dialog.close();}});
        dialog.addEventListener('click', event => { if (event.target === dialog) { const r=dialog.getBoundingClientRect(); if (event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom) dialog.close(); } });
    }
    const normalize = x => String(x ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    document.addEventListener('DOMContentLoaded', mountGlossary);
    return {number, integer, percent, escape, marker, symbols, glossary, normalize};
})();
