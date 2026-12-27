# Market Data — Pipeline de Ações da B3 e Indicadores Macroeconômicos

[English](README.md) · **Português**

Projeto de engenharia de dados de ponta a ponta que coleta automaticamente
preços de ações brasileiras e indicadores macroeconômicos, armazena tudo em
PostgreSQL, transforma os dados com dbt e apresenta o resultado em um
dashboard Streamlit — tudo orquestrado pelo Apache Airflow e rodando
localmente com Docker Compose.

> **Destaques de engenharia:** orquestração agendada com retries · upserts
> idempotentes · transformações com dbt e **12 testes de qualidade de dados**
> como trava do pipeline · dashboard com acesso somente leitura e privilégio
> mínimo · stack local com um comando via Docker Compose.

![Dashboard Market Data — Overview](docs/screenshots/overview.png)

## O problema

Analisar ações brasileiras com contexto significa cruzar dados que vivem em
lugares diferentes, chegam em frequências diferentes e normalmente são
coletados na mão:

- Os **preços das ações** vêm da B3 (OHLCV diário por ticker).
- O **contexto macroeconômico** — taxa Selic, inflação (IPCA) e câmbio
  USD/BRL — vem do Banco Central (BCB), com séries diárias para Selic e
  dólar, mas mensal para o IPCA.
- Repetir uma coleta manual gera **duplicidades** com facilidade, e uma
  requisição que falha deixa **buracos** silenciosos no histórico.
- Preço bruto sozinho não responde às perguntas interessantes: qual foi o
  retorno diário? Como a ação se compara com a Selic ou com o dólar naquele
  mesmo pregão? Quais são as médias móveis de 7 e 20 pregões?

Este projeto resolve isso automatizando o fluxo inteiro: extração agendada
das duas APIs, carga idempotente em um warehouse, transformações testadas que
alinham ações e indicadores macro por pregão, e um dashboard para explorar o
resultado.

## O que ele faz

- Coleta **Selic, IPCA e USD/BRL** da API SGS do BCB (últimos 6 meses a cada
  execução, então buracos se corrigem sozinhos).
- Coleta o **OHLCV diário** de cinco tickers da B3 — `WEGE3`, `PETR4`,
  `ITUB4`, `BPAC11`, `CMIG4` — pela API da Brapi (janela móvel de 3 meses).
- Carrega tudo em **PostgreSQL** com upserts (`ON CONFLICT`), então
  reexecutar o pipeline nunca duplica linhas.
- Constrói a view analítica **`market_daily_dbt`** com dbt: retorno diário,
  Selic anualizada, USD/BRL, IPCA mais recente e médias móveis de 7/20
  pregões, alinhados a cada pregão.
