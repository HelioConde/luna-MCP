# P0 — Preparação do transporte MCP remoto

Este incremento é um componente offline de pré-validação para a proposta da PR #11. Não instala Tailscale, inicia servidor, abre porta, executa comandos, modifica configurações ou concede acesso ao PC. A integração ao transporte remoto e a ativação local ainda não estão autorizadas por esta PR.

O formato conservador é baseado exclusivamente nas estruturas sintéticas já usadas nos testes da PR #11. Não equivale à documentação oficial de uma versão instalada do Tailscale; qualquer outro formato fica indeterminado até que exista uma validação específica.

## Classificação de estado

| Resultado | Significado |
| --- | --- |
| empty | Snapshot reconhecido sem rotas. |
| matching_layout | Uma estrutura HTTPS reconhecida aponta para o destino loopback esperado. Não comprova propriedade. |
| other | Estrutura reconhecida, mas contém serviços ou destinos diferentes. |
| unknown | Consulta falhou, JSON inválido ou formato não reconhecido. |

Nenhuma classificação concede autorização. Uma integração futura precisa de consentimento local, comprovação independente de que a configuração pertence à sessão atual, nova consulta antes de alterações, confirmação do resultado e revogação verificável. Em caso de dúvida, preservar serviços existentes e bloquear a alteração.

## Próximos critérios para integrar a PR #11

- Validar o formato real do status e distinguir configurações alheias; não considerar resultado vazio de consulta com falha como ausência de serviços.
- Garantir que o encerramento e a revogação não modifiquem rotas de outros serviços nem afetem uma sessão substituta.
- Revisar o ciclo de vida da sessão e dos tokens, limites de requisições, falhas de armazenamento e tratamento de revogação.
- Testar primeiro com adaptadores e dados fictícios; validar o SDK e o transporte reais separadamente, com consentimento específico.
- Confirmar a compatibilidade da conta ChatGPT em um teste real autorizado, sem inferir conexão remota do autoteste stdio local.

A implementação remota permanece pendente de revisão humana específica. O código deste componente não é ligado a qualquer launcher, painel ou servidor.
