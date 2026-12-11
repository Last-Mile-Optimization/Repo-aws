/* Abas com histórico, links diretos e teclado; dados e filtros ficam montados. */
(() => {
    const root = document.querySelector('[data-workspace]');
    if (!root) return;
    const tabs = [...root.querySelectorAll(':scope > .workspace-tabs [role="tab"]')];
    const panels = [...root.querySelectorAll(':scope > .workspace-content > [role="tabpanel"]')];
    const live = document.getElementById('workspaceStatus');
    function select(id, {focus = false, history = true} = {}) {
        const tab = tabs.find(t => t.getAttribute('aria-controls') === id);
        if (!tab) return false;
        tabs.forEach(t => {const on=t===tab;t.setAttribute('aria-selected',String(on));t.tabIndex=on?0:-1;});
        panels.forEach(p => {p.hidden=p.id!==id;});
        if (history && location.hash !== `#${id}`) window.history.pushState(null, '', `#${id}`);
        if (focus) tab.focus({preventScroll:true});
        if (live) live.textContent = `Painel: ${tab.dataset.label || tab.textContent.trim()}`;
        window.dispatchEvent(new CustomEvent('workspacechange', {detail:id}));
        return true;
    }
    tabs.forEach((tab, index) => {
        tab.addEventListener('click', () => select(tab.getAttribute('aria-controls')));
        tab.addEventListener('keydown', event => {
            let next;
            if (['ArrowRight','ArrowDown'].includes(event.key)) next=(index+1)%tabs.length;
            if (['ArrowLeft','ArrowUp'].includes(event.key)) next=(index-1+tabs.length)%tabs.length;
            if (event.key==='Home') next=0;
            if (event.key==='End') next=tabs.length-1;
            if (next!==undefined) {event.preventDefault();select(tabs[next].getAttribute('aria-controls'), {focus:true});}
        });
    });
    document.addEventListener('click', event => {
        const action=event.target.closest('[data-panel-link], a[href^="#"]');
        if (!action) return;
        const id=action.dataset.panelLink || action.getAttribute('href').slice(1);
        if (select(id)) {event.preventDefault();document.getElementById(id).focus({preventScroll:true});}
    });
    const fromHash = () => {
        const id=location.hash.slice(1);
        // Compatibilidade com links diretos para os painéis.
        const sub=document.getElementById(id);
        const parent=sub?.closest('.workspace-content > [role="tabpanel"]');
        if (!select(parent?.id || id, {history:false})) select(panels[0].id, {history:false});
        if (sub?.matches('[data-subpanel]')) sub.closest('[data-subtabs]')?.querySelector(`[aria-controls="${id}"]`)?.click();
    };
    window.addEventListener('popstate',fromHash); window.addEventListener('hashchange',fromHash);
    window.AnalysisWorkspace={select};
    // Subpainéis: uma visualização ou modelo de cada vez.
    document.querySelectorAll('[data-subtabs]').forEach(group => {
        const buttons=[...group.querySelectorAll(':scope > [role="tablist"] > [role="tab"]')];
        if (!buttons.length) return;
        function activate(button) {
            buttons.forEach(b => {const active=b===button;b.setAttribute('aria-selected',String(active));b.tabIndex=active?0:-1;document.getElementById(b.getAttribute('aria-controls')).hidden=!active;});
        }
        buttons.forEach((b,i) => {
            b.addEventListener('click',()=>activate(b));
            b.addEventListener('keydown',e=>{let n;if(e.key==='ArrowRight')n=(i+1)%buttons.length;if(e.key==='ArrowLeft')n=(i-1+buttons.length)%buttons.length;if(e.key==='Home')n=0;if(e.key==='End')n=buttons.length-1;if(n!==undefined){e.preventDefault();activate(buttons[n]);buttons[n].focus();}});
        });
        activate(buttons[0]);
    });
    fromHash();
})();
