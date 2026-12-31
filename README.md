# Streampad

Transforme um iPad antigo — daqueles que a Apple já não atualiza mais — em um painel de controle e segunda tela do seu computador Windows.

O Streampad roda um servidor leve no PC (só biblioteca padrão do Python, sem instalar dependências) e serve uma página otimizada para o Safari antigo do iPad. Nada precisa ser instalado no iPad: é só abrir o endereço no navegador e adicionar à Tela de Início.

![Dashboard do Streampad em um iPad antigo](docs/screenshot.svg)

## Funcionalidades

- **Dashboard (tela inicial)** com gadgets:
  - Relógio e data
  - Previsão do tempo da sua cidade (Open-Meteo, sem cadastro/chave de API)
  - Uso de CPU, memória e disco do computador
  - Nota rápida editável pelo iPad
  - Porta-retratos com fotos (pasta `Fotos` ou enviadas pelo próprio iPad)
- **Favoritos (até 6)** configuráveis pelo próprio painel:
  - Apps do Windows (com o ícone real do programa, extraído automaticamente)
  - Atalhos (arquivos `.lnk`/`.bat`/`.cmd` colocados na pasta `Atalhos`)
  - Sites, abertos no computador ou no iPad
- **Controle de mídia e do sistema**: play/pause, próxima/anterior, volume, mudo, alternar janelas (Win+Tab) e desligar a tela do monitor.
- **Aba Tela — espelho ou segunda tela**:
  - Mostra a tela do computador no iPad (captura nativa via GDI/GDI+, com qualidade ajustável: rápida, equilibrada ou nítida)
  - Toque no iPad vira clique/mouse no PC, com teclado virtual
  - Com o monitor virtual ativado (ver abaixo), o iPad vira uma **segunda tela estendida de verdade**: arraste janelas para além da borda do monitor e elas aparecem no iPad
- **Personalização**: cor de destaque, tamanho dos botões, papel de parede (gradientes ou foto enviada pelo iPad), tela inicial em gadgets ou direto na tela do computador.
- **Acesso remoto opcional**: se o `cloudflared` estiver instalado no PC, dá para ligar um túnel HTTPS e acessar o painel de outra rede Wi-Fi, com código de acesso próprio.

## Segurança

- Por padrão, só aceita conexões da **rede local** (IPs privados/loopback) e exige um **código de acesso** de 6 caracteres gerado na instalação.
- A página de configuração (`/setup`), que mostra o endereço e o código, só abre no próprio computador.
- O acesso remoto vem **desligado** e só pode ser ligado/desligado pela rede local. Quem tiver o endereço remoto + código controla o computador — não compartilhe.

## Requisitos

- **Computador**: Windows 10/11 com Python 3.7 ou superior (o instalador tenta instalar o Python 3.12 pelo `winget` se não encontrar).
- **iPad**: qualquer modelo com Safari capaz de abrir a página na rede local — o projeto foi feito pensando em iPads antigos, sem atualização do iOS (resolução de referência: iPad mini 2, 1024×768). Os dois precisam estar na mesma rede Wi-Fi.
- Opcional, para a segunda tela estendida: permissão de administrador (para instalar o driver de monitor virtual) e internet para baixar o driver pelo `winget`.
- Opcional, para acesso remoto: [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) instalado e no PATH.

## Instalação

1. Baixe ou clone este repositório no computador Windows.
2. Execute **`Instalar no Windows.bat`**.
   - Ele copia o Streampad para `%LOCALAPPDATA%\Streampad`, gera o código de acesso, configura a inicialização automática junto com o Windows (sem janela) e abre a página de configuração no navegador.
   - Se o Windows perguntar sobre o firewall, permita em **redes privadas**.
3. Na página que abriu, veja o endereço no formato `http://192.168.x.x:8787/?k=xxxxxx`.
4. No iPad, conectado no mesmo Wi-Fi, abra esse endereço no Safari.
5. Toque em **Compartilhar → Adicionar à Tela de Início** para usar como se fosse um app, em tela cheia.

Para remover: execute **`Desinstalar no Windows.bat`** (para o servidor, remove a inicialização automática e apaga a pasta instalada).

## Segunda tela estendida (opcional)

