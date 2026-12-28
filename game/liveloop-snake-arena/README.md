# LiveLoop Snake Arena

Primeira cena do jogo próprio do LiveLoop. Este projeto é separado do antigo
fixture de plataforma e será o jogo que futuramente aparecerá na transmissão.

## Estado atual

- arena 3D própria com câmera inclinada que acompanha suavemente a cabeça;
- plataforma flutuante cercada por oceano animado, ondas e espuma;
- corpo fosco com ondulação orgânica, curvas suaves e cauda fechada;
- sombras suaves de contato, pedras irregulares e HUD limpo;
- rota orgânica baseada em ciclos 2x2 unidos por uma árvore aleatória;
- uma maçã ambiente por vez, sem pontos brancos decorativos;
- variação visual de estratégia durante a partida;
- bridge local na porta `4765` para iniciar, pausar, retomar, encerrar e
  receber eventos simulados do painel;
- reinício automático com nova rota quando a cobra completa o mapa;
- nenhuma dependência de jogo comercial, OBS ou TikTok nesta fase.

## Integrações seguintes

O painel já controla a arena pelo bridge. As próximas integrações são o outdoor
do espectador, sons configuráveis e a fonte autorizada de Gifts do TikTok LIVE.

Abra `project.godot` no Godot 4.3+ e execute `main.tscn`.
