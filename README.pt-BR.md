# Seletor de Perfil do Navegador

[English](README.md) | **Português**

Seletor de perfil para navegadores baseados em Chromium (Microsoft Edge, Google Chrome, Chromium, Brave, Vivaldi, Thorium) no Linux/KDE Plasma. Ele se registra como navegador padrão para links `http` e `https`. Ao clicar em um link em qualquer aplicativo, abre uma janela pequena com as opções **Pessoal** e **Trabalho**, e o link é aberto no perfil escolhido. As janelas que já estão abertas não são alteradas.

A interface e o instalador estão disponíveis em inglês, português (Brasil), espanhol, japonês, chinês (simplificado), coreano e russo (veja [Idiomas](#idiomas)).

O projeto começou como seletor do Edge; por isso o pacote e os arquivos instalados ainda se chamam `edge-profile-picker`.

## Requisitos

- Python 3.11 ou mais recente (usa `tomllib`)
- PyQt6 (`python-pyqt6` no Arch/CachyOS)
- Pelo menos um navegador Chromium instalado como pacote nativo (veja a tabela abaixo)
- KDE Plasma 6 (`kwriteconfig6`, `kbuildsycoca6`) e `xdg-utils`

### Navegadores suportados

| Navegador | Executáveis procurados | Diretório de dados |
|---|---|---|
| Microsoft Edge (Stable, Beta, Dev) | `microsoft-edge-stable`, `microsoft-edge`, `microsoft-edge-beta`, `microsoft-edge-dev` | `~/.config/microsoft-edge`, `-beta`, `-dev` |
| Google Chrome (Stable, Beta, Dev) | `google-chrome-stable`, `google-chrome`, `google-chrome-beta`, `google-chrome-unstable` | `~/.config/google-chrome`, `-beta`, `-unstable` |
| Chromium | `chromium`, `chromium-browser` | `~/.config/chromium` |
| Brave | `brave`, `brave-browser`, `brave-browser-stable` | `~/.config/BraveSoftware/Brave-Browser` |
| Vivaldi | `vivaldi-stable`, `vivaldi` | `~/.config/vivaldi` |
| Thorium | `thorium-browser` | `~/.config/thorium` |

Só o Edge foi testado de verdade. Os outros usam o mesmo mecanismo do Chromium (`--profile-directory` e `Local State`), mas não foram executados aqui. Firefox e derivados não são suportados porque usam outro sistema de perfis.

## Instalação

Baixe o arquivo `browser-profile-picker-<versão>.tar.gz` da [última release](../../releases/latest), extraia e rode o instalador:

```sh
tar xzf browser-profile-picker-*.tar.gz
cd browser-profile-picker-*/
./install.sh
```

Também dá para instalar direto de um clone do repositório, rodando `./install.sh` na raiz.

O instalador:

1. Verifica se o PyQt6 está instalado e oferece instalar pelo gerenciador de pacotes.
2. Procura os navegadores Chromium instalados. Se não houver nenhum, avisa (inclusive se encontrar só o Firefox) e não altera nada.
3. Mostra quais aplicativos abrem `http`/`https` hoje e pede confirmação antes de alterar.
4. Se houver mais de um navegador, pergunta qual usar. A sugestão (Enter aceita) é o navegador padrão atual.
5. Lista os perfis do navegador escolhido e pergunta qual é o **Pessoal** e qual é o **Trabalho**. A sugestão vem do e-mail: provedor pessoal (Gmail, Outlook/Hotmail, iCloud, Yahoo, Proton, UOL, BOL…) sugere Pessoal, e domínio corporativo sugere Trabalho. Se não der para decidir pelo e-mail, vale a ordem das pastas (`Default` primeiro).

   ```
   Navegadores baseados em Chromium encontrados:
     1) Microsoft Edge (/usr/bin/microsoft-edge-stable)
     2) Brave (/usr/bin/brave)
   Qual navegador usar? [1]
   Perfis do Microsoft Edge encontrados:
     1) Perfil 1 — maria@empresa.com.br (Default)
     2) Perfil 2 — maria.silva@hotmail.com (Profile 1)
   Qual destes é o perfil Pessoal? [2]
   Qual destes é o perfil Trabalho? [1]
   ```

   Se o navegador ainda não tiver dois perfis, o instalador avisa para criar os perfis e rodar `./install.sh --reconfigure` depois.
6. Só depois das perguntas grava os arquivos:
   - o backup das associações atuais em `~/.local/state/edge-profile-picker/previous_handlers.json`;
   - o aplicativo em `~/.local/share/edge-profile-picker/`;
   - os atalhos `~/.local/bin/edge-profile-picker` e `~/.local/share/applications/edge-profile-picker.desktop`, com o ícone do navegador escolhido;
   - a configuração em `~/.config/edge-profile-picker/config.toml`. Se ela já existir, é mantida e nada é perguntado.
7. Registra o aplicativo com `xdg-mime default` e como `BrowserApplication` do KDE, e atualiza os caches (`update-desktop-database`, `kbuildsycoca6`).

Opções:

- `./install.sh --yes`: não pede confirmação nem faz perguntas (usa as sugestões).
- `./install.sh --reconfigure`: pergunta de novo o navegador e qual perfil é Pessoal e qual é Trabalho, mantendo os nomes exibidos e o comportamento ao cancelar.

Não é preciso rodar nenhum outro comando depois: o próximo link clicado já abre o seletor. Para atualizar uma instalação depois de mudar o código, rode `./install.sh` de novo.

## Uso

| Ação | Mouse | Teclado |
|---|---|---|
| Abrir no perfil Pessoal | botão **Pessoal** | `1` ou `P` |
| Abrir no perfil Trabalho | botão **Trabalho** | `2` ou `T` |
| Alternar botão / confirmar | — | `←` `→` / `Enter` |
| Trocar navegador ou perfis | **Configurar…** | `Ctrl+,` |
| Cancelar | **Cancelar** ou fechar | `Esc` |

A janela mostra o domínio em destaque e o endereço completo (passe o mouse para ver o endereço inteiro). As teclas numéricas sempre funcionam; os atalhos por letra são as iniciais dos nomes dos perfis, então em japonês, chinês e coreano só valem `1` e `2`.

**Pular o seletor quando só um perfil estiver em uso:** com a opção *"Abrir o link sem perguntar quando só um dos perfis estiver com janelas abertas"* ligada na configuração, o link vai direto para o único perfil que está com janelas do navegador abertas, sem mostrar nada. Se os dois (ou nenhum) tiverem janelas, ou se o navegador não estiver rodando, o seletor aparece normalmente. Veja em [Comportamento testado](#comportamento-testado-e-limitações) como isso é detectado.

Chamado sem link (ícone "navegador padrão" da barra de tarefas, item do menu ou outro programa pedindo "abrir o navegador"), o app abre o navegador configurado direto, sem o seletor.

## Configuração

Para trocar o navegador ou qual perfil é Pessoal e qual é Trabalho:

- clique em **Configurar…** na janela de seleção (ao salvar, ela volta com o mesmo link e a configuração nova);
- use o menu do Plasma: clique com o botão direito em **Seletor de Perfil do Navegador → Configurar perfis**;
- execute `edge-profile-picker --settings`;
- ou rode `./install.sh --reconfigure` no terminal.

Na tela de configuração, trocar o **Navegador** preenche o executável e o diretório de dados e recarrega a lista de perfis.

Arquivo `~/.config/edge-profile-picker/config.toml`:

```toml
browser = "microsoft-edge"
browser_executable = "/usr/bin/microsoft-edge-stable"
user_data_dir = "/home/usuario/.config/microsoft-edge"
on_cancel = "nothing"
remember_domains = false
open_in_only_open_profile = false
language = "auto"

[profiles.personal]
label = ""
directory = "Profile 1"

[profiles.work]
label = "Empresa"
directory = "Default"
```

| Campo | Significado |
|---|---|
| `browser` | Identificador do navegador: `microsoft-edge`, `microsoft-edge-beta`, `microsoft-edge-dev`, `google-chrome`, `google-chrome-beta`, `google-chrome-unstable`, `chromium`, `brave`, `vivaldi` ou `thorium`. Um valor desconhecido vira `microsoft-edge`. |
| `browser_executable` | Executável do navegador. Se estiver vazio ou não existir, é detectado pelo `browser`. Configurações antigas com `edge_executable` continuam funcionando. |
| `user_data_dir` | Diretório de dados original do navegador. É usado só para listar os perfis; **nunca** é passado como `--user-data-dir`. |
| `on_cancel` | `nothing` (não abre), `personal` ou `work`. |
| `remember_domains` | Reservado para a futura opção de memorizar a escolha por domínio. Hoje não tem efeito. |
| `open_in_only_open_profile` | `true` abre o link direto no único perfil configurado que estiver com janelas abertas; `false` (padrão) sempre pergunta. |
| `language` | `auto` (segue o sistema) ou um de `en`, `pt`, `es`, `ja`, `zh`, `ko`, `ru`. |
| `profiles.*.label` | Nome exibido no botão. Vazio significa o nome padrão traduzido (Pessoal/Trabalho no idioma atual); um nome personalizado é mantido em qualquer idioma. |
| `profiles.*.directory` | Pasta do perfil dentro de `user_data_dir` (`Default`, `Profile 1`, …). |

Os perfis são lidos do arquivo `Local State` do navegador (nome, e-mail e pasta). Esse arquivo é apenas lido; nenhum dado de perfil é alterado.

## Idiomas

O idioma vem do sistema, na mesma ordem que o gettext usa: `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`. Se nenhum deles for um idioma suportado, o app usa **inglês**.

| Código | Idioma |
|---|---|
| `en` | English |
| `pt` | Português (Brasil) |
| `es` | Español |
| `ja` | 日本語 |
| `zh` | 简体中文 (sistemas em chinês tradicional também recebem o simplificado) |
| `ko` | 한국어 |
| `ru` | Русский |

Para forçar um idioma, escolha em **Idioma** na tela de configuração ou defina `language` no `config.toml`. O instalador, a tela de configuração, a janela de seleção, as mensagens de erro e o item do menu são traduzidos. As traduções ficam em `edge_profile_picker/locales/<código>.py`. Para acrescentar um idioma, copie o `en.py`, traduza os valores (mantendo os `{placeholders}`) e inclua o código em `SUPPORTED_LANGUAGES` no `edge_profile_picker/i18n.py`. Os testes conferem se todo catálogo tem as mesmas chaves e placeholders do inglês.

As traduções para espanhol, japonês, chinês, coreano e russo ainda não foram revisadas por falantes nativos; correções são bem-vindas.

## Desinstalação

```sh
./uninstall.sh            # restaura as associações anteriores e remove o aplicativo
./uninstall.sh --purge    # também apaga ~/.config/edge-profile-picker
```

As associações só são restauradas se ainda apontarem para o seletor. Se você trocou o navegador padrão depois, a escolha é respeitada. Se não houver backup, volta para o `.desktop` do navegador configurado (ou de outro navegador conhecido que esteja instalado).

## Como funciona

```
app → KIO / xdg-open → edge-profile-picker -- <url>
                         ├─ valida a URL (somente http/https, com host, sem caracteres de controle)
                         ├─ mostra o seletor (PyQt6)
                         └─ <navegador> --profile-directory=<pasta> -- <url>
```

- O navegador é executado com `subprocess.Popen` e uma lista de argumentos, sem `shell=True`, em uma sessão separada.
- O `--` antes da URL impede que ela seja interpretada como opção do navegador.
- Se a pasta do perfil configurado não existir, o app mostra um erro em vez de executar o navegador, que criaria um perfil novo.

## Comportamento testado e limitações

Testado com Microsoft Edge 158.0.4370.33 no CachyOS (Plasma, Wayland), com as janelas dos dois perfis abertas:

| Verificação | Resultado |
|---|---|
| `--profile-directory=Default <url>` com o Edge aberto | O processo novo imprime "Abrindo em uma sessão existente do navegador", repassa a URL pelo `SingletonSocket` e termina com código 0. |
| `--profile-directory="Profile 1" <url>` | Mesmo comportamento. |
| Processos depois do teste | Continua existindo um único processo principal `msedge` (mesmo PID). Nenhuma instância isolada nem outro `user-data-dir`. |
| Sessões | Nenhum perfil foi fechado nem reiniciado. |

Comportamento do Chromium em que o app se apoia. Os dois últimos itens não foram testados nesta máquina, porque exigem fechar janelas do navegador:

- Quando o perfil já tem uma janela aberta, a URL abre em **nova aba na última janela ativa desse perfil**. O Chromium não oferece como escolher uma janela específica quando o mesmo perfil tem várias janelas.
- Quando o perfil não tem nenhuma janela aberta, o navegador abre uma janela nova desse perfil e não toca nas janelas do outro perfil.
- Quando o navegador está fechado, o processo iniciado pelo seletor passa a ser o navegador, já no perfil escolhido. Ele continua rodando depois que o seletor fecha.

Para saber quais perfis estão abertos (opção "só um dos perfis com janelas abertas"), o app usa duas coisas que o próprio navegador mantém:

- `profile.last_active_profiles` no `Local State`: o Chromium inclui um perfil quando uma janela dele abre e o remove quando a última fecha.
- `SingletonLock` no diretório de dados: um link para `<máquina>-<pid>` do navegador em execução. Se esse processo não existir, a lista acima é a da última sessão e é ignorada.

Medido com o Edge 158: abrir uma janela de um perfil aparece no `Local State` em menos de meio segundo; fechar a última janela de um perfil leva cerca de 10 segundos para ser gravado (o Chromium agrupa essas gravações). Nesses 10 segundos o seletor ainda aparece, que é o lado seguro. Nada disso lê abas, histórico ou outros dados dos perfis.

Limitações conhecidas:

- **Ícone "navegador padrão" na barra de tarefas** (`preferred://browser`): ele passa a apontar para o seletor e, sem link, abre o navegador direto. Só que as janelas do navegador não ficam agrupadas nesse ícone. Para agrupar, fixe o próprio navegador na barra no lugar do "navegador padrão".
- **Foco no Wayland**: a prevenção de roubo de foco do KWin pode deixar a janela do navegador apenas destacada na barra de tarefas, sem trazê-la para frente. Isso é controlado pelo compositor, não pelo app.
- **Posição da janela**: no Wayland quem posiciona a janela é o KWin (por padrão, diálogos novos ficam centralizados). No X11, o Qt centraliza a janela na tela.
- **Flatpak e Snap** não são detectados automaticamente. Para um Flatpak, configure à mão o executável exportado (por exemplo `/var/lib/flatpak/exports/bin/com.microsoft.Edge`) e o diretório de dados dentro de `~/.var/app/<id>/config/…`. Não foi testado.
- Só `http` e `https` são registrados. Arquivos `.html` locais continuam abrindo no aplicativo que já estava associado a eles.

## Desenvolvimento

```
edge_profile_picker/
  main.py               argumentos e fluxo principal
  i18n.py               detecção de idioma e tradução
  locales/              um catálogo de mensagens por idioma
  url_handler.py        validação das URLs
  browsers.py           catálogo e detecção dos navegadores Chromium
  profile_manager.py    leitura dos perfis no Local State (somente leitura)
  browser_launcher.py   execução com --profile-directory
  config_manager.py     leitura e gravação do config.toml
  installer.py          registro no XDG/KDE, perguntas, backup e restauração
  ui/profile_picker.py  janela de seleção
  ui/settings_dialog.py tela de configuração
tests/                  testes unittest (não precisam de Qt nem de display)
```

Rodar os testes:

```sh
python3 -m unittest discover -s tests -t .
```

Publicar uma versão:

1. Atualize `__version__` em `edge_profile_picker/__init__.py` (por exemplo, `1.1.0`).
2. Faça o commit e crie a tag com o mesmo número: `git tag v1.1.0 && git push origin main v1.1.0`.
3. A action [release.yml](.github/workflows/release.yml) roda os testes, confere se a tag bate com `__version__`, gera o `.tar.gz` e o `.sha256` e publica a release com as notas geradas a partir dos commits.

A action [ci.yml](.github/workflows/ci.yml) roda os testes em todo push e pull request.

Rodar sem instalar:

```sh
python3 -m edge_profile_picker https://example.com
python3 -m edge_profile_picker --settings
```

## Licença

[MIT](LICENSE)
