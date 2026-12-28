# Operação sem jogo comercial

1. Abra o LiveLoop.
2. Escolha **Preparar estúdio sem jogo**.
3. Clique em **Iniciar ensaio local**.
4. Aguarde o estado `LIVE`.
5. Envie eventos pelo Simulador de eventos.
6. Confira o avatar no overlay e teste poses em Avatar e reações.
7. Use Diagnóstico para revisar módulos e Logs para a trilha de auditoria.
8. Encerre pelo LiveLoop para desmontar apenas os processos que ele abriu.

O diagnóstico diferencia **OK**, **AGUARDANDO** e **PENDENTE**. O jogo comercial deve continuar como PENDENTE até a calibração real.

## Segurança operacional

- transmissão externa nasce desligada;
- controle de jogo nasce em modo seco;
- segredos são protegidos com DPAPI;
- OBS e overlay escutam somente no computador;
- nunca cole credenciais no JSON;
- não habilite automação em jogos com política ou anti-cheat incompatíveis.

