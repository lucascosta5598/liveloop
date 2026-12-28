# Jogo e avatar

## Jogo final

O jogo final ainda não está integrado. O alvo definido pelo usuário é um platformer no estilo Only Up e, depois, um jogo de zumbis. O candidato técnico atual é At Light Speed; ele precisa ser adquirido, instalado e testado. Uso comercial exige autorização escrita conforme a EULA publicada pelo desenvolvedor.

O demo Godot em `game/liveloop-platformer` é uma fixture MIT para provar contratos, fila, bot, reinício e recuperação. Ele não é o produto, não é Only Up e não entra no instalador 0.4.0.

## Avatar humano de balaclava

- conceito: `assets/avatar/liveloop-human-balaclava-concept-v1.png`;
- fonte editável: `assets/avatar/liveloop-human-balaclava-v1.blend`;
- runtime: `assets/avatar/liveloop-human-balaclava-v1.glb`;
- manifesto: `assets/avatar/avatar_manifest.json`;
- prévia: `assets/avatar/liveloop-human-balaclava-preview.png`;
- poses do overlay: `assets/avatar/reactions/*.png`.

O GLB possui rig e seis animações: `Idle`, `Acknowledge`, `SurpriseSubtle`, `DamageFlinch`, `CelebrateSubtle` e `Focus`. As reações são contidas. O Avatar Engine seleciona animação e pose, retorna automaticamente ao idle e expõe estado para UI, diagnóstico e overlay.

O overlay hoje usa poses renderizadas, o que funciona no OBS sem depender de um motor 3D em tempo real. Um renderer GLB em tempo real é evolução opcional, não requisito para mostrar reação visual.

