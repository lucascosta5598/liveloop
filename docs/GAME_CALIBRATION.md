# Calibração de jogo

## O que já está pronto

- esquema versionado com jogo, título de janela, executável, região de captura, confiança e teclas;
- armazenamento por perfil e edição pela interface;
- descoberta read-only de janela no Windows;
- controlador de teclado com lista fechada de teclas;
- modo seco como padrão;
- bloqueio de entrada quando a janela não está em primeiro plano;
- adaptador genérico para ensaio de comandos calibrados;
- testes contra envio acidental de teclado.

## Procedimento quando o jogo chegar

1. instalar e abrir o jogo em janela sem bordas;
2. registrar título e executável reais;
3. confirmar resolução, escala de interface e região cliente;
4. capturar exemplos de gameplay, queda, morte, reinício e vitória;
5. implementar percepção e política próprias daquele jogo;
6. validar em modo seco, comparando decisões com vídeo gravado;
7. validar teclas com a janela em primeiro plano;
8. executar teste prolongado e medir taxa de recuperação;
9. liberar Gifts apenas após autorização comercial e critérios de aceite.

O bot não “adivinha” jogos. Cada jogo recebe um adapter, sensores/calibração e uma política. O LiveLoop Core, Gift Engine, OBS, avatar, banco, segurança e Watchdog são reaproveitados.

