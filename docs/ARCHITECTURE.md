# Arquitetura do LiveLoop 0.5.0 — início do jogo próprio

## Stack

Python 3.11+, Tk/ttk e SQLite mantêm o núcleo leve, offline e instalável no Windows. PyInstaller gera o executável; Inno Setup empacota aplicativo, avatar, documentação, OBS portátil e runtimes Microsoft necessários.

## Fluxo executável hoje

```text
Simulator EventSource
        │
        ▼
Gift Engine Robot ─ dedupe / cooldown / prioridade / fila
        │
        ▼
LiveLoop Core ───── Mock GameAdapter
   │                    ▲
   ├─ Player Bot ───────┘
   ├─ Avatar Engine ─ GLB + poses transparentes
   ├─ Overlay Engine ─ HTTP local
   ├─ OBS Controller ─ cenas / captura / browser source
   ├─ Watchdog / Recovery Robot
   ├─ Profile + Configuration Engine
   ├─ SQLite / audit / telemetry / sessions
   └─ SecretStore / Windows DPAPI
```

## Extensão preparada para o jogo real

`GameAdapter` isola o núcleo. `GameCalibration`, `WindowsWindowLocator`, `SafeInputController` e `CalibratedInputGameAdapter` formam a base genérica. A entrada real nasce bloqueada e só é enviada quando:

- o perfil habilita entrada explicitamente;
- `dry_run` está desligado;
- a ação possui tecla permitida;
- a janela calibrada existe;
- essa janela está em primeiro plano.

Captura visual, percepção e política de navegação continuam sendo plugins específicos do jogo. Não há injeção em processo, leitura de memória, bypass de anti-cheat ou scraping.

## Separação do laboratório

`ProfileManager.development_lab_config()` preserva a ponte JSON Lines e o demo Godot MIT apenas para regressão interna. `studio_without_game_config()` é o perfil público e usa o simulador até existir um adaptador comercial validado.

## Novo jogo próprio: LiveLoop Snake Arena

O diretório `game/liveloop-snake-arena` é a primeira camada do jogo que será
exibido na transmissão. Ele não depende do antigo demo de plataforma. A cena
3D já possui arena, câmera, iluminação, HUD, rota orgânica e crescimento visual
da cobra. Nesta fase a cena roda com uma simulação local; na próxima, um bridge
JSON Lines receberá o estado do `SnakeRobot` do núcleo Python. Assim o robô
continua sendo a fonte de verdade e o Godot fica responsável por desenhar o
movimento, as maçãs, os efeitos e a apresentação ao público.
