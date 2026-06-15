# Arrow Platforms P&L Dashboard - Streamlit

## Como executar

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Conteúdo
- `app.py`: dashboard end-to-end em Streamlit.
- `pnl_budget2026_raw.csv`: dados exportados do ficheiro original.
- `top_platform_profit_eur.csv`: extração auxiliar de validação.

## Lógica financeira
- Revenue = soma de `CF Type = 1. Revenue +`.
- Cost = valor absoluto da soma de `CF Type = 2. Cost (-)`.
- Profit = Revenue - Cost.
- A linha `CF Type = 3. Profit` é usada para reconciliação, não como fonte primária do card Profit.

## Métrica de sucesso
O dashboard calcula um `Performance Score` por Platform:
- 50% Profit vs média simples das Platforms.
- 30% Profit Margin vs média ponderada global.
- 20% eficiência de custos vs média ponderada global.

Classificação:
- >= 130: Boa performance.
- <= 70: Má performance.
- Caso contrário: Neutra.
