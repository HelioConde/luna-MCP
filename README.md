# LUNA MCP

Assistente pessoal inspirado no JARVIS para interação autorizada com um computador Windows por meio de interfaces de IA, inclusive ChatGPT Web quando houver integração compatível.

## Objetivos

- Consultar o estado do computador e dos projetos.
- Operar aplicativos, arquivos e tarefas de desenvolvimento autorizados.
- Coordenar agentes como Claude Code e Codex.
- Permitir acesso remoto autenticado, memória e, futuramente, voz.

## Arquitetura proposta

ChatGPT Web / cliente remoto → ponte autenticada → agente local Windows → ferramentas e agentes autorizados.

Projetos candidatos à reutilização (ainda não integrados):

- [OpenClaw](https://github.com/openclaw/openclaw): orquestração e assistência pessoal.
- [Windows MCP](https://github.com/sbroenne/mcp-windows): automação da interface Windows.
- [Open Interpreter](https://github.com/openinterpreter/openinterpreter): alternativa para execução local.

Validar licenças, dependências, suporte Windows, custos e compatibilidade antes de incorporar código. A integração direta com ChatGPT Web depende dos recursos e permissões disponíveis na conta; não está comprovada.

## Segurança

- Agente sem privilégios administrativos por padrão.
- Autenticação forte, permissões mínimas e escopo de acesso configurável.
- Aprovação explícita para ações destrutivas, sensíveis ou de alto impacto.
- Registro de operações, revogação de acesso e parada de emergência.
- Nenhuma credencial, dado privado, captura de tela ou arquivo pessoal deve ser publicado neste repositório.
- Não expor portas de controle diretamente à internet nem executar instruções remotas arbitrárias sem validação.

## Roadmap

- [ ] Auditar os projetos candidatos e escolher a base.
- [ ] Instalar e validar o agente em Windows.
- [ ] Testar ferramentas locais com permissões restritas.
- [ ] Integrar Claude e Codex.
- [ ] Validar transporte remoto autenticado e integração com ChatGPT Web.
- [ ] Testar segurança e recuperação de falhas.
- [ ] Adicionar voz e interface própria.

## Estado

Planejamento inicial. Nenhum agente ou integração foi instalado, executado ou validado ainda.
