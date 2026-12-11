# Auditoria de execução dos modelos

Emitida em UTC: 2026-12-10T19:47:17.486056+00:00

CSV: `amostra_teste_150_pedidos.csv` · 150 registros · SHA-256: `a1d28fc928ad122b0e31ef17cd2e039a471526842d8d1254a38cd0073ce4d7a8`

Foram conferidas 150 requisições individuais contra o lote completo.

| Modelo | Variáveis | Maior diferença nativa | Maior diferença individual/lote | Resultado |
| --- | ---: | ---: | ---: | --- |
| Árvore de Decisão | 23 | 0 | 0 | Aprovado |
| XGBoost | 23 | 0 | 0 | Aprovado |
| MLP (Rede Neural) | 27 | 0 | 3.33e-16 | Aprovado |
| Random Forest | 23 | 2.22e-16 | 2.22e-16 | Aprovado |

A auditoria também confere inversão da ordem, retirada/inversão dos rótulos, valores finitos e decisões nos limiares originais. Tolerância absoluta: 10⁻⁶ nas saídas contínuas; igualdade exata nas decisões.

## Identificação dos artefatos

| Modelo | Arquivo | SHA-256 |
| --- | --- | --- |
| Árvore de Decisão | `arvore_decisao_lastmile_model_v1.pkl` | `a6916c7f210f7cffa170d2c9da74502709a47978b510e7378415f5dd936ac4e0` |
| XGBoost | `xgboost_lastmile_model_v4_smotenc.ubj` | `27c5a82d4c7f26e3df5d8b8f5a735405ea56a4a0b46376035cd1b631f210ad98` |
| MLP (Rede Neural) | `modelo_mlp_final_relu_sgd.pkl` | `b6d9b7399bdc8444198e2d68a59860125ded5585583df2cf7d9f5a3aae90cdf8` |
| Random Forest | `random_forest_lastmile_model.pkl` | `578586f31340f98647e5463d14a6d6c38257d0414f96e84f3636f3c7ce24c4d5` |

## Ambiente

```json
{
  "python": "3.12.16",
  "numpy": "2.3.5",
  "pandas": "3.1.2",
  "scipy": "1.17.0",
  "scikit-learn": "1.8.0",
  "xgboost": "3.2.0"
}
```

## Limites

- Verifica execução e consistência com os artefatos carregados. O preparo é compartilhado; não é uma reconstrução independente do treino.
- Não realiza novo fit, validação cruzada, ajuste de limiar, calibração ou certificação de generalização.
- As métricas são descritivas do CSV informado; não demonstram independência entre essa amostra e o treino.
