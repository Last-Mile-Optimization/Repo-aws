# Contratos de inferência dos modelos atualizados

Os quatro arquivos PKL originais estão incluídos. A API usa a exportação UBJSON do XGBoost. Os notebooks da versão anterior do site estão em `docs/treinamento/`.

| Modelo | Arquivo ativo | Variáveis | Limiar | Transformação |
| --- | --- | ---: | ---: | --- |
| XGBoost | `api/xgboost_lastmile_model_v4_smotenc.ubj` | 23 | 76% | Atributos originais da tabela; sem scaler |
| Árvore | `api/arvore_decisao_lastmile_model_v1.pkl` | 23 | 35% | Atributos originais da tabela; sem scaler |
| Random Forest | `api/random_forest_lastmile_model.pkl` | 23 | 79% | Atributos originais da tabela; sem scaler |
| MLP | `api/modelo_mlp_final_relu_sgd.pkl` | 27 | 34% | 23 originais + quatro interações; StandardScaler salvo |

A classe positiva é atraso (1), conforme a inversão de `delivered_on_time` nos quatro notebooks. Os limiares são usados com sua precisão original; arredondamento só na apresentação.

## Diferenças que precisam ser preservadas

O MLP mantém `carrier_available_days`, `delivery_time_per_km`, `freight_per_kg` e `product_density` e acrescenta:

- `prazo_transportadora_dias`: o MLP usa dias completos decorridos entre os horários originais.
- `prazo_por_km`: prazo adicional dividido por distância + 1.
- `frete_por_kg`: frete dividido por peso em kg + 0,1.
- `densidade_produto`: peso em gramas dividido por volume + 1.

O novo MLP não possui encodings de cidades/categoria. XGBoost, Random Forest e Árvore de Decisão usam 23 atributos originais da tabela; não recebem as quatro interações adicionais.

## Formatos de entrada

O CSV preparado conserva indicadores e razões da tabela em unidades originais. Somente o MLP calcula as quatro interações adicionais. No pedido bruto, o volume pode vir de dimensões ou diretamente de `volume_cm3`, sem inventar dimensões ausentes.

A tabela fornecida tem 34.283 pedidos. O calendário de treino é extraído de seus indicadores por data de coleta; todas as linhas de uma mesma data foram conferidas e têm os mesmos indicadores. Essa referência é exclusivamente histórica, conforme decisão do usuário. Os dias da semana dos novos modelos seguem PySpark: domingo = 1 até sábado = 7. Razões originais reconstruídas de pedidos brutos usam as divisões diretas e seis casas decimais observadas na tabela.

Não se extrapolam feriados/eventos para datas fora da referência. Um pedido bruto sem data conhecida recebe erro orientando o envio da tabela preparada com os indicadores originais. Para uma tabela preparada, as colunas originais são usadas diretamente, inclusive se a data não constar da referência. Isso não certifica como um calendário externo foi produzido.

`delivered_on_time` e `target_real_atraso` servem apenas à avaliação; se ambos existirem, precisam ser coerentes. Data real de entrega, avaliação do cliente, dias reais de entrega e outras variáveis posteriores à coleta nunca entram nas features selecionadas. Os campos opcionais de resultado podem estar ausentes.

## Verificações

`tests/test_updated_training.py` reconstrói as entradas independentemente do módulo de preparação da API, usando as fórmulas das variáveis selecionadas nos artefatos. Confere nomes, ordem, quantidade de colunas, scaler, decisões, probabilidades, independência das variáveis posteriores à coleta, calendário, volume e exportação de mais de 5.000 pedidos.

`docs/auditoria/novos_modelos_tabela_completa.json` registra a comparação dos quatro novos modelos sobre todas as 34.283 linhas: igualdade das entradas e equivalência numérica das probabilidades da API contra a execução direta dos artefatos. O script `scripts/audit_updated_table.py` reproduz essa conferência. A auditoria geral continua disponível em `scripts/audit_models.py` para inferência individual/lote e invariância de ordem/rótulos.

As explicações de lotes grandes são calculadas em blocos, mantendo os métodos locais existentes. Os testes comparam os fatores de bloco aos individuais. Nenhum estimador, scaler, limiar ou codificação é reajustado durante a inferência. Não foram adicionadas curvas ou métricas novas à interface.

A origem dos dados e o protocolo de validação dos modelos continuam sendo documentados no TCC. Como a tabela também foi usada nos notebooks, os indicadores apresentados ao enviá-la inteira descrevem esse conjunto; não representam automaticamente teste independente.
