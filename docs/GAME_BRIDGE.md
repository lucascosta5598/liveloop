# LiveLoop Game Bridge v1

> Fixture interna: este protocolo continua útil para regressão e para jogos que ofereçam integração autorizada. Ele não representa compatibilidade com Only Up ou com o jogo comercial ainda pendente e não acompanha o instalador 0.4.0.

Protocolo JSON Lines sobre TCP local (`127.0.0.1:4765`).

## Handshake

LiveLoop envia `{"type":"hello","protocol":1,"client":"LiveLoop"}`. O jogo responde com protocolo, nome e versão. Versão incompatível bloqueia a operação.

## Mensagens

- `ping` → `pong`;
- `snapshot` → vida, conclusão, pontuação, moedas, posição, mortes, shield e última ação;
- `command` → ação, intensidade e ID do evento de origem.

Ações entregues: `run`, `collect`, `left`, `right`, `jump`, `shoot`, `boost`, `shield`, `rest`, `restart` e `kill`. O jogo usa os mesmos comandos para presentes e para o Player Bot.
