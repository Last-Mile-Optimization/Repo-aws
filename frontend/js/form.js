// API e frontend podem ser servidos juntos pelo Uvicorn.
// Para frontend em outro servidor, configure window.PREDICT_API_URL antes deste script.
const API_URL = window.PREDICT_API_URL || (location.protocol === "file:" ? "http://127.0.0.1:3000" : location.origin);
const SINGLE_PREDICTION_ROUTE = "/predict";
const BATCH_PREDICTION_ROUTE = "/predict-batch";

const form = document.getElementById("predictionForm");
const volumePreview = document.getElementById("volumePreview");
const loadingOverlay = document.getElementById("loadingOverlay");
const apiStatus = document.getElementById("apiStatus");
const segmentedOptions = document.querySelectorAll(".segmented-option");
const sameCityInput = document.getElementById("sameCity");
const simulationMode = document.getElementById("simulationMode");
const batchPanel = document.getElementById("batchPanel");
const csvFile = document.getElementById("csvFile");
const csvStatus = document.getElementById("csvStatus");
const removeCsv = document.getElementById("removeCsv");
const batchSubmitButton = document.getElementById("batchSubmitButton");
const formStatus = document.getElementById("formStatus");


/* =========================================================
   CÁLCULO AUTOMÁTICO DO VOLUME
   ========================================================= */

function calcVolume() {
    const height = Number(
        document.getElementById("height").value || 0
    );

    const width = Number(
        document.getElementById("width").value || 0
    );

    const length = Number(
        document.getElementById("length").value || 0
    );

    const volume =
        height *
        width *
        length;

    volumePreview.textContent =
        `${volume.toLocaleString(
            "pt-BR",
            {
                maximumFractionDigits: 1
            }
        )} cm³`;

    return volume;
}

function showFormError(message) {
    if (!formStatus) return;
    formStatus.textContent = message;
    formStatus.hidden = false;
}

function clearFormError() {
    if (!formStatus) return;
    formStatus.textContent = "";
    formStatus.hidden = true;
}

function requestError(error, fallback) {
    if (error.name === 'TimeoutError') return 'A análise excedeu o tempo de espera. Tente novamente ou envie um lote menor.';
    if (error instanceof TypeError) return 'Não foi possível conectar à API. Verifique a conexão e tente novamente.';
    return error.message || fallback;
}

function getApiErrorMessage(errorBody, fallback) {
    if (typeof errorBody?.detail === "string") {
        return errorBody.detail;
    }

    if (Array.isArray(errorBody?.detail)) {
        return errorBody.detail
            .map(item => item.msg || "Dados inválidos")
            .join(" ");
    }

    return fallback;
}


["height", "width", "length"].forEach(id => {

    document
        .getElementById(id)
        .addEventListener(
            "input",
            calcVolume
        );

});


/* =========================================================
   CAMPO "MESMA CIDADE"
   ========================================================= */

segmentedOptions.forEach(button => {

    button.addEventListener(
        "click",
        () => {

            segmentedOptions.forEach(option => {
                option.classList.remove("active");
            });

            button.classList.add("active");

            sameCityInput.value =
                button.dataset.value;

        }
    );

});


/* =========================================================
   ALTERNÂNCIA ENTRE PEDIDO ÚNICO E ARQUIVO CSV
   ========================================================= */

simulationMode.addEventListener(
    "click",
    () => {

        const batchMode =
            simulationMode.getAttribute("aria-checked") !== "true";

        simulationMode.setAttribute(
            "aria-checked",
            String(batchMode)
        );

        form.hidden =
            batchMode;

        batchPanel.hidden =
            !batchMode;

        document
            .getElementById("analysisTitle")
            .textContent =
                batchMode
                    ? "Pedidos por CSV"
                    : "Dados do pedido";

        document
            .getElementById("singleModeLabel")
            .classList
            .toggle(
                "active",
                !batchMode
            );

        document
            .getElementById("batchModeLabel")
            .classList
            .toggle(
                "active",
                batchMode
            );

    }
);


/* =========================================================
   SELEÇÃO DO ARQUIVO CSV
   ========================================================= */

