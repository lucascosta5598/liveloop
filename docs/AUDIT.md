# Auditoria técnica 0.4.0

## Evidência automatizada

- 46 testes funcionais aprovados antes do empacotamento; um smoke de Tk foi ignorado porque o runtime de testes não expõe `init.tcl`, e a abertura da interface foi verificada pelo binário compilado;
- ciclo completo de sessão, pausa, retomada, falha e recuperação;
- deduplicação, cooldown, prioridade e concorrência do Gift Engine;
- Player Bot simulado por 500 decisões sem morte;
- DPAPI e backup consistente;
- OBS WebSocket e criação idempotente de cenas;
- calibração persistente e três cenários de entrada segura;
- avatar com seis animações no GLB e seis poses visuais;
- Gift de alta prioridade acionando reação do avatar.

## Correções desta versão

- o demo Godot deixou de ser apresentado como jogo final;
- o demo e o runtime Godot saíram do instalador público;
- o avatar robótico foi substituído por humano estilizado de balaclava;
- reações passaram a aparecer no overlay, não apenas no arquivo 3D;
- textos da interface identificam jogo e TikTok como pendentes;
- entrada real ficou protegida por modo seco e janela em primeiro plano;
- troca de perfil agora desmonta módulos internos antes de recriá-los.
- timeout local do OBS foi ampliado para suportar a primeira criação de cenas em máquinas mais lentas.
- assinatura de eventos OBS desnecessária foi removida após bloquear `CreateScene` no pacote instalado;
- OBS 32 agora fecha graciosamente e recupera somente marcadores portáteis `run_UUID` deixados por queda.

## Validação do instalador final

- instalação silenciosa 0.4.0 concluída sem reinicialização;
- preflight aprovado para banco, perfil, avatar, simulador, OBS autenticado e fonte de eventos;
- três Gifts executados e estado do simulador alterado de forma observável;
- Player Bot, Gift Robot, Recovery Robot, Overlay Engine e Avatar Engine reportaram saúde positiva;
- cenas `LiveLoop - Jogo` e `LiveLoop - Overlay` foram criadas no OBS real;
- sessão terminou em `COMPLETED`, sem processos do jogo ou OBS deixados em execução;
- o executável instalado iniciou e encerrou corretamente no smoke test do Windows.

## Ainda não validado

Gameplay do jogo comercial, TikTok real, encoder durante LIVE pública, monetização e assinatura de código. Esses itens não podem ser marcados como prontos sem o usuário e os provedores externos.
