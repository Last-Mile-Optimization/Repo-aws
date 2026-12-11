(() => {
    if (!result) return;
    const row = DeliveryAnalytics.analyze([result]).orders[0];
    const text = !row.comparable ? "Comparação indisponível: menos de dois classificadores carregados."
        : row.disagreement ? `${row.votes} de ${row.voter_count} classificadores indicam risco de atraso. As decisões divergem: consulte o comparativo antes de definir o acompanhamento.`
        : `Os ${row.voter_count} classificadores concordam na decisão de ${row.votes ? "risco de atraso" : "probabilidade abaixo dos respectivos limiares"}. Consenso não garante acerto.`;
    document.getElementById("individualConsensus").innerHTML = `<div class="consensus-banner ${row.disagreement ? "split" : ""}"><strong>${row.disagreement ? "Decisões divergentes" : "Concordância entre modelos"}</strong><p>${ModelUI.escape(text)} A decisão principal permanece sendo a da Árvore de Decisão.</p></div>`;
})();
