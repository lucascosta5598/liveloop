![LiveLoop](capa.png)

# LiveLoop

Console de Windows para preparar e ensaiar transmissões ao vivo interativas: os presentes do público viram ações dentro de um jogo da cobra em 3D, jogado por um robô.

**Situação:** em desenvolvimento · **Tecnologias:** Python, Tkinter, SQLite, Godot 4, OBS WebSocket

![Laboratório da cobra](imagens/laboratorio.png)

## O que funciona

- Robô da cobra com rota gerada por labirinto: caça, enrola e explora, sempre com uma saída calculada.
- Simulador de presentes com fila, prioridade, intervalo mínimo e proteção contra repetição.
- Console com perfis, diagnóstico, registros e recuperação de falhas.
- Preparação de cenas no OBS por WebSocket, com a transmissão desligada por padrão.
- Credenciais guardadas com a proteção do Windows (DPAPI), fora do código.
- Arena 3D própria em Godot, em `game/liveloop-snake-arena`.

## O que ainda não existe

- Ligação real com o TikTok. Hoje os presentes são simulados.
- Ponte completa entre o robô e a arena 3D.

## Rodar

Precisa de Windows e Python 3.11 ou mais novo.

```powershell
python -m liveloop
```

Testes (68):

```powershell
python -m unittest discover -s tests
```

## Organização

| Pasta | Conteúdo |
|---|---|
| `liveloop/` | Console, motor de presentes, robô da cobra e banco local |
| `liveloop/integrations/` | OBS, WebSocket, processos e ponte com o jogo |
| `game/` | Arena 3D em Godot |
| `tests/` | Testes automatizados |
| `docs/` | Arquitetura, operação e auditoria |

## Minha parte

Defini as regras do produto, conduzi o desenvolvimento e testei. O código foi escrito com apoio de Claude Code e Codex.

As pedras da arena são do [Nature Kit, de Kenney](https://kenney.nl/assets/nature-kit). A licença está em `game/liveloop-snake-arena/assets/rocks`.
