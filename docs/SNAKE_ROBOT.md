# Robô da cobra — primeira implementação

O robô novo é determinístico na segurança, mas não previsível no movimento. Ele não depende de TikTok, OBS, reconhecimento de tela ou IA probabilística: controla o estado lógico, procura maçãs com variação aleatória e só aceita atalhos que não ultrapassem a cauda na ordem da rota Hamiltoniana. Quando o corpo cresce, passa a favorecer corredores paralelos e curvas densas, formando o desenho de caracol da referência sem fechar a faixa de saída entre cabeça e cauda.

## Rotas

- `organic-coil-a` e `organic-coil-b`: circuitos gerados por um labirinto aleatório em blocos 2×2;
- os pequenos circuitos são unidos por uma árvore de expansão, formando um único caminho fechado que visita todas as casas;
- o percurso padrão 16×16 possui mais de 80 mudanças de direção e parece embolado, em vez de varrer linhas horizontais;
- `horizontal` e `vertical` permanecem apenas como referências de regressão, não como rota visual padrão;
- uma volta não troca a rota, não teleporta e não substitui a cobra;
- maçãs mantêm o doador e só ocupam casas livres.

Uma volta completa não encerra a rodada. A mesma cobra continua no mapa. Quando não há maçãs ativas, o motor gera uma maçã ambiente por vez para a partida não parar sem presentes. A vitória só acontece quando o corpo ocupa todas as células, sem espaços abertos; nesse estado a cobra fica congelada e visível. Somente o reinício manual cria uma nova partida.

## Crescimento progressivo

- abaixo de 35% de ocupação: uma maçã vale `100%`, portanto acrescenta um segmento imediatamente;
- de 35% até 70%: uma maçã vale `5%`, exigindo 20 maçãs para acrescentar um segmento;
- acima de 70%: uma maçã vale `4%`, exigindo 25 maçãs para acrescentar um segmento.

O crédito fracionado não é perdido: fica acumulado em `growth_progress` até completar 100%. O laboratório mostra o valor da próxima maçã, o progresso do segmento e a fase de movimento (`caça rápida`, `labirinto tenso` ou `aparente sem saída`).

## Tensão visual

O robô calcula `visual_risk_percent` usando ocupação, proximidade do próprio corpo e quantidade de curvas nos próximos passos. Acima de 70% de ocupação, ele prioriza fortemente o circuito orgânico, mas ainda permite fintas seguras: entra em bolsões estreitos e faz retornos que parecem impossíveis, enquanto a ordem Hamiltoniana mantém uma única fuga válida. Esse perigo é visual; a regra de colisão continua determinística.

## Variação anti-repetição

Durante a mesma partida, o robô alterna em intervalos variáveis entre caça direta, enrolamento denso, finta segura e exploração calculada. Os modos mudam a preferência entre os movimentos já aprovados pela regra matemática de fuga; portanto, a variação não introduz decisões cegas nem libera colisões. A ocupação do mapa também influencia quais estratégias aparecem com maior frequência. Ao reiniciar manualmente o laboratório, uma nova semente gera outro circuito orgânico, evitando repetir o desenho da partida anterior.

Essas são rotas seguras de laboratório e também o fallback matemático. A geometria visual exata dos dois cenários dos vídeos ainda precisará ser modelada/importada no jogo 3D. A interface `SnakeRoute` permite trocar as rotas sem reescrever o robô, e rejeita qualquer rota com buraco, repetição, salto ou saída do tabuleiro.

## Presentes simulados

| Presente | Maçãs | Som lógico |
|---|---:|---|
| Rose | 1 | `gift_1_apple` |
| Heart Me | 10 | `gift_10_apples` |
| Doughnut | 30 | `gift_30_apples` |

Receber um presente cria maçãs, mas não aumenta imediatamente a cobra. Cada maçã comida aplica o percentual correspondente ao tamanho atual. O evento conserva nome, foto, Gift, identificador, percentual aplicado e progresso acumulado, dados que alimentarão o outdoor 3D e o placar.

O simulador também tem deduplicação por ID, prioridade de Gifts, fila quando o tabuleiro está cheio e replay determinístico por semente.

No aplicativo, abra **Laboratório da cobra**. A tela permite iniciar/pausar, avançar um passo, reiniciar e enviar os três Gifts sem iniciar sessão, TikTok ou OBS. O outdoor futuro receberá os dados preservados no evento `apple_eaten`.

## Testar

```powershell
python -m unittest tests.test_snake_robot -v
python tools/simulate_snake_robot.py --ticks 100000
```

O teste prolongado exige zero colisões, preenchimento integral e ausência de reinício automático. Essa garantia vale para o motor lógico e para rotas validadas. A integração futura com um jogo externo só poderá receber a mesma garantia se expuser posição/estado diretamente; automação por pixels ou teclado não oferece 100% de precisão.
