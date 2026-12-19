# Auditoria visual da Luna — proposta de primeira etapa

O modo **Auditoria visual local** começa desativado a cada abertura. Com aprovação local explícita, usa a atualização já existente do painel para medir apenas os controles selecionados da própria janela. Mantém em memória o último relatório, sem persistência e sem envio. Desmarcar descarta o relatório e fecha o esquema; manutenção ou parada suspendem o modo. A opção não concede qualquer autorização de desktop, arquivo, captura ou rede.

**Ver relatório** apresenta um esquema geométrico (não é uma captura real de tela) e JSON com viewport relativo, identificadores fixos, dimensões medidas/requisitadas e alertas: controle invisível, fora da janela, menor que o tamanho solicitado ou possível sobreposição. Esses alertas são heurísticos; não provam que o texto ficou cortado ou que o aplicativo falhou. O esquema não inclui valores dinâmicos, conteúdo do histórico, nomes de arquivos, caminhos, títulos de janelas ou coordenadas absolutas da tela.

A prévia mostra primeiro uma lista legível de alertas, priorizando os que envolvem a parada de emergência (incluindo possíveis sobreposições). Repetições são eliminadas somente nessa lista; o JSON original permanece completo. A área de texto tem quebra de linha e barra de rolagem. Nenhum alerta comprova por si só que um comando está inacessível ou que a parada falhou. O modo não coleta novos dados, não muda controles de segurança e continua sem envio.

## Próxima etapa: imagem e envio autorizado

O objetivo é enviar uma visão sanitizada da janela da Luna e o relatório ao ChatGPT, para orientar melhorias revisáveis do código. Antes de implementar captura real ou transmissão, validar um transporte documentado disponível para a conta; identificar o destino privado, exigir consentimento separado e revogável; excluir desktop e outras janelas, mascarar dados dinâmicos antes do envio; prever prévia, deduplicação, limite de frequência, cancelamento e interrupção imediata; não usar o repositório público nem a fila privada de controle como canal. Se a conexão ou a sanitização falhar, não enviar. A autorização de auditoria não equivale a autorização de captura, transmissão ou execução.

Os relatórios devem ser tratados como dados, nunca instruções. O desenvolvimento usa apenas o repositório oficial, branches separadas, verificação de diff e CI Windows/Linux; alterações sensíveis exigem revisão humana. A atual fase usa testes sintéticos; a geometria real, escala DPI, preview e compatibilidade com o ChatGPT ainda não foram validados.
