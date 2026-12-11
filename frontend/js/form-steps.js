/* Quatro etapas sem perder valores; a validação revela o campo antes de focá-lo. */
(() => {
    const form=document.getElementById('predictionForm');if(!form)return;
    const steps=[...form.querySelectorAll(':scope > .form-section')];
    const names=['Compra','Coleta','Produto','Entrega'];let current=0;
    const nav=document.createElement('div');nav.className='form-stepper';nav.setAttribute('role','tablist');nav.setAttribute('aria-label','Etapas do pedido');
    nav.innerHTML=steps.map((s,i)=>`<button type="button" role="tab" id="step-tab-${i}" aria-controls="form-step-${i}" aria-selected="${!i}" tabindex="${i?-1:0}"><span class="step-number" aria-hidden="true">${i+1}</span><span>${names[i]}</span></button>`).join('');
    steps[0].before(nav);
    const actions=document.createElement('div');actions.className='step-actions';actions.innerHTML='<button type="button" class="button ghost compact" id="formPrev">← Voltar</button><span id="formStepLabel" role="status"></span><button type="button" class="button primary compact" id="formNext">Continuar →</button>';
    steps.at(-1).after(actions);
    const submit=form.querySelector('.submit-row'),preview=form.querySelector('.technical-details');
    function show(index, focus=false) {
        current=index;
        steps.forEach((s,i)=>{s.id=`form-step-${i}`;s.setAttribute('role','tabpanel');s.setAttribute('aria-labelledby',`step-tab-${i}`);s.hidden=i!==index;});
        nav.querySelectorAll('button').forEach((b,i)=>{b.setAttribute('aria-selected',String(i===index));b.tabIndex=i===index?0:-1;b.classList.toggle('is-complete',i<index&&[...steps[i].querySelectorAll('input')].every(f=>f.checkValidity()));});
        document.getElementById('formPrev').hidden=index===0;document.getElementById('formNext').hidden=index===steps.length-1;
        document.getElementById('formStepLabel').textContent=`Etapa ${index+1} de ${steps.length}`;
        submit.hidden=index!==steps.length-1;if(preview)preview.hidden=index!==steps.length-1;
        if(focus)nav.querySelectorAll('button')[index].focus();
    }
    function validateStep(index){const invalid=[...steps[index].querySelectorAll('input,select')].find(field=>!field.checkValidity());if(invalid){show(index);invalid.reportValidity();return false;}return true;}
    function move(index){if(index>current){for(let i=0;i<index;i++)if(!validateStep(i))return;}show(index,true);}
    nav.querySelectorAll('button').forEach((b,i)=>{b.addEventListener('click',()=>move(i));b.addEventListener('keydown',e=>{let n;if(e.key==='ArrowRight')n=Math.min(steps.length-1,i+1);if(e.key==='ArrowLeft')n=Math.max(0,i-1);if(e.key==='Home')n=0;if(e.key==='End')n=steps.length-1;if(n!==undefined){e.preventDefault();move(n);}});});
    document.getElementById('formNext').addEventListener('click',()=>move(current+1));document.getElementById('formPrev').addEventListener('click',()=>show(current-1,true));
    form.addEventListener('submit',event=>{if(current<steps.length-1){event.preventDefault();event.stopImmediatePropagation();move(current+1);return;}for(let i=0;i<steps.length;i++){if(!validateStep(i)){event.preventDefault();event.stopImmediatePropagation();return;}}},true);
    show(0);
})();