let csvSelectionVersion=0;
let selectedCsvInfo=null;
csvFile.addEventListener('change', async () => {
    const version=++csvSelectionVersion;
    const file=csvFile.files[0];
    selectedCsvInfo=null;
    sessionStorage.removeItem('batchPredictionResult');
    csvStatus.classList.remove('csv-error');
    removeCsv.hidden=!file;
    batchSubmitButton.disabled=true;
    if(!file){csvStatus.textContent='Nenhum arquivo selecionado.';return;}
    if(!/\.csv$/i.test(file.name)||file.size===0){
        csvStatus.textContent=file.size===0?'O arquivo está vazio. Selecione um CSV com os pedidos.':'Formato inválido. Selecione um arquivo com extensão .csv.';
        csvStatus.classList.add('csv-error');csvFile.value='';removeCsv.hidden=true;return;
    }
    csvStatus.textContent=`Lendo os pedidos de ${file.name}…`;
    try {
        const info=inspectBatchCsv(await file.text());
        if(version!==csvSelectionVersion)return;
        selectedCsvInfo={file, ...info};
        csvStatus.textContent=`${DeliveryUI.integer(info.order_count)} ${info.order_count===1?'pedido detectado':'pedidos detectados'} em ${file.name} (${DeliveryUI.number(file.size/1024)} KB). Cabeçalho e linhas vazias não entram na contagem.`;
        batchSubmitButton.disabled=false;
    } catch(error) {
        if(version!==csvSelectionVersion)return;
        csvStatus.textContent=error.message||'Não foi possível ler os pedidos do CSV. Selecione o arquivo novamente.';
        csvStatus.classList.add('csv-error');
    }
});
removeCsv.addEventListener('click',()=>{
    csvSelectionVersion++;selectedCsvInfo=null;csvFile.value='';
    csvStatus.textContent='Nenhum arquivo selecionado.';csvStatus.classList.remove('csv-error');
    removeCsv.hidden=true;batchSubmitButton.disabled=true;csvFile.focus();
});
async function saveBatchResult(result,submission) {
    const verified=BatchContract.validateResponse(result,submission);
    await AnalysisStore.save('batchPredictionResult',verified);
}



/* =========================================================
   VERIFICA SE O BACKEND ESTÁ FUNCIONANDO
   ========================================================= */

async function checkApi() {

    try {

        const response =
            await fetch(
                `${API_URL}/health`,
                {
                    signal:
                        AbortSignal.timeout(
                            1800
                        )
                }
            );


        if (!response.ok) {
            throw new Error();
        }


        const health = await response.json();
        const calendar = health.historical_calendar;
        if (calendar) {
            const input=document.getElementById('carrierDatetime');
            input.min=calendar.first_date+'T00:00';input.max=calendar.last_date+'T23:59';
            let hint=document.getElementById('calendarHint');
            if(!hint){hint=document.createElement('p');hint.id='calendarHint';hint.className='fine-print';input.insertAdjacentElement('afterend',hint);input.setAttribute('aria-describedby','calendarHint');}
            hint.textContent=`Referência histórica de coleta: ${calendar.first_date.split('-').reverse().join('/')} a ${calendar.last_date.split('-').reverse().join('/')}. Datas sem calendário salvo são informadas pela API. Para outras datas, envie a tabela preparada com os indicadores originais.`;
        }
        if (!health.model_loaded) throw new Error("Modelo principal indisponível");
        apiStatus.className = "api-status online";
        apiStatus.innerHTML = `<span class="status-dot"></span><span>${health.status === "partial" ? "API conectada • comparadores indisponíveis" : "API conectada"}</span>`;

    }

    catch {

        apiStatus.className =
            "api-status offline";


        apiStatus.innerHTML = `
            <span class="status-dot"></span>
            <span>API indisponível</span>
        `;

    }
}


/* =========================================================
   TELA DE CARREGAMENTO
   ========================================================= */

