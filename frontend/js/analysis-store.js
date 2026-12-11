/* Lotes grandes usam o armazenamento local do navegador quando a sessão excede sua cota. */
window.AnalysisStore = (() => {
    let current=null;
    const open = () => new Promise((resolve,reject) => {
        const request=indexedDB.open('predict-delivery-analysis',1);
        request.onupgradeneeded=()=>request.result.createObjectStore('latest');
        request.onsuccess=()=>resolve(request.result);
        request.onerror=()=>reject(new Error('Não foi possível abrir o armazenamento local do lote.'));
    });
    async function transaction(mode,action){
        const db=await open();
        try{return await new Promise((resolve,reject)=>{
            const tx=db.transaction('latest',mode),request=action(tx.objectStore('latest'));
            let value;request.onsuccess=()=>{value=request.result};
            tx.oncomplete=()=>resolve(value);tx.onerror=()=>reject(new Error('Não foi possível armazenar ou recuperar o lote neste navegador.'));tx.onabort=tx.onerror;
        });}finally{db.close();}
    }
    async function save(key,value){
        try{sessionStorage.setItem(key,JSON.stringify(value));current=value;return;}
        catch(error){if(!['QuotaExceededError','NS_ERROR_DOM_QUOTA_REACHED'].includes(error.name))throw error;}
        const token=crypto.randomUUID(),record={token,expires:Date.now()+24*60*60*1000,value};
        await transaction('readwrite',store=>store.put(record,key));
        sessionStorage.setItem(key,JSON.stringify({local_batch_token:token}));current=value;
    }
    async function load(key){
        const stored=JSON.parse(sessionStorage.getItem(key)||'null');
        if(!stored?.local_batch_token){current=stored;return stored;}
        const record=await transaction('readonly',store=>store.get(key));
        if(!record||record.token!==stored.local_batch_token||record.expires<Date.now())throw new Error('Este lote não está mais disponível neste navegador. Envie o CSV novamente.');
        current=record.value;return current;
    }
    return {save,load,get current(){return current;}};
})();
