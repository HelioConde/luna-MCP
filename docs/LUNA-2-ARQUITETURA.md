# LUNA 2.0 — núcleo de IA independente

## Decisão arquitetural

A LUNA passa a tratar **modelos de IA como núcleo primário** e o **MCP como integração complementar**. A fila GitHub existente permanece legado temporário e não deve ser necessária para a conversa normal da assistente.

Este incremento é deliberadamente seguro e pequeno: define apenas contratos, catálogo e roteamento. Não adiciona SDKs, não lê chaves, não abre rede, não inicia Ollama, não acessa microfone e não habilita controle do Windows.

## Referência técnica estudada

O OpenUltron separa mecanismos de inferência por engines e possui roteamento multi-engine. O ponto adotado aqui é a separação entre **provedor**, **modelo** e **política de roteamento**, com uma regra adicional importante para a Luna: uma indisponibilidade local nunca deve provocar escalada silenciosa para nuvem ou modelo pago.

## Componentes

- `AIProvider`: contrato mínimo para adaptadores.
- `ProviderRegistry`: cadastro explícito; nenhum serviço é descoberto ou iniciado automaticamente.
- `ModelOption`: identidade e capacidades do modelo.
- `AIRequest`: requisitos da solicitação (visão, ferramentas, streaming, local-only e permissão de custo).
- `ModelRouter`: filtra por capacidade e consentimento antes de classificar candidatos.
- `StaticProvider`: somente testes e diagnóstico sintético.

## Regras

1. `local_only=True` impede fallback para qualquer provedor não local.
2. Modelos marcados como pagos só participam quando `allow_paid=True`.
3. Preferência do usuário não pode contornar requisito de capacidade nem permissão.
4. A resposta deve declarar o mesmo provedor/modelo que o roteador selecionou.
5. Nenhuma integração externa é ativada por este módulo.

## Próximos incrementos propostos

1. Adaptador **Ollama** local, em PR sensível isolada porque introduz comunicação de rede local com um serviço.
2. Adaptador OpenAI-compatible genérico com configuração de endpoint/segredo e redaction, também isolado para revisão.
3. Streaming/cancelamento com limites e telemetria somente local.
4. Integração da interface com estados reais do roteador.
5. Só depois, voz e Luna Pilot, mantendo permissões separadas.

A integração MCP deverá consumir o núcleo de IA, e não o contrário.