- Valida os dados com **12 testes de dados do dbt** a cada execução — veja
  [Transformação e qualidade de dados com dbt](#transformação-e-qualidade-de-dados-com-dbt).
- Apresenta os dados em um dashboard **Streamlit** com três páginas:
  Overview, Stocks e Economic Indicators.
- Roda agendado: **dias úteis às 21:00 UTC (18:00 em Brasília)**, depois do
  fechamento do pregão da B3.

## Arquitetura

![Diagrama de arquitetura](docs/assets/architecture.png)

```text
API SGS do BCB ──┐
                 ├──> DAG do Airflow ──> PostgreSQL (warehouse) ──> Streamlit (somente leitura)
API da Brapi ────┘          │                       ▲  │
                            └── dbt run/test ───────┘  └── tabelas brutas → view market_daily_dbt
                                (DockerOperator)           (transformação dentro do warehouse)
```

Etapas do pipeline (DAG `market_data_pipeline`):

1. `fetch_indicators_data` e `fetch_stocks_data` rodam **em paralelo**, com
   retries HTTP e backoff exponencial para falhas transitórias (429/5xx).
2. `create_table` garante que as tabelas `indicators` e `stocks` existem,
   com chaves únicas em `(indicator, date)` e `(symbol, trade_date)`.
3. `insert_indicators_data` e `insert_stocks_data` fazem upsert do lote —
   reexecuções atualizam as linhas existentes em vez de duplicá-las.
4. `dbt_run` constrói a view `market_daily_dbt` em um container dedicado.
5. `dbt_test` roda os testes de qualidade; uma falha derruba a execução da
   DAG.

Decisões de projeto que valem destaque:

- **Dois bancos PostgreSQL**: um para os metadados do Airflow e outro para o
  warehouse do projeto, para o estado do pipeline nunca se misturar com os
  dados analíticos.
- **Janelas móveis de recoleta** (6 meses de indicadores, 3 meses de preços)
  tornam cada execução autocorretiva: um dia perdido é preenchido na próxima
  execução.
- **Joins "as-of"** no dbt anexam os valores mais recentes de Selic, USD/BRL
  e IPCA conhecidos em cada pregão, o que lida com fins de semana, feriados
  e com a frequência mensal do IPCA.
- **Dashboard com privilégio mínimo**: o Streamlit conecta como
  `streamlit_reader`, um usuário somente leitura criado pelo
  `scripts/init_warehouse.sql`.
- **Exposição só local**: as portas do Airflow, do Streamlit e do warehouse
  são publicadas apenas em `127.0.0.1`.

## Transformação e qualidade de dados com dbt

O dbt é a camada de contrato entre a ingestão bruta e o dashboard. As tabelas
brutas são declaradas como **sources** do dbt (`dbt/models/sources.yml`) e um
único modelo mart, `market_daily_dbt`, produz a view analítica que o
dashboard lê — ou seja, a linhagem da tabela bruta até a métrica do dashboard
é explícita e documentada no `schema.yml`.

**Lógica de transformação** (`dbt/models/marts/market_daily_dbt.sql`):

- **Grão:** exatamente uma linha por ticker por pregão.
- **Retorno diário** calculado sobre o `adjusted_close` com função de janela
  `LAG`, para splits/dividendos não distorcerem a performance.
- **Médias móveis (7/20 pregões)** que ficam `NULL` até a janela estar
  completa — nada de média enganosa com janela parcial.
- **Joins "as-of"** anexam a Selic e o USD/BRL mais recentes (em até 7 dias)
  e o IPCA mais recente (em até 62 dias) conhecidos em cada pregão, lidando
  corretamente com fins de semana, feriados e a frequência mensal do IPCA.
- **Selic anualizada** capitalizada em 252 dias úteis.
- **Materialização como view** com `SELECT` concedido ao `streamlit_reader`
  no `dbt_project.yml`, para o acesso somente leitura do dashboard sobreviver
  a rebuilds.

**Trava de qualidade:** toda execução da DAG termina com `dbt test`. O projeto
tem **12 testes de dados**:

| Camada | Testes | O que protegem |
|---|---|---|
| Sources (`sources.yml`) | 6 `not_null` | Chaves e valores brutos (`symbol`, `trade_date`, `close`, `indicator`, `date`, `value`) nunca faltam |
| Modelo (`schema.yml`) | 3 `not_null` | A view analítica sempre tem ticker, pregão e preço de fechamento |
| Testes singulares (`dbt/tests/`) | 3 de unicidade | Sem duplicidade de `(symbol, trade_date)` ou `(indicator, date)` nas tabelas brutas nem na view |

Se algum teste falhar, a execução da DAG falha de forma visível em vez de
servir dado ruim em silêncio. É uma segunda linha de defesa: as constraints
de unicidade do warehouse e os upserts idempotentes evitam duplicidade na
carga, e o dbt verifica o contrato depois da transformação. Você pode rodar
as mesmas checagens manualmente com o comando `dbt test` da seção
[Como rodar](#como-rodar).

## Stack

| Camada | Tecnologia |
|---|---|
| Orquestração | Apache Airflow 3.0.2 (LocalExecutor) |
| Extração | Python, pandas, requests |
| Warehouse | PostgreSQL 16 |
| Transformação | dbt Core + dbt-postgres |
| Dashboard | Streamlit + Plotly |
| Infraestrutura | Docker e Docker Compose |

## Dashboard

### Overview

Visão consolidada de performance dos ativos, evolução de preços e retornos
diários para o período e os tickers selecionados.

![Página Overview](docs/screenshots/overview.png)

### Stocks

Análise individual ou comparativa: último preço, retorno no período,
histórico de preços, retornos diários, volume negociado e cotações
históricas.

![Página Stocks](docs/screenshots/stocks.png)

### Economic Indicators

Tendências históricas de Selic, IPCA e USD/BRL, com filtros e tabela de
dados.

![Página Economic Indicators](docs/screenshots/economic-indicators.png)

## Modelo de dados

**Tabelas brutas** (carregadas pelo Airflow):

| Tabela | Grão | Colunas-chave |
|---|---|---|
| `indicators` | uma linha por indicador por data | `indicator`, `date`, `value` |
| `stocks` | uma linha por ticker por pregão | `symbol`, `trade_date`, `open`, `high`, `low`, `close`, `adjusted_close`, `volume` |

**View analítica** (construída pelo dbt): `market_daily_dbt` — uma linha por
ticker por pregão, enriquecida com `daily_return_pct`, `selic_daily_pct`,
`selic_annual_pct`, `dolar`, `ipca_month_pct`, `ipca_ref_date`, `ma_7` e
`ma_20`.

## Como rodar

### Pré-requisitos

- [Docker](https://docs.docker.com/get-docker/) com Docker Compose v2
  (Docker Desktop no Windows/macOS, ou Docker Engine no Linux)
- Git
- Conta gratuita na Brapi e um token de API — crie a conta e pegue sua chave
  em <https://brapi.dev/>

### 1. Clone o repositório

Mantenha a pasta com o nome `market_data`: a DAG espera a rede do Compose
`market_data_default`.

```bash
git clone https://github.com/jpramos-dev/market_data.git
cd market_data
```

### 2. Crie o seu `.env`

```bash
cp .env.example .env        # Linux/macOS/WSL
```

```powershell
Copy-Item .env.example .env # Windows PowerShell
```

Depois edite o `.env` e defina pelo menos:

| Variável | O que colocar |
|---|---|
| `_AIRFLOW_WWW_USER_PASSWORD` | Senha do usuário da interface do Airflow (`airflow`) |
| `WAREHOUSE_PASSWORD` | Senha do warehouse (somente letras e dígitos) |
| `STREAMLIT_DB_PASSWORD` | Senha do usuário somente leitura do dashboard |
| `BRAPI_TOKEN` | Seu token da API da Brapi (crie a conta e pegue a chave em <https://brapi.dev/>) |
| `DBT_PROJECT_HOST_PATH` | Caminho **absoluto** da pasta `dbt` na sua máquina |
| `DBT_PROFILES_HOST_PATH` | Caminho **absoluto** da pasta `.dbt` na sua máquina |

Exemplos de caminho: `C:/path/to/market_data/dbt` no Windows,
`/path/to/market_data/dbt` no Linux/WSL. No Linux/WSL, ajuste também o
`AIRFLOW_UID` para o seu id de usuário (`id -u`).

> Nunca commite o seu `.env` real — ele já está no `.gitignore`.

### 3. Crie o profile do dbt

A pasta `.dbt` propositalmente não é versionada. Crie o arquivo
`.dbt/profiles.yml` com:

```yaml
market_data:
  target: dev
  outputs:
    dev:
      type: postgres
      host: "{{ env_var('DBT_HOST') }}"
      port: "{{ env_var('DBT_PORT') | int }}"
      user: "{{ env_var('DBT_USER') }}"
      password: "{{ env_var('DBT_PASSWORD') }}"
      dbname: "{{ env_var('DBT_DBNAME') }}"
      schema: "{{ env_var('DBT_SCHEMA') }}"
      threads: 4
```

### 4. Construa e suba a stack

```bash
docker compose -p market_data up -d --build
docker compose -p market_data --profile tools build dbt
```

O segundo comando constrói a imagem do dbt (`market-data-dbt:1.11.0`) que a
DAG executa via DockerOperator.

### 5. Rode o pipeline uma vez

Abra a interface do Airflow em <http://localhost:8080> (usuário `airflow`,
senha do seu `.env`), abra a DAG `market_data_pipeline` e dispare uma
execução manual. A primeira execução faz o backfill de 6 meses de indicadores
e 3 meses de preços, e depois constrói e testa o modelo do dbt. Depois disso,
ela roda automaticamente em dias úteis às 21:00 UTC.

### 6. Abra o dashboard

Acesse <http://localhost:8501>. Até a primeira execução da DAG terminar, as
páginas avisam que ainda não há dados — isso é esperado.

### Conferir os dados (opcional)

```bash
docker compose -p market_data exec warehouse \
  psql -U warehouse -d market_data \
  -c "SELECT COUNT(*) FROM stocks;" \
  -c "SELECT COUNT(*) FROM indicators;" \
  -c "SELECT * FROM market_daily_dbt ORDER BY trade_date DESC LIMIT 5;"
```

### Rodar o dbt manualmente (opcional)

```bash
docker compose -p market_data --profile tools run --rm dbt run
docker compose -p market_data --profile tools run --rm dbt test
```

### Parar a stack

```bash
docker compose -p market_data down      # mantém os volumes de dados
docker compose -p market_data down -v   # apaga também todos os dados coletados
```

## Estrutura do projeto

```text
market_data/
├── dags/
│   └── market_data_pipeline.py   # DAG do Airflow: extrai, carrega, dbt run/test
├── dbt/
│   ├── models/
│   │   ├── sources.yml           # tabelas brutas + testes de source
│   │   └── marts/
│   │       ├── market_daily_dbt.sql
│   │       └── schema.yml
│   └── tests/                    # testes de unicidade
├── docker/                       # imagem do Airflow (providers, pandas)
├── scripts/
│   └── init_warehouse.sql        # usuário somente leitura do Streamlit
├── streamlit/
│   ├── app.py
│   ├── pages/                    # Overview, Stocks, Economic Indicators
│   ├── config/theme.py
│   └── database/connection.py
├── docs/
│   ├── assets/architecture.png
│   └── screenshots/
├── docker-compose.yaml
└── .env.example
```

## Personalizando

- **Tickers**: edite `STOCKS` em `dags/market_data_pipeline.py`. Atenção: o
  plano gratuito da Brapi permite um ticker por requisição, então cada ticker
  extra adiciona uma chamada de API por execução.
- **Indicadores**: edite `INDICATORS` com outros códigos de séries do SGS do
  BCB.
- **Agendamento**: altere a expressão cron do `schedule` da DAG.
- **Janelas de histórico**: `STOCKS_HISTORY_RANGE` (range da Brapi) e os
  meses em `op_args=[6]` passados à extração do BCB.

## Limitações e próximos passos

- Setup local, em uma única máquina (LocalExecutor) — pensado para
  desenvolvimento e portfólio, não para escala de produção.
- Cinco tickers fixos no código e janelas móveis em vez de backfill histórico
  completo.
- Granularidade somente diária; sem dados intraday.
- Evoluções possíveis: CI com testes da DAG/dbt, camada staging no dbt,
  checagens de qualidade com elementary ou Soda, alertas em caso de falha da
  DAG e deploy em um orquestrador em nuvem.

## Autor

Construído por [João Pedro Ramos](https://github.com/jpramos-dev) como projeto
prático de engenharia de dados: orquestração, ingestão idempotente, modelagem
em warehouse com dbt, testes de qualidade de dados e visualização.
