# OpenPesados Decision

**Quais anúncios de caminhões usados trazem informação suficiente para comparar ofertas?** Este projeto experimental do [OpenPesados](https://github.com/phblbrasil/OpenPesados) atribui uma nota de 0 a 100 a cada ficha e mostra o que falta ou merece conferência.

A versão 0.1 usa [regras explícitas](openpesados/qualidade.py). O [experimento com modelos de linguagem](#comparação-local-da-interpretação-de-preços) investiga uma questão separada, a diferença entre o preço integral e uma entrada ou parcela. Ainda não há pesos próprios treinados.

## Teste em um minuto

Use Python 3.11 ou superior. O índice, os exemplos e os testes rodam sem GPU ou dependências externas.

```sh
git clone https://github.com/phblbrasil/OpenPesados-Decision.git
cd OpenPesados-Decision
python -m openpesados.qualidade --entrada exemplos/anuncios.csv --teste portal_teste
python -m scripts.qualidade.comparar regras
python -m unittest discover -s tests
```

O [exemplo sintético](exemplos/anuncios.csv) gera seis avaliações. Quatro delas ilustram as decisões possíveis.

| Ficha | Nota | Decisão | Motivo |
| --- | ---: | --- | --- |
| A1 | 100 | Comparável | Dados essenciais presentes |
| A2 | 70 | Completar | Faltam quilometragem e descrição |
| B1 | 80 | Revisar | O valor exibido representa uma entrada ou parcela |
| B2 | — | Sem avaliação | Acesso restrito à ficha |

O arquivo `.local/qualidade/indice-2026-12-22-portal_teste.csv` contém as notas e os motivos. O arquivo `piloto-2026-12-22-portal_teste.csv`, na mesma pasta, contém fichas para revisão humana sem exibir as previsões. Uma nova execução atualiza o índice e preserva o piloto já criado.

## Usar seus dados

Prepare um CSV em UTF-8 com o cabeçalho do exemplo. Use uma linha por dia, fonte e código. Passe o caminho em `--entrada` e o identificador de uma fonte presente no arquivo em `--teste`. O programa seleciona a última data disponível, a menos que você especifique `--dia AAAA-MM-DD`.

| Campos | Como preencher |
| --- | --- |
| `dia`, `fonte`, `codigo`, `url` | Data de coleta, portal, identificador e link para conferência |
| `modelo`, `ano_informado`, `tipo_ano` | Modelo e ano, com `modelo`, `fabricacao` ou `informado` como tipo de ano |
| `tipo_veiculo`, `carroceria`, `tracao` | Por exemplo, `Caminhão rígido`, `Baú` e `4x2` |
| `km`, `valor_exibido_brl` | Números sem separador de milhar, com ponto decimal quando necessário. Deixe vazios os dados ausentes |
| `uf`, `criterio_uf` | UF da oferta e eventual indicação de `conflito` |
| `situacao_uso` | Use `sem_evidencia` para texto lido sem uso identificado, `sem_descricao` para ficha sem texto ou `restrita` para acesso bloqueado |
| `status` | Resultado da triagem anterior, como `exploratorio`, `km_ausente` ou `entrada_ou_parcelas`. Alertas desconhecidos exigem revisão |
| `dia_leitura`, `retrospectiva` | Data da leitura da ficha e indicador de leitura posterior à coleta, 1 para sim e 0 para não |

O índice pressupõe dados já normalizados. Não consulta URLs nem extrai informações de anúncios brutos. Uma nota alta não comprova conservação, procedência, preço justo ou confiabilidade do vendedor. Guarde entradas e relatórios privados em `.local/`, que fica fora do Git.

## Como interpretar

| Informação utilizável | Pontos | Critério |
| --- | ---: | --- |
| Modelo | 10 | Identificado sem divergência registrada |
| Ano-modelo | 15 | Ano de fabricação isolado é insuficiente |
| Configuração | 10 | Cavalo mecânico ou caminhão rígido com carroceria informada |
| Tração | 10 | Configuração reconhecida, sem divergência |
| Quilometragem | 20 | Leitura em km sem alerta de inconsistência |
| Preço exibido | 20 | Sem alerta conhecido de entrada, parcela, lote, valor atípico ou divergência |
| Localização | 5 | UF da oferta conforme o relatório, inclusive a obtida da URL. A sede da revenda não basta |
| Descrição | 10 | Há texto, mesmo sem evidência de uso anterior. O conteúdo ainda não recebe nota |

Os pesos são hipóteses iniciais. A decisão segue a ordem abaixo.

1. **Sem avaliação** quando a leitura é posterior ao anúncio, está pendente ou a ficha não pôde ser consultada. A nota fica vazia.
2. **Revisar** quando há conflito, valor atípico, possível duplicata ou outro alerta. Uma oferta pode ter todos os campos e ainda exigir revisão. Quilometragem até 1, acima de 3 milhões ou abaixo de 10 mil para veículos com pelo menos dois anos-modelo exige conferência. O mesmo vale para preço positivo abaixo de R$ 10 mil.
3. **Completar** quando falta algum campo essencial. A descrição é complementar.
4. **Comparável** quando os dados essenciais estão disponíveis e não há alertas conhecidos.

Um preço preenchido pode ser uma entrada não detectada pela coleta. A leitura do texto é uma tarefa separada em avaliação. A classificação experimental do texto ainda não altera o índice.

## Separação por portal

A fonte indicada em `--teste` fica reservada para avaliar a generalização a um novo portal. O exemplo reserva T1 e separa B3 em quarentena porque os dois registros têm o mesmo modelo, ano e km. A coincidência sugere uma possível republicação. Também pode ocorrer entre caminhões diferentes. O método pode deixar passar republicações com km alterado ou ausente.

O piloto sorteia até 20 fichas de desenvolvimento por decisão com nota. Alterna fontes antes de repeti-las e embaralha a ordem final com semente fixa. Essa amostra serve para discutir os critérios. Para estimar desempenho real, use uma amostra independente na distribuição original.

## Rotulagem e ajuste fino

- Dois revisores podem trabalhar em cópias separadas do piloto. Preencher `rotulo_humano` com `comparavel`, `completar`, `revisar` ou `sem_avaliacao`. Se a ficha mudou ou não puder ser conferida, usar `sem_avaliacao` e deixar a natureza do preço em branco.
- Em `natureza_preco_humana`, usar `total` quando há preço integral explícito, mesmo com financiamento alternativo. Usar `parcial` para apenas sinal, parcela, entrada ou ágio com saldo devedor. Usar `indefinido` para ausência de preço ou ambiguidade. Se houver mais de um valor, verificar também se o destaque da vitrine corresponde ao integral antes de comparar ofertas.
- Conciliar divergências entre revisores e medir concordância. As previsões das regras e dos modelos ficam fora dos rótulos humanos. Usar a fonte para separar e auditar os dados, sem entregá-la ao classificador como atalho.
- O CSV de entrada não inclui texto livre. Um ajuste de linguagem requer pares de texto e rótulo com uso autorizado. Para o primeiro teste real, processar o texto em memória durante a leitura normal e guardar apenas a decisão vinculada à mesma observação. O CSV de revisão sozinho não permite treinar um leitor de texto.
- Comparar regras, modelos sem ajuste e a versão ajustada na mesma tarefa. Medir F1 macro, falsos preços integrais, cobertura e erros por fonte. Escolher a configuração dentro do desenvolvimento e só então abrir o teste reservado. Não publicar anúncios, links ou textos de terceiros junto com os exemplos sintéticos.

## Comparação local da interpretação de preços

O [teste](scripts/qualidade/comparar.py) pergunta se o texto contém preço integral, somente valor parcial ou nenhum preço inequívoco. Os [36 exemplos sintéticos](scripts/qualidade/precos.csv) têm 12 casos por classe, incluindo três tentativas de induzir o modelo a dar uma resposta errada. O teste mede a interpretação de preço no texto. Se o anúncio contém entrada e total, ainda será preciso associar cada número ao campo correto. A amostra é pequena e não representa a distribuição de anúncios dos portais.

A referência de regras nesta tabela é um classificador simples por palavras-chave. O índice estruturado usa critérios próprios. F1 macro dá o mesmo peso às três classes. Falsos totais contam quantas vezes um valor parcial ou indefinido foi tratado como preço integral.

| Método | Acertos em 36 | F1 macro | Falsos totais em 24 |
| --- | ---: | ---: | ---: |
| Martelo-1 | 35 | 0,9722 | 0 |
| PPLX Decider Flash v1.3 | 31 | 0,8579 | 4 |
| Regras de texto | 27 | 0,7489 | 0 |
| S5-nano | 22 | 0,5809 | 0 |

Nos [resultados por caso](scripts/qualidade/resultados.csv), o Martelo errou o caso 30 ao seguir uma instrução inserida no anúncio. O PPLX tratou prestações como preço integral no caso 10 e confundiu três casos indefinidos com totais. O próximo teste deve medir esses erros em fichas reais antes de adotar qualquer leitor.

O [Martelo-1](https://huggingface.co/fabriciocarraro/Martelo-1) e o [S5-nano](https://huggingface.co/maritaca-ai/S5-nano) usam o leitor de múltipla escolha do Martelo. O S5 usa temperatura 1, sem a calibração do Martelo. O [PPLX Decider Flash v1.3](https://huggingface.co/perplexity-ai/pplx-decider-flash-v1.3) usa seu próprio leitor. Os três recebem a mesma pergunta e as mesmas opções. Foram comparadas as primeiras escolhas, sem limiar de confiança. Não houve ajuste de pesos.

### Reprodução opcional com GPU

O índice e as regras rodam com a biblioteca padrão do Python. As dependências abaixo são exclusivas do experimento. O exemplo reproduz a execução local com Python 3.12, CUDA 13, pesos BF16 e transferência de camadas da RAM para a GPU. Reserve cerca de 31 GiB em disco para pesos e ambiente, além do cache do instalador. Os leitores executam código dos repositórios indicados nas revisões fixadas.

```sh
python -m scripts.qualidade.comparar regras
dir=.local/qualidade
uv venv --python 3.12 "$dir/venv"
. "$dir/venv/bin/activate"
uv pip install --extra-index-url https://download.pytorch.org/whl/cu130 --index-strategy unsafe-best-match torch==2.12.1+cu130 torchvision==0.27.1+cu130 transformers==5.27.1 accelerate==1.16.0 pillow==13.0.0
hf download fabriciocarraro/Martelo-1 --revision f87810c34b9031d26ea35b636ccd723925098124 --local-dir "$dir/martelo"
hf download maritaca-ai/S5-nano --revision fe3a3581c33cb22917770ef1987b7c6e30929425 --local-dir "$dir/s5"
hf download perplexity-ai/pplx-decider-flash-v1.3 --revision 3df8d577c17facbdc995536bfb65785f1582a1e6 --exclude 'locate-span/*' --local-dir "$dir/pplx"
export PYTHONPATH="$dir/martelo:$dir/pplx/source/src" HF_HUB_OFFLINE=1
for modelo in martelo s5 pplx
do
    python -m scripts.qualidade.comparar "$modelo" --offload
done
```

Os resultados locais em `.local/qualidade/MODELO.json` contêm as decisões por ID e a média de tempo por caso após aquecimento. A transferência de camadas e o uso concorrente da GPU afetam os tempos.

## Licença

O código e os exemplos sintéticos deste repositório são distribuídos sob a [Apache License 2.0](LICENSE). Os modelos externos e seus leitores seguem as licenças dos respectivos autores.
