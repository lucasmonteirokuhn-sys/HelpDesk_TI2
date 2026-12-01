# HelpDesk TI

Sistema web funcional de chamados de suporte técnico, desenvolvido a partir dos wireframes e do diagrama da Sprint 3.

## Requisitos

- Windows, Linux ou macOS
- Python 3.10 ou superior (https://www.python.org/downloads/)
- **Não é necessário instalar bibliotecas adicionais**: utiliza `http.server` e `sqlite3` do Python.

## Como iniciar no Windows

1. Extraia o arquivo ZIP para uma pasta.
2. Se necessário, instale Python e marque **Add Python to PATH**.
3. Execute `Iniciar_HelpDesk_TI.bat`.
4. Abra `http://127.0.0.1:8000` no navegador. Mantenha a janela do terminal aberta.

Alternativa pelo terminal, dentro da pasta do projeto:

```powershell
py -3 app.py
```

## Acessos para demonstração

| Perfil | E-mail | Senha |
|---|---|---|
| Usuário | usuario@helpdesk.local | Usuario@123 |
| Técnico | tecnico@helpdesk.local | Tecnico@123 |

O sistema cria automaticamente a base `helpdesk.db`, duas contas fictícias, cinco categorias e um chamado de exemplo no primeiro acesso. **Essas credenciais são exclusivamente para demonstração local; não publique essa aplicação na internet sem implementar gestão de usuários e reforços de segurança.**

## Funcionalidades

- Login com senha criptograficamente derivada (PBKDF2), sessão e logout.
- Perfil Usuário: painel com estatísticas dos próprios chamados, abertura de chamados, consulta, comentários e acompanhamento.
- Perfil Técnico: visualiza todos os chamados, adiciona comentários, assume atendimentos e atualiza o status.
- Status: **Aberto**, **Em atendimento** e **Resolvido**.
- Prioridades: **Baixa**, **Média** e **Alta**.
- Histórico de comentários vinculados ao chamado e ao autor.
- Banco de dados SQLite com chaves primárias e estrangeiras.
- Layout responsivo inspirado nos wireframes do projeto.

## Estrutura

```text
HelpDesk_TI/
├── app.py                   # Servidor web e regras de negócio
├── schema.sql               # Criação das tabelas e índices
├── static/style.css         # Interface gráfica
├── Iniciar_HelpDesk_TI.bat   # Atalho de execução no Windows
└── README.md                # Instruções
```

O arquivo `helpdesk.db` é criado ao iniciar o servidor e permanece salvo localmente.

## Fluxo sugerido para gravar a Sprint 3

1. Abra o sistema com a conta **Usuário**.
2. Mostre o painel e clique em **Novo chamado**.
3. Cadastre um problema com título, categoria, prioridade e descrição.
4. Entre no chamado e escreva um comentário.
5. Saia e entre com a conta **Técnico**.
6. Veja **Todos os chamados**, abra o chamado recém-criado, selecione **Em atendimento** e responda.
7. Mude o status para **Resolvido**.
8. Volte à conta **Usuário** para mostrar a atualização e o histórico.
9. No editor, mostre `app.py`, `schema.sql` e a estrutura de pastas.

## Banco de dados

As tabelas principais seguem o desenho fornecido: `usuario`, `chamado`, `categoria`, `comentario`. Foram acrescentados `usuario.senha_hash` (login) e `sessoes` (autenticação). O vínculo de usuário técnico é opcional até a atribuição de um atendimento.

## Observações

- É um **protótipo acadêmico local**. Não inclui hospedagem, envio de e-mails, upload de anexos, recuperação de senhas ou cadastro administrativo de usuários.
- A aplicação usa HTTP local; não há HTTPS integrado. Para disponibilização pública, seriam necessários HTTPS, configuração de servidor de produção, revisão de segurança e remoção das contas de demonstração.
- Para reiniciar os dados de demonstração, pare o servidor e apague `helpdesk.db`. Na próxima execução o banco será recriado.
