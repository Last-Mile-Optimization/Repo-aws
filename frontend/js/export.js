/* Ambos os formatos exportam a análise integral, independentemente dos filtros. */
(() => {
    const isBatch = Boolean(document.getElementById("batchResults"));
    const payload = isBatch
        ? batchResult && {analysis_id: batchResult.analysis_id, resultados: batchResult.resultados}
        : result && {analysis_id: result.analysis_id, resultados: [{...result, pedido_id: 1}]};
    const controls = document.querySelectorAll("[data-export]");
    const status = document.getElementById("exportStatus");
    let busy=false;
    controls.forEach(button => button.addEventListener("click", async () => {
        const format = button.dataset.export;
        if (!payload?.resultados?.length || busy) return;
        busy=true; status.className="export-status state-loading";
        const original=button.innerHTML;button.innerHTML=`<span class="inline-spinner" aria-hidden="true"></span> Gerando ${format.toUpperCase()}…`;button.setAttribute("aria-busy","true");
        controls.forEach(control => { control.disabled = true; });
        status.textContent = `Preparando ${format.toUpperCase()} da análise integral…`;
        try {
            const api = window.PREDICT_API_URL || (location.protocol === "file:" ? "http://127.0.0.1:3000" : location.origin);
            const response = await fetch(`${api}/reports/${format}`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload), signal: AbortSignal.timeout(120000)});
            if (!response.ok) {
                const data = await response.json().catch(() => ({}));
                throw new Error(typeof data.detail === "string" ? data.detail : `Não foi possível gerar o relatório (HTTP ${response.status}).`);
            }
            const blob = await response.blob();
            const objectUrl = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = objectUrl;
            link.download = `predict-delivery-${String(payload.analysis_id || "analise").replace(/[^a-z0-9_-]/gi, "_")}.${format}`;
            document.body.append(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
            status.className="export-status state-success";
            status.textContent = `${format.toUpperCase()} gerado com ${payload.resultados.length} pedido(s).`;
        } catch (error) {
            status.className="export-status state-error";
            status.textContent = `${error.message} Verifique a conexão com a API.`;
        } finally {
            busy=false;button.innerHTML=original;button.removeAttribute("aria-busy");
            controls.forEach(control => { control.disabled = false; });
        }
    }));
})();
