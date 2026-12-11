/* O total lido no arquivo é conferido contra a resposta do mesmo envio. */
window.BatchContract = (() => {
    const rowsOf = result => result?.resultados || result?.results;
    function validateResponse(result, submission) {
        const rows=rowsOf(result), n=submission.order_count;
        if(!Array.isArray(rows)||rows.length!==n||result.total!==n)
            throw new Error(`O CSV selecionado contém ${n} pedidos, mas a resposta trouxe ${Array.isArray(rows)?rows.length:'nenhuma lista de'} resultados (total informado: ${result?.total??'ausente'}). Nenhum resultado anterior será usado. Tente enviar o arquivo novamente.`);
        const receipt=result.input_receipt;
        if(!receipt||receipt.schema_version!==1)
            throw new Error('A API está sem a confirmação de leitura do CSV. Atualize o backend e o frontend juntos, reinicie a API e recarregue a página.');
        if(receipt.request_id!==submission.request_id||receipt.file_name!==submission.name||receipt.size_bytes!==submission.size_bytes||receipt.rows!==n||receipt.mode!=='api'||result.demo_mode)
            throw new Error('A resposta não corresponde ao CSV deste envio. Ela foi descartada para evitar mostrar uma análise de outro arquivo. Envie o CSV novamente.');
        if(!/^[a-f0-9]{64}$/.test(receipt.sha256||''))
            throw new Error('A API não confirmou a identificação do arquivo recebido. Reinicie a API atualizada e tente novamente.');
        return {...result,source_file:{name:submission.name,order_count:n,size_bytes:submission.size_bytes,request_id:submission.request_id}};
    }
    function validStored(result) {
        if(!result?.source_file)return false;
        try {validateResponse(result,result.source_file);return true;} catch{return false;}
    }
    return {validateResponse,validStored};
})();
