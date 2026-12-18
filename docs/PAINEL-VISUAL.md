# Painel visual LUNA

A apresentação do painel Windows tem um núcleo geométrico original, cabeçalho integrado ao estado de conexão, cartões para automação e permissões e uma tabela com maior contraste. Os controles e mensagens de consentimento permanecem os mesmos. A parada de emergência continua visível na área principal.

O núcleo reflete unicamente o texto de estado que o painel já produz: ciano com movimento discreto durante a conexão confirmada à fila GitHub; âmbar e imóvel durante inicialização, espera ou finalização; vermelho e imóvel durante parada ou falha da fila; neutro nos demais estados. O movimento avança apenas com a atualização existente do painel, não requer outro temporizador. Isso não comprova conexão MCP direta, escuta de microfone, resposta de voz ou execução de tarefa. O texto de estado continua visível, portanto a cor não é o único indicador.

Os testes de apresentação usam um canvas simulado e estados sintéticos. A aparência real, escala/DPI e comportamento em janelas redimensionadas precisam ser validados no Windows. Nenhum novo acesso, serviço, dependência ou autorização é introduzido.
