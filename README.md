# Predict Delivery — TCC

Aplicação FastAPI com frontend HTML, CSS e JavaScript para analisar risco de atraso na coleta pela transportadora. A Árvore de Decisão fornece a decisão principal. Os outros classificadores permitem comparação.

## Executar

Requer Python 3.12. As versões utilizadas na validação estão fixadas em `requirements.txt`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.api:app --host 127.0.0.1 --port 3000
```

No PowerShell do Windows, execute na pasta do projeto:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api.api:app --port 3000
```

Abra `http://127.0.0.1:3000`. A aplicação usa os quatro modelos treinados para os pedidos individuais e em lote. Backend e frontend são servidos juntos. Para frontend separado, configure `window.PREDICT_API_URL` antes dos scripts da página.

## Modelos ativos nesta entrega

| Modelo | Artefato | Variáveis | Limiar |
| --- | --- | ---: | ---: |
| XGBoost | `xgboost_lastmile_model_v4_smotenc.ubj` | 23 | 76% |
| MLP — rede neural multicamadas | `modelo_mlp_final_relu_sgd.pkl` | 27 | 34% |
| Random Forest | `random_forest_lastmile_model.pkl` | 23 | 79% |
| Árvore de Decisão | `arvore_decisao_lastmile_model_v1.pkl` | 23 | 35% |

Os quatro novos artefatos foram integrados sem alterar seus bytes. Os contratos ativos são descritos na documentação, conforme `docs/preparacao_novos_modelos.md`. O arquivo legado `modelo_treinado_xgboost.pkl` permanece preservado, mas não é carregado.

O XGBoost é carregado em formato nativo UBJSON. O arquivo inclui o limiar e a ordem das variáveis do PKL original. Se atualizar esse PKL, execute `python scripts/export_xgboost.py` no ambiente de treino e copie o PKL e o UBJSON gerado para a pasta `api`.

Cada modelo conserva sua ordem de variáveis, escala, codificações e limiar. A Árvore de Decisão, o Random Forest e o XGBoost usam 23 entradas em escala original. O MLP usa as mesmas 23, mais quatro interações, e aplica o StandardScaler do artefato. Não se substituem as razões originais pelas interações de nome parecido. Não há treinamento durante a inferência, nem média de probabilidades para substituir a Árvore de Decisão.


## Entrada

O formulário individual e o CSV utilizam 15 campos brutos:

```text
purchase_date,purchase_time,carrier_datetime,estimated_delivery_datetime,price,freight_value,product_weight_g,height_cm,width_cm,length_cm,distance_km,same_city,customer_city,seller_city,category_name
```

Datas em ISO, números com ponto decimal, peso em gramas, dimensões em centímetros e distância em quilômetros. `same_city`: 0 ou 1. Peso e dimensões devem ser positivos. A coluna opcional `target_real_atraso` identifica o resultado observado: 0 = no prazo, 1 = atrasou; vazio = ausente. Ela nunca entra na previsão ou na fila.

Há dois formatos de CSV: dados brutos, como no formulário, ou a tabela preparada com datas `order_purchase_timestamp`, `order_delivered_carrier_date`, `order_estimated_delivery_date`, volume e variáveis calculadas em unidades originais. A tabela completa fornecida está em `data/table_orders_holidays_ecommerce_events.csv` (34.283 pedidos). O CSV de exemplo público, `frontend/teste_temporal_TCC.csv`, contém os 5.185 pedidos do teste temporal com coleta a partir de 1º de julho de 2018. Para reproduzir os resultados do teste, baixe o exemplo no formulário de lote e envie-o para análise.

`volume_cm3` pode substituir as três dimensões no CSV e na API individual. Não são inventadas altura, largura ou comprimento. Na tabela preparada, `delivered_on_time` é invertido para avaliar atraso (1 = no prazo na origem). Ele e todos os campos posteriores à coleta ficam fora das entradas dos modelos.

O calendário histórico dos quatro novos modelos é extraído da tabela, por data de coleta, em `api/calendar_reference.json`. Datas conhecidas preservam os indicadores originais; não se extrapola o calendário para pedidos brutos fora da referência. A tabela preparada pode fornecer seus próprios indicadores originais, inclusive para outras datas. O formulário informa o intervalo histórico; dias sem referência são recusados com orientação.

O total é calculado pelos registros reais, respeitando aspas e linhas vazias. O navegador confere a quantidade, a identidade do envio e o recibo de leitura da API. O nome do arquivo não define o número de pedidos. Uma atualização do conjunto de modelos descarta análises antigas armazenadas na sessão.

## Funcionalidades e interpretação

Os painéis apresentam visão geral, comparação dos quatro classificadores, prioridades, divergências e consulta por pedido.

A fila é ordenada por probabilidade da Árvore de Decisão decrescente; empates preservam a posição no CSV. As faixas de apresentação são Crítica (≥81%), Alta (≥61%), Atenção (a partir do limiar principal) e Acompanhamento (abaixo do limiar). A classe observada não altera a ordenação.

Precisão, recall, F1, acurácia e matrizes de confusão são calculados sobre os resultados observados do lote, quando disponíveis. Não são métricas de treinamento lidas dos PKLs. Denominadores nulos aparecem como “—”. As divergências comparam decisões nos limiares originais; a amplitude das probabilidades não é uma medida validada de incerteza.

As explicações usam contribuições nativas do XGBoost, variações nos caminhos das árvores, sensibilidade à média de treino no MLP. As barras representam impactos relativos e não implicam causalidade.

A página “Como funciona” documenta entradas, modelos, siglas, critérios e limitações.

## API e exportação

- `GET /health`: disponibilidade dos quatro classificadores e limiares carregados.
- `POST /predict`: pedido individual.
- `POST /predict-batch`: upload multipart de CSV; aceita `expected_rows` e `request_id` para conferir a leitura.
- `POST /reports/csv` e `/reports/pdf`: relatório do lote completo, independentemente dos filtros da tela.

O CSV inclui todos os pedidos; o PDF apresenta resumos, até 12 prioridades e 6 divergências. O contrato de exportação aceita até 50.000 resultados por requisição. Os endpoints de relatório recalculam indicadores dos resultados fornecidos e não reexecutam modelos. Não há histórico no servidor. Lotes que excedem a cota da sessão usam IndexedDB no navegador, vinculados ao envio e à sessão, com validade de 24 horas; nova análise substitui o acesso à anterior.

## Validação

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python scripts/audit_models.py
```

A auditoria compara os quatro classificadores com a execução direta dos artefatos, verifica cada pedido individual contra o lote e testa inversão da ordem e retirada/inversão dos rótulos. Gera `docs/auditoria/validacao_modelos.md` e `.json` somente após sucesso. Usa tolerância absoluta de 10⁻⁶ em saídas contínuas e igualdade exata nas decisões. Não refaz o treinamento e compartilha a preparação com a API; portanto, não certifica por si só a fidelidade ao código original de treino ou a generalização.

Para executar a verificação visual no seu ambiente, instale Playwright e Chromium e rode `python scripts/check_frontend.py`. Esse script não faz parte da inicialização da aplicação.

A validação específica dos novos modelos compara a preparação da API com as fórmulas dos notebooks e as probabilidades com a chamada direta dos PKLs. Em lotes grandes, explicações locais são calculadas em blocos com os mesmos métodos, preservando a inspeção por pedido. Não foram acrescentadas métricas ou curvas novas ao produto.