let loadingTimer=null, loadingFocus=null, isSubmitting=false;
function showLoading(batchMode=false) {
    isSubmitting=true;loadingFocus=document.activeElement;
    loadingOverlay.classList.remove('hidden');
    loadingOverlay.setAttribute('role','dialog');loadingOverlay.setAttribute('aria-modal','true');loadingOverlay.setAttribute('aria-labelledby','loadingTitle');loadingOverlay.tabIndex=-1;
    const title=loadingOverlay.querySelector('h2');title.id='loadingTitle';title.textContent=batchMode?'Analisando o lote…':'Analisando o pedido…';
    loadingOverlay.querySelector('p').textContent='Aguarde enquanto a API prepara os dados e executa os modelos treinados.';
    const steps=loadingOverlay.querySelector('.loading-steps');steps.classList.add('loading-stage');steps.textContent='Processamento em andamento • a duração depende do volume de pedidos.';
    document.querySelector('main').inert=true;document.querySelector('header').inert=true;
    loadingOverlay.focus();
    clearTimeout(loadingTimer);loadingTimer=setTimeout(()=>{steps.textContent='A análise continua em andamento. Mantenha esta página aberta até receber o resultado.';},8000);
}
function hideLoading() {
    clearTimeout(loadingTimer);isSubmitting=false;
    loadingOverlay.classList.add('hidden');document.querySelector('main').inert=false;document.querySelector('header').inert=false;
    loadingFocus?.focus({preventScroll:true});
}
function finishLoading(destination) {
    clearTimeout(loadingTimer);loadingOverlay.querySelector('h2').textContent='Análise concluída';
    loadingOverlay.querySelector('.loading-stage').textContent='Abrindo os resultados…';
    window.location.href=destination;
}

/* =========================================================
   MONTA O JSON QUE SERÁ ENVIADO AO BACKEND
   ========================================================= */

function buildPayload() {

    return {

        purchase_date:
            document
                .getElementById(
                    "purchaseDate"
                )
                .value,


        purchase_time:
            document
                .getElementById(
                    "purchaseTime"
                )
                .value,


        carrier_datetime:
            document
                .getElementById(
                    "carrierDatetime"
                )
                .value,


        estimated_delivery_datetime:
            document
                .getElementById(
                    "estimatedDeliveryDatetime"
                )
                .value,


        price:
            Number(
                document
                    .getElementById(
                        "price"
                    )
                    .value
            ),


        freight_value:
            Number(
                document
                    .getElementById(
                        "freightValue"
                    )
                    .value
            ),


        product_weight_g:
            Number(
                document
                    .getElementById(
                        "weight"
                    )
                    .value
            ),


        height_cm:
            Number(
                document
                    .getElementById(
                        "height"
                    )
                    .value
            ),


        width_cm:
            Number(
                document
                    .getElementById(
                        "width"
                    )
                    .value
            ),


        length_cm:
            Number(
                document
                    .getElementById(
                        "length"
                    )
                    .value
            ),


        distance_km:
            Number(
                document
                    .getElementById(
                        "distance"
                    )
                    .value
            ),


        same_city:
            Number(
                sameCityInput.value
            ),


        customer_city:
            document
                .getElementById(
                    "customerCity"
                )
                .value
                .trim(),


        seller_city:
            document
                .getElementById(
                    "sellerCity"
                )
                .value
                .trim(),


        category_name:
            document
                .getElementById(
                    "categoryName"
                )
                .value
                .trim()

    };
}


form.addEventListener(
    "submit",

    async event => {

        event.preventDefault();
        if (isSubmitting) return;


        const payload =
            buildPayload();

        clearFormError();


        /*
           Exibe a tela:
           "Analisando pedido..."
        */

        showLoading();


        let result;


        try {

            const response = await fetch(`${API_URL}${SINGLE_PREDICTION_ROUTE}`, {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify(payload),
                signal: AbortSignal.timeout(600000)
            });
            if (!response.ok) {
                const body = await response.json().catch(() => ({}));
                throw new Error(getApiErrorMessage(body, `Não foi possível analisar o pedido (HTTP ${response.status}).`));
            }
            result = await response.json();
            if (result.demo_mode) throw new Error("A API precisa retornar uma previsão dos modelos treinados.");
        }


        catch (error) {

            hideLoading();

            showFormError(
                requestError(error, "Não foi possível analisar o pedido. Verifique os dados e a conexão com a API.")
            );

            return;

        }


        /* =================================================
           SALVA O RESULTADO
           ================================================= */

        sessionStorage.setItem(

            "predictionResult",

            JSON.stringify(
                result
            )

        );


        /* =================================================
           ABRE O RESULTADO ASSIM QUE ESTÁ DISPONÍVEL
           ================================================= */

        finishLoading("resultado.html");

    }
);