Sem isso, a aba Tela já funciona como espelho/controlador do monitor principal. Para o iPad virar um monitor 2 de verdade:

1. Execute **`Ativar Segunda Tela Virtual.bat`** (ele pede permissão de administrador).
   - Baixa o [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver) pelo `winget`, configura um monitor virtual de 1024×768 (resolução nativa do iPad mini 2; 1920×1080 também fica disponível) em `C:\VirtualDisplayDriver`, instala o driver e ativa o modo "Estender" (Win+P).
2. Nas Configurações de Exibição do Windows que abrem em seguida, confirme **"Estender estas telas"** e ajuste a posição do monitor 2.
3. No iPad, abra a aba **Tela** e escolha a Tela 2. Arraste qualquer janela para além da borda do monitor principal: ela aparece no iPad.

Para desfazer: **`Desativar Segunda Tela Virtual.bat`** remove o monitor virtual.

## Configuração

A maior parte se configura pelo próprio painel no iPad (engrenagem de Configurações): favoritos, cidade do clima, cor, tamanhos, qualidade da tela, papel de parede e acesso remoto. As preferências ficam em `%LOCALAPPDATA%\Streampad\config.json` (veja `app/config.example.json` para o formato — o arquivo real é gerado na instalação com um código de acesso aleatório e não deve ser compartilhado).

Pastas usadas na instalação (`%LOCALAPPDATA%\Streampad\`):

| Pasta | Para quê |
|---|---|
| `Atalhos\` | Coloque `.lnk`, `.bat` ou `.cmd` aqui para virarem botões de atalho no painel |
| `Fotos\` | Fotos (`.jpg`/`.png`) do gadget porta-retratos |
| `icones\` | Cache automático dos ícones dos apps (não precisa mexer) |

A porta padrão é a **8787** (campo `port` do `config.json`; reinicie o servidor após trocar).

## Como funciona

- `app/server.py` — servidor HTTP em Python puro (biblioteca padrão). Captura de tela, extração de ícones, estatísticas e controle de mouse/teclado/mídia usam as APIs do Windows via `ctypes` (GDI/GDI+, Shell, `keybd_event`). Sem dependências externas.
- `app/panel.html` — a interface inteira em um único HTML, escrita para funcionar no Safari de iPads antigos.
- `app/instalar_windows.py` — instalador chamado pelo `.bat`.
- Os `.bat` da raiz instalam/desinstalam o Streampad e ativam/desativam o monitor virtual.

## Limitações conhecidas

- **Só Windows** no computador (as APIs usadas são do Windows). O iPad é só o navegador.
- A aba Tela transmite quadros JPEG em sequência (polling), não é vídeo em tempo real: serve para dashboard, leitura e controle, mas não espere fluidez para jogos ou vídeo.
- O endereço do iPad usa o IP local do PC; se o roteador trocar esse IP, abra `http://localhost:8787/setup` no computador para ver o novo endereço (reservar o IP do PC no roteador evita isso).
- O túnel remoto (cloudflared quick tunnel) gera um endereço novo a cada reinicialização do computador.
- O monitor virtual depende de um driver de terceiros (Virtual Display Driver); em alguns PCs pode ser necessário ajustar resolução/posição nas Configurações de Exibição do Windows.

## Inspiração e créditos

O Streampad foi inspirado no projeto apresentado por Gabriel Rocha ([@techgabs](https://www.instagram.com/techgabs)) neste vídeo: https://www.instagram.com/reel/Df0Ix_uyvcF/ — ele distribui a aplicação gratuitamente para quem pede nos comentários e me enviou os arquivos pelo Instagram. Como o projeto original não está no GitHub, não foi possível fazer um fork; esta é uma versão bastante modificada a partir daquela ideia, otimizada para Windows, compatível com iPads ainda mais antigos e com suporte a segunda tela estendida. Todos os créditos pela ideia original são dele.

## Licença

Este projeto é distribuído sob a licença MIT. Veja o arquivo [LICENSE](LICENSE) para detalhes. A licença MIT cobre as modificações e o código deste repositório; o projeto original que inspirou o Streampad pertence ao seu autor (ver [Inspiração e créditos](#inspiração-e-créditos)).
