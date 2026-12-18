# Diagnóstico de consistência MCP local

O diagnóstico `integracoes/luna_mcp_probe.py` é um teste isolado de protocolo stdio em estado vazio, não um teste do ChatGPT Web nem da ponte real. Não deve ser interpretado como confirmação de conexão remota ou autorização de transferência.

O status esperado contém exatamente `stopped: false`, `maintenance: false`, `bridge: "unknown"` e `file_offer_active: false`, com tipos corretos. O diagnóstico aceita a representação estruturada ou a representação textual JSON legada. Quando ambas aparecem, as duas devem corresponder ao mesmo status esperado. Uma representação estruturada correta não pode esconder conteúdo contraditório, malformado, múltiplos blocos, mídia ou chaves duplicadas em JSON. O texto de status é limitado a 4.096 caracteres; não se registra o conteúdo recebido no relatório.

Os testes automatizados incluem respostas MCP fictícias compatíveis e contraditórias, chaves duplicadas, texto excessivo e formatos inválidos. Nenhum teste novo inicia o servidor, faz comunicação de rede, lê arquivos pessoais ou altera permissões. O transporte local real e o ChatGPT Web ainda requerem validação específica em ambiente autorizado.

## Recusa de transferência sem oferta

O diagnóstico exige um erro explícito acompanhado de um único bloco de texto com a recusa fixa do servidor (`No locally approved file offer.`), diretamente ou com o prefixo de erro FastMCP correspondente à ferramenta chamada. Erros genéricos de protocolo, ausência de texto, respostas de outra ferramenta, mídia e conteúdo estrutural não vazio não comprovam o bloqueio por ausência de oferta. O teste falha de forma conservadora se o formato do SDK for diferente. Isso não altera nenhuma autorização, ferramenta do servidor ou transporte. Os testes novos são sintéticos; a compatibilidade do prefixo com a versão instalada do SDK e a integração real ainda precisam ser verificadas em ambiente autorizado.