/* =========================================================
   ENVIO DO ARQUIVO CSV PARA ANÁLISE EM LOTE
   ========================================================= */

batchPanel.addEventListener(
    "submit",

    async event => {

        event.preventDefault();
        if (isSubmitting) return;


        /* =================================================
           RECUPERA O ARQUIVO
           ================================================= */

        const file =
            csvFile.files[0];


        /* =================================================
           VALIDAÇÃO
           ================================================= */

        if (

            !file ||

            !/\.csv$/i.test(
                file.name
            ) ||

            file.size === 0

        ) {

            batchSubmitButton.disabled =
                true;


            csvStatus.textContent =
                "Selecione um arquivo CSV válido antes de iniciar a análise.";


            csvStatus.classList.add(
                "csv-error"
            );


            return;
        }


        /* =================================================
           PREPARA O ARQUIVO PARA ENVIO
           ================================================= */

        const payload =
            new FormData();


        payload.append(
            "file",
            file,
            file.name
        );


        batchSubmitButton.disabled =
            true;


        csvStatus.classList.remove(
            "csv-error"
        );


        /* =================================================
           MOSTRA A MESMA TELA DE CARREGAMENTO

           true = análise em lote
           ================================================= */

        showLoading(true);
        sessionStorage.removeItem('batchPredictionResult');


        try {
            const csvText=await file.text();
            const orderCount=inspectBatchCsv(csvText).order_count;
            const submission={name:file.name,size_bytes:file.size,order_count:orderCount,
                request_id:`${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}-${csvSelectionVersion}`};
            payload.append('expected_rows',String(orderCount));
            payload.append('request_id',submission.request_id);


            const response =
                await fetch(

                    `${API_URL}${BATCH_PREDICTION_ROUTE}`,

                    {

                        method:
                            "POST",
                        signal: AbortSignal.timeout(600000),


                        body:
                            payload

                    }

                );


            /* =============================================
               VERIFICA SE A API RETORNOU ERRO
               ============================================= */

            if (!response.ok) {

                const errorBody =
                    await response
                        .json()
                        .catch(() => ({}));

                throw new Error(

                    getApiErrorMessage(
                        errorBody,
                        `Não foi possível analisar o arquivo (HTTP ${response.status}).`
                    )

                );

            }


            /* =============================================
               RESULTADO DA API
               ============================================= */

            const result =
                await response.json();


            /* =============================================
               SALVA RESULTADO DO LOTE
               ============================================= */

            await saveBatchResult(result,submission);


            /* =============================================
               REDIRECIONAMENTO

               A tela de carregamento permanece
               aparecendo durante esse período.
               ============================================= */

            finishLoading("resultado-lote.html");

        }


        catch (error) {

            /* =============================================
               ERRO AO PROCESSAR O ARQUIVO
               ============================================= */

            csvStatus.textContent =

                requestError(error, "Não foi possível analisar o arquivo. Verifique a conexão com a API.");


            csvStatus.classList.add(
                "csv-error"
            );

        }


        finally {

            /*
               Em caso de sucesso, NÃO escondemos o
               loading, pois ele deve permanecer até
               resultado-lote.html abrir.

               Em caso de erro, voltamos para a tela
               de upload.
            */

            if (
                csvStatus
                    .classList
                    .contains(
                        "csv-error"
                    )
            ) {

                hideLoading();


                batchSubmitButton.disabled =
                    false;

            }

        }

    }
);


/* =========================================================
   INICIALIZAÇÃO
   ========================================================= */

checkApi();


calcVolume();

// Uma análise antiga sem confirmação de origem deve ser refeita com o CSV.
if(new URLSearchParams(location.search).get('batch_error')==='1'){
    if(simulationMode.getAttribute('aria-checked')!=='true')simulationMode.click();
    csvStatus.textContent='A análise anterior não possui confirmação do arquivo enviado. Selecione o CSV novamente para gerar resultados conferidos.';
    csvStatus.classList.add('csv-error');
}
