"""
i18n.py - interface language for the G3/G5 loader (Portuguese or English).

The Portuguese text is the key: t("texto {x}", x=1) returns it as is in Portuguese,
or the English entry from EN, formatted with the same fields. A missing entry falls
back to Portuguese, so nothing breaks; `python i18n.py` lists missing entries and
entries whose {fields} differ from the Portuguese.
"""
import locale

LANGUAGES = {"pt": "Português", "en": "English"}
DYNAMIC_KEYS = ("esquerdo", "direito", "media",       # translated from a variable (channel values stored in projects)
             "Sistema", "Claro", "Escuro")       # and theme names (loader.THEME_TEXT)
LANG = "pt"


def system_language():
    """'pt' if Windows/the system is in Portuguese, otherwise 'en'."""
    try:
        import ctypes
        name = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
    except Exception:                                            # noqa: BLE001
        name = (locale.getlocale()[0] or "")
    return "pt" if name.lower().startswith(("pt", "portuguese")) else "en"


def define(lang):
    global LANG
    LANG = lang if lang in LANGUAGES else "pt"


def t(s, **kw):
    if LANG == "en":
        s = EN.get(s, s)
    return s.format(**kw) if kw else s


EN = {
    # --- G5: NAM and CabIR in chosen effects
    "o CabIR junto com o NAM precisa de IRs (página CabIR)": "CabIR beside the NAM needs IRs (CabIR page)",
    "no maximo {n} IRs no CabIR junto com o NAM": "at most {n} IRs in CabIR beside the NAM",
    "o NAM e o CabIR precisam ficar no lugar de efeitos diferentes": "NAM and CabIR must take different effects' places",
    "CabIR IR {k}: {filename}": "CabIR IR {k}: {filename}",
    "Edit&Share: o CabIR no lugar de outro efeito que não o Bomber não tem arquivos para ele":
        "Edit&Share: CabIR in place of an effect other than the Bomber has no files for it",
    # --- startup / fatal errors
    "Loader Zoom - erro ao abrir": "Zoom Loader - error on startup",
    "Loader Zoom - erro": "Zoom Loader - error",
    "{error}\n\nDetalhes em {filename}": "{error}\n\nDetails in {filename}",
    "PedalForge - loader de IRs Zoom G3/G5": "PedalForge - Zoom G3/G5 IR loader",
    # --- top bar
    "Updater oficial (G3 2.10 ou G5 1.20):": "Official updater (G3 2.10 or G5 1.20):",
    "Procurar...": "Browse...",
    "Idioma:": "Language:",
    "Tema:": "Theme:",
    "Sistema": "System",
    "Claro": "Light",
    "Escuro": "Dark",
    "✗ não confere": "✗ does not match",
    "✗ arquivo não encontrado": "✗ file not found",
    "O updater salvo não existe mais: {p}\nUse \"Procurar...\" para indicar onde ele está agora.":
        "The saved updater no longer exists: {p}\nUse \"Browse...\" to point to where it is now.",
    "✓ {pedal} original conferido": "✓ original {pedal} verified",
    ("Atenção: esta versão do CabIR para a {pedal} (montada pelo loader, até {n} IRs) ainda não foi gravada num "
     "pedal real. Antes de gravar, faça o backup da flash e tenha à mão uma imagem que já funcionou ou o updater "
     "original para voltar."):
    ("Warning: this CabIR version for the {pedal} (built by the loader, up to {n} IRs) has not been flashed to a "
     "real pedal yet. Before flashing, back up the flash and keep an image that already worked, or the original "
     "updater, at hand to go back."),
    "Pedaleira trocada: agora {pedal}. Gere o .bin de novo antes de enviar.":
        "Pedal changed: now {pedal}. Build the .bin again before sending.",
    # --- tabs
    "  CabIR: IRs  ": "  CabIR: IRs  ",
    "  IR no lugar de um CAB  ": "  IR in place of a CAB  ",
    # --- memory panel
    "Memória": "Memory",
    ("Seção nova: {total} de {limit} usados, {free} livres  |  IRs: {n} de {nmax}  |  cabe mais: {a} de 1024, "
     "{b} de 512 ou {c} de 256 pontos"):
    ("New section: {total} of {limit} used, {free} free  |  IRs: {n} of {nmax}  |  room for: {a} of 1024, "
     "{b} of 512 or {c} of 256 taps"),
    "A {pedal} aceita no máximo {nmax} IRs no CabIR: remova {k}.":
        "The {pedal} takes at most {nmax} IRs in CabIR: remove {k}.",
    "NÃO CABE: faltam {short}. Diminua os pontos de algum IR ou remova um IR.":
        "DOES NOT FIT: {short} short. Reduce the taps of an IR or remove an IR.",
    ("Fixo do CabIR (interface, filtros, banco e nomes): {fixed}  |  arte do display: {art}  |  código de áudio na "
     "área do Bomber: {code} de {limit}  |  trocas de CAB: {cabs} (0 B)"):
    ("CabIR fixed part (UI, filters, bank and names): {fixed}  |  display art: {art}  |  audio code in Bomber's "
     "area: {code} of {limit}  |  CAB swaps: {cabs} (0 B)"),
    "arte": "art",
    # --- bottom bar
    "Abrir projeto...": "Open project...",
    "Salvar projeto...": "Save project...",
    "Enviar para a pedaleira...": "Send to the pedal...",
    "Gerar .bin": "Build .bin",
    # --- new version
    "Nova versão {new} disponível (você está com a {current}).":
        "Version {new} is available (you have {current}).",
    "Nova versão {new} disponível (você está com a {current}). Atualize o código (git pull) "
    "ou baixe a versão nova.":
        "Version {new} is available (you have {current}). Update the code (git pull) "
        "or download the new version.",
    "Baixar...": "Download...",
    "Agora não": "Not now",
    "Pular esta versão": "Skip this version",
    "nova versão disponível: {new} ({url})": "new version available: {new} ({url})",
    "Atualizar": "Update",
    "Ver novidades...": "What's new...",
    "Atualizar para a versão {new}?\n\nO loader baixa a versão nova do GitHub, confere o arquivo "
    "(SHA-256), fecha e abre de novo já atualizado. A versão atual fica guardada até a nova abrir.":
        "Update to version {new}?\n\nThe loader downloads the new version from GitHub, checks the file "
        "(SHA-256), closes and opens again already updated. The current version is kept until the new one opens.",
    "Há alterações que não foram salvas nem geradas. Atualizar mesmo assim?":
        "There are changes that were neither saved nor built. Update anyway?",
    "atualização: erro: {error}": "update: error: {error}",
    "A atualização não foi feita (nada mudou):\n{error}": "The update was not done (nothing changed):\n{error}",
    "baixando: {p}": "downloading: {p}",
    "baixando a versão {new}...": "downloading version {new}...",
    "atualizado da versão {old} para a {new}": "updated from version {old} to {new}",
    "PedalForge atualizado para a versão {new}.": "PedalForge updated to version {new}.",
    # --- Zoom Edit&Share
    "Instalar no Edit&Share...": "Install in Edit&Share...",
    "O Edit&Share já está com este banco de IRs.": "Edit&Share already has this IR bank.",
    "Instalar o CabIR no Zoom Edit&Share ({pedal}), com os nomes dos IRs deste .bin?\n\n"
    "O Windows vai pedir permissão de administrador. O Module.xml original fica guardado "
    "como Module.xml.orig.\n\nUse isto depois de gravar este .bin no pedal: o Edit&Share "
    "deve mostrar os mesmos IRs que estão no pedal.":
        "Install CabIR in Zoom Edit&Share ({pedal}), with the IR names of this .bin?\n\n"
        "Windows will ask for administrator rights. The original Module.xml is kept as "
        "Module.xml.orig.\n\nDo this after flashing this .bin to the pedal: Edit&Share "
        "should show the same IRs as the pedal.",
    "Edit&Share: erro: {error}": "Edit&Share: error: {error}",
    "Não instalei no Edit&Share:\n{error}": "Not installed in Edit&Share:\n{error}",
    "Edit&Share: CabIR instalado": "Edit&Share: CabIR installed",
    "Instalado. Se o Edit&Share estiver aberto, feche e abra de novo.":
        "Installed. If Edit&Share is open, close it and open it again.",
    "instalando no Edit&Share...": "installing in Edit&Share...",
    "Edit&Share não encontrado: se ele estiver instalado, use 'Instalar no Edit&Share...' "
    "para localizar a pasta":
        "Edit&Share not found: if it is installed, use 'Install in Edit&Share...' to locate its folder",
    "Edit&Share: já está com este banco de IRs": "Edit&Share: already has this IR bank",
    "Edit&Share: arquivos gerados; use 'Instalar no Edit&Share...' para ele mostrar estes IRs":
        "Edit&Share: files made; use 'Install in Edit&Share...' so it shows these IRs",
    "Edit&Share: arquivos não gerados ({error})": "Edit&Share: files not made ({error})",
    "Edit&Share: ainda não disponível para a {pedal}": "Edit&Share: not available for the {pedal} yet",
    "Não encontrei o Zoom Edit&Share neste PC.\n\nSe ele estiver instalado, indique a pasta "
    "dele (a que tem as pastas bin e resources, por exemplo ZOOM\\Edit_Share).":
        "Zoom Edit&Share was not found on this PC.\n\nIf it is installed, point to its folder "
        "(the one with the bin and resources folders, e.g. ZOOM\\Edit_Share).",
    "Pasta do Zoom Edit&Share": "Zoom Edit&Share folder",
    "Edit&Share: pasta {p}": "Edit&Share: folder {p}",
    "Esta pasta não é do Edit&Share 5 (falta resources\\G3X\\Module.xml):\n{p}":
        "This folder is not Edit&Share 5's (resources\\G3X\\Module.xml is missing):\n{p}",
    "Trocar pasta...": "Change folder...",
    "Salvar em: {folder}": "Save to: {folder}",
    "Salvar em: (escolha ao gerar)": "Save to: (choose when building)",
    # --- IR tab
    "Knob": "Knob",
    "Arquivo": "File",
    "Nome no display": "Name on display",
    "Pontos": "Taps",
    "Canal": "Channel",
    "Ocupa": "Size",
    "Adicionar IRs...": "Add IRs...",
    "Remover": "Remove",
    "▲ Subir": "▲ Up",
    "▼ Descer": "▼ Down",
    "Todos com:": "All with:",
    "IR selecionado": "Selected IR",
    "Linha {n}:": "Line {n}:",
    "até {n}": "up to {n}",
    "(sem acentos; a linha 2 é curta para não invadir o display)":
        "(no accents; line 2 is short so it doesn't spill on the display)",
    "Pontos:": "Taps:",
    "Canal:": "Channel:",
    "esquerdo": "left",
    "direito": "right",
    "media": "average",
    "Igualar volume (200 Hz-3 kHz em 0 dB)": "Match volume (200 Hz-3 kHz at 0 dB)",
    "Cortar silêncio do início": "Trim leading silence",
    "selecione um item": "select an item",
    "adicione IRs e selecione um": "add IRs and select one",
    "Erro: {error}": "Error: {error}",
    "erro ao ler o IR": "error reading the IR",
    "  (perde pouco)": "  (loses little)",
    "  (perde parte do som: considere mais pontos)": "  (loses part of the sound: consider more taps)",
    "  (perde bastante: use mais pontos)": "  (loses a lot: use more taps)",
    "Original: {ms:.0f} ms, {fs} Hz, {channels} canal(is)": "Original: {ms:.0f} ms, {fs} Hz, {channels} channel(s)",
    "Usando {taps} pontos = {ms:.1f} ms, ocupa {size}": "Using {taps} taps = {ms:.1f} ms, takes {size}",
    "Energia cortada no fim: {tail_cut:.2f}%{warning}": "Energy cut at the end: {tail_cut:.2f}%{warning}",
    "Erro de quantização (int16): {error:.0f} dB": "Quantization error (int16): {error:.0f} dB",
    "Nome: {error}": "Name: {error}",
    "IR inteiro": "full IR",
    "{taps} pontos (no pedal)": "{taps} taps (on the pedal)",
    "O CabIR aceita no máximo {n} IRs.": "CabIR takes at most {n} IRs.",
    "Escolha os IRs (.wav)": "Choose the IRs (.wav)",
    "Todos": "All",
    "Só cabem mais {n} IR(s); os outros foram ignorados.": "Only {n} more IR(s) fit; the others were ignored.",
    "+ {filename} ({taps} pontos)": "+ {filename} ({taps} taps)",
    # --- CAB tab
    ("Troca a resposta de um dos 22 gabinetes (CAB) dos amps por uma aproximação do IR. Não ocupa espaço na memória, "
     "mas o CAB só tem 6 filtros: compare a curva do ajuste com a do IR antes de usar."):
    ("Replaces the response of one of the amps' 22 cabinets (CAB) with an approximation of the IR. It takes no "
     "memory, but a CAB only has 6 filters: compare the fit curve with the IR's before using it."),
    "No display (original)": "On display (original)",
    "IR no lugar": "IR in its place",
    "Erro RMS": "RMS error",
    "Rótulo novo": "New label",
    "Escolher IR...": "Choose IR...",
    "Desfazer troca": "Undo swap",
    "Ajustar agora": "Fit now",
    "CAB selecionado": "Selected CAB",
    "Canal do IR:": "IR channel:",
    "Manter o rótulo original no display": "Keep the original label on the display",
    "O rótulo do CAB só pode usar textos que já existem no firmware (nomes de efeitos, CABs, etc.).":
        "The CAB label can only use texts that already exist in the firmware (effect names, CABs, etc.).",
    "Escolha o updater oficial primeiro (lá em cima).": "Choose the official updater first (at the top).",
    "Selecione um CAB na lista.": "Select a CAB in the list.",
    "IR para o CAB {n}": "IR for CAB {n}",
    "CAB {n}: erro: {error}": "CAB {n}: error: {error}",
    "CAB {n}: o IR ou o canal mudou durante o ajuste; resultado descartado":
        "CAB {n}: the IR or the channel changed during the fit; result discarded",
    "CAB {n}: ajuste pronto, erro RMS {rms} dB (máx. {mx} dB)": "CAB {n}: fit done, RMS error {rms} dB (max {mx} dB)",
    "CAB {n}: ajustando {filename} (alguns segundos)...": "CAB {n}: fitting {filename} (a few seconds)...",
    "Escolha o updater oficial primeiro.": "Choose the official updater first.",
    "selecione um CAB": "select a CAB",
    "Rótulo: {error}": "Label: {error}",
    "não existe no firmware: {texts}": "not in the firmware: {texts}",
    "CAB original": "original CAB",
    "ajuste ({rms} dB RMS)": "fit ({rms} dB RMS)",
    "sem troca neste CAB": "no swap on this CAB",
    "clique em 'Ajustar agora'": "click 'Fit now'",
    "a ajustar": "to fit",
    # --- tasks / project
    "Espere a tarefa atual terminar.": "Wait for the current task to finish.",
    ("Escolha o updater oficial da pedaleira (G3: Zoom G3v2 G3X System v2.10 Updater.exe; "
     "G5: Zoom G5 System v1.20 Updater.exe)"):
    ("Choose the pedal's official updater (G3: Zoom G3v2 G3X System v2.10 Updater.exe; "
     "G5: Zoom G5 System v1.20 Updater.exe)"),
    "Updater da Zoom": "Zoom updater",
    "Salvar projeto": "Save project",
    "Abrir projeto": "Open project",
    "Projeto do loader": "Loader project",
    "projeto salvo: {p}": "project saved: {p}",
    "arquivos de IR não encontrados:\n{entries}": "IR files not found:\n{entries}",
    "Não abri o projeto:\n{error}": "Could not open the project:\n{error}",
    "projeto aberto: {p}": "project opened: {p}",
    "nome ajustado ({filename}): {before} -> {after}": "name adjusted ({filename}): {before} -> {after}",
    ("{n} nome(s) de IR passavam do limite de caracteres e foram encurtados. "
     "Confira e salve o projeto para manter os novos nomes."):
    ("{n} IR name(s) were over the character limit and have been shortened. "
     "Check them and save the project to keep the new names."),
    # --- build / send
    "nenhuma pasta escolhida": "no folder chosen",
    "a pasta fica dentro do projeto PedalForge": "the folder is inside the PedalForge project",
    "o caminho não é uma pasta": "the path is not a folder",
    "Pasta onde salvar o .bin (fora da pasta do PedalForge)": "Folder to save the .bin in (outside the PedalForge folder)",
    "Escolha outra pasta: {error}.": "Choose another folder: {error}.",
    "ERRO: {error}": "ERROR: {error}",
    "A imagem não foi gerada:\n{error}": "The image was not built:\n{error}",
    "pronto: {p}": "done: {p}",
    "Imagem gerada:\n{p}\n\nUse 'Enviar para a pedaleira' para gravar.":
        "Image built:\n{p}\n\nUse 'Send to the pedal' to flash it.",
    "gerando a imagem...": "building the image...",
    "Primeiro é preciso gerar o .bin com as escolhas atuais. Gerar agora?":
        "The .bin must be built with the current choices first. Build it now?",
    "Firmware recusado:\n{error}": "Firmware rejected:\n{error}",
    "ATENÇÃO: esta versão do CabIR ainda não foi testada num pedal real. Tenha o backup da flash antes de continuar.":
        "WARNING: this CabIR version has not been tested on a real pedal yet. Have the flash backup before going on.",
    # --- pedals.Pedal.instructions (update mode)
    ("\n\nNa G3: POWER em OFF, segure os dois PATCH SELECT (▼ e ▲) e conecte o USB até aparecer "
     "'Ready for version update!'. Confira que a pedaleira conectada é a G3. Depois clique em Execute "
     "no updater que vai abrir."):
    ("\n\nOn the G3: POWER OFF, hold both PATCH SELECT buttons (▼ and ▲) and plug in USB until "
     "'Ready for version update!' appears. Make sure the connected pedal is the G3. Then click Execute "
     "in the updater that will open."),
    ("\n\nNa G5: com o POWER em OFF e o USB conectado, segure os pedais 1 e 2 e ligue o POWER até "
     "aparecer 'Ready for version update!'. O updater mostra 'ZOOM G3 Series' também para a G5: confira "
     "que a pedaleira conectada é a G5. Depois clique em Execute no updater que vai abrir."):
    ("\n\nOn the G5: with POWER OFF and USB connected, hold foot switches 1 and 2 and turn the POWER on "
     "until 'Ready for version update!' appears. The updater shows 'ZOOM G3 Series' for the G5 too: make "
     "sure the connected pedal is the G5. Then click Execute in the updater that will open."),
    "\n\nAbrir o updater agora?": "\n\nOpen the updater now?",
    "Há alterações que não foram salvas nem geradas. Sair mesmo assim?":
        "There are changes that were neither saved nor built. Quit anyway?",
    # --- FlashDialog / zoom_usb (writing over USB without Zoom's updater)
    "Espere a gravação na pedaleira terminar.": "Wait for the write to the pedal to finish.",
    "Gravar na {pedal}": "Write to the {pedal}",
    "1. Coloque a pedaleira no modo de atualização": "1. Put the pedal in update mode",
    "2. Clique em Gravar": "2. Click Write",
    ("Não desconecte o USB durante a gravação. Se algo der errado, a pedaleira continua entrando no modo de "
     "atualização e é só gravar de novo."):
        ("Don't unplug USB while writing. If something goes wrong, the pedal still enters update mode and you "
         "just write again."),
    "Pronto para gravar.": "Ready to write.",
    "\n\nGravar agora pela USB?": "\n\nWrite it now over USB?",
    "Enter para gravar (Ctrl+C cancela) ": "Enter to write (Ctrl+C cancels) ",
    "Cancelar": "Cancel",
    "Gravar": "Write",
    "Tentar de novo": "Try again",
    "gravando na {pedal} pela USB...": "writing to the {pedal} over USB...",
    "gravando: {done} de {total} blocos ({pct}%)": "writing: {done} of {total} blocks ({pct}%)",
    "gravado na {pedal}.": "written to the {pedal}.",
    "Gravação concluída!": "Write complete!",
    "Gravação concluída! Quando o display mostrar \"Complete!\", desligue a pedaleira e ligue de novo.":
        "Write complete! When the display shows \"Complete!\", turn the pedal off and on again.",
    "Nada foi gravado": "Nothing was written",
    "{error}\n\nA pedaleira continua no modo de atualização: confira o cabo USB e clique em 'Tentar de novo'.":
        "{error}\n\nThe pedal stays in update mode: check the USB cable and click 'Try again'.",
    "Parar a gravação no meio? A pedaleira fica no modo de atualização até ser gravada de novo.":
        "Stop the write halfway? The pedal stays in update mode until it is written again.",
    "cancelando...": "cancelling...",
    ("Com a fonte ligada, o POWER em OFF e o USB conectado, segure os pedais 1 e 2 e ligue o POWER. "
     "O display mostra 'Ready for version update!'."):
        ("With the AC adapter plugged in, POWER OFF and USB connected, hold foot switches 1 and 2 and turn the "
         "POWER on. The display shows 'Ready for version update!'."),
    ("Com o POWER em OFF, segure os dois PATCH SELECT (▼ e ▲) e conecte o USB. "
     "O display mostra 'Ready for version update!'."):
        ("With POWER OFF, hold both PATCH SELECT buttons (▼ and ▲) and plug in USB. "
         "The display shows 'Ready for version update!'."),
    "a pedaleira não apareceu na USB (nenhuma porta MIDI \"{name}\"). Portas: {ports}":
        "the pedal did not show up on USB (no MIDI port \"{name}\"). Ports: {ports}",
    "não abriu a saída MIDI (o Edit&Share ou o updater da Zoom estão abertos?)":
        "could not open the MIDI output (is Edit&Share or Zoom's updater open?)",
    "não abriu a entrada MIDI (o Edit&Share ou o updater da Zoom estão abertos?)":
        "could not open the MIDI input (is Edit&Share or Zoom's updater open?)",
    "falha ao enviar pela USB (cabo desconectado?)": "sending over USB failed (cable unplugged?)",
    "a USB não aceitou a mensagem (cabo desconectado?)": "USB did not take the message (cable unplugged?)",
    "a pedaleira não respondeu ({what})": "the pedal did not answer ({what})",
    "gravação cancelada": "write cancelled",
    "identificação": "identification",
    " (é uma {other})": " (it is a {other})",
    "a pedaleira conectada não é uma {pedal}: modelo {model}{hint}. Nada foi gravado.":
        "the connected pedal is not a {pedal}: model {model}{hint}. Nothing was written.",
    "procurando a pedaleira...": "looking for the pedal...",
    "{pedal} encontrada (modelo 0x{model:02X}).": "{pedal} found (model 0x{model:02X}).",
    "apagando a flash...": "erasing the flash...",
    "a pedaleira não está no modo de atualização. Nada foi gravado.":
        "the pedal is not in update mode. Nothing was written.",
    "a pedaleira recusou o início (status {status}). Nada foi gravado.":
        "the pedal refused to start (status {status}). Nothing was written.",
    "gravando {n} blocos de 4 KB...": "writing {n} blocks of 4 KB...",
    "bloco {k}": "block {k}",
    "bloco {k}: a pedaleira pediu de novo (status {status})":
        "block {k}: the pedal asked for it again (status {status})",
    "erro de transferência no bloco {k} de {n}": "transfer error at block {k} of {n}",
    "fim": "end",
    "a pedaleira não confirmou o fim da gravação (status {status})":
        "the pedal did not confirm the end of the write (status {status})",
    "gravação concluída.": "write complete.",
    # --- update.summary (send confirmation)
    "Pedaleira: Zoom {pedal}": "Pedal: Zoom {pedal}",
    "Firmware: {p}": "Firmware: {p}",
    "Tamanho: {n} bytes (flash {seg_start:#x}..{end:#x}; livre ate o limite {lim:#x}: {free} B)":
        "Size: {n} bytes (flash {seg_start:#x}..{end:#x}; free up to the {lim:#x} limit: {free} B)",
    "Secoes AIS: {n}": "AIS sections: {n}",
    "E o firmware ORIGINAL {version} da Zoom.": "This is Zoom's ORIGINAL {version} firmware.",
    "Firmware MODIFICADO.": "MODIFIED firmware.",
    "{report} confere: {n} bytes alterados, {p} alteracoes.": "{report} matches: {n} bytes changed, {p} patches.",
    "ATENCAO: {report} ao lado NAO corresponde a este .bin.":
        "WARNING: the {report} next to it does NOT match this .bin.",
    "{report} ilegivel: {error}": "{report} unreadable: {error}",
    # --- update launcher (update.py): file checks and its own dialogs
    "nao comeca com o magico AIS 'TIPA'": "does not start with the AIS magic 'TIPA'",
    "opcode AIS desconhecido {op} em {p}": "unknown AIS opcode {op} at {p}",
    "o stream AIS termina em {p}, mas o arquivo tem {n} bytes": "the AIS stream ends at {p}, but the file has {n} bytes",
    "grande demais para a {pedal}: iria ate {end} na flash (limite {lim}; presets em {presets})":
        "too large for the {pedal}: it would reach {end} in flash (limit {lim}; presets at {presets})",
    "indique o updater oficial da pedaleira (--updater ou PEDALFORGE_UPDATER)":
        "point to the pedal's official updater (--updater or PEDALFORGE_UPDATER)",
    "updater original nao encontrado: {p}": "original updater not found: {p}",
    "nao e um updater oficial conhecido (SHA-256): {p}\nSuportados:\n{names}":
        "not a known official updater (SHA-256): {p}\nSupported:\n{names}",
    "o updater e o da {found}, mas a imagem e para a {pedal}": "the updater is the {found}'s, but the image is for the {pedal}",
    "o recurso BIN do updater nao e o {version} esperado": "the updater's BIN resource is not the expected {version}",
    "no lugar": "in place",
    "acrescentado no fim da .rsrc (RVA {rva})": "appended to the end of .rsrc (RVA {rva})",
    "esta imagem foi feita a partir do firmware da {other}, mas o updater e o da {pedal}":
        "this image was built from the {other}'s firmware, but the updater is the {pedal}'s",
    "Escolha o firmware (.bin)": "Pick the firmware (.bin)",
    "Firmware Zoom (stream AIS)": "Zoom firmware (AIS stream)",
    "Escolha o updater oficial da mesma pedaleira (.exe)": "Pick the official updater of the same pedal (.exe)",
    "Firmware recusado": "Firmware rejected",
    "RECUSADO:": "REJECTED:",
    "\nRecurso no updater: {mode}.": "\nResource in the updater: {mode}.",
    "\nupdater montado em {p}": "\nupdater built at {p}",
    "{pedal} - confirmar firmware": "{pedal} - confirm firmware",
    # --- core messages
    "no maximo {n} IRs": "at most {n} IRs",
    "{filename}: pontos tem de ser um de {taps}": "{filename}: taps must be one of {taps}",
    "{filename}: canal invalido": "{filename}: invalid channel",
    "o nome precisa de 3 linhas": "the name needs 3 lines",
    "linha {n} ('{text}') passa de {lim} caracteres": "line {n} ('{text}') is longer than {lim} characters",
    "'{text}': use so letras, numeros e simbolos simples (sem acentos, aspas ou \\)":
        "'{text}': use only letters, digits and simple symbols (no accents, quotes or \\)",
    "o nome nao pode ficar vazio": "the name can't be empty",
    "{filename}: arquivo sem amostras": "{filename}: file has no samples",
    "este arquivo nao e um updater oficial suportado (SHA-256 diferente). Suportados:\n{entries}":
        "this file is not a supported official updater (SHA-256 differs). Supported:\n{entries}",
    "recurso BIN nao encontrado no updater": "BIN resource not found in the updater",
    "o firmware dentro do updater nao e o {version} esperado":
        "the firmware inside the updater is not the expected {version}",
    "ajuste instavel (raio {radius:.5f}); tente outro IR": "unstable fit (radius {radius:.5f}); try another IR",
    "arquivo de projeto desconhecido": "unknown project file",
    "escolha uma pasta de saida fora da pasta do projeto PedalForge":
        "choose an output folder outside the PedalForge project folder",
    "nada a fazer: adicione IRs ao CabIR ou troque algum CAB": "nothing to do: add IRs to CabIR or swap a CAB",
    "no maximo {n} IRs no CabIR": "at most {n} IRs in CabIR",
    "IR {k}: {filename} -> {taps} pontos, '{name}', cauda cortada {tail_cut:.2f}%":
        "IR {k}: {filename} -> {taps} taps, '{name}', tail cut {tail_cut:.2f}%",
    "nao cabe: faltam {n} B na secao nova": "does not fit: {n} B short in the new section",
    "secao nova: {n} de {size} B ({free} B livres)": "new section: {n} of {size} B ({free} B free)",
    "sem espaço para o processamento liberado ({n} B): use um IR a menos": "no room for the unlocked processing ({n} B): use one IR less",
    "processamento liberado: {mhz} MHz, limite de DSP {limit:g}": "unlocked processing: {mhz} MHz, DSP limit {limit:g}",
    "CAB {n}: ajustando {filename} ...": "CAB {n}: fitting {filename} ...",
    "CAB {n}: {filename}, erro RMS {rms} dB": "CAB {n}: {filename}, RMS error {rms} dB",
    "textos que nao existem no firmware: {texts}": "texts not in the firmware: {texts}",
    "rotulo do CAB {n}: {error}": "CAB {n} label: {error}",
    "{script} recusou a imagem (veja o registro)": "{script} rejected the image (see the log)",
    "o NAM ainda não existe na {pedal}": "NAM does not exist on the {pedal} yet",
    "no maximo {n} IRs no NAM": "at most {n} IRs in NAM",
    "captura: {filename} ({gear})": "capture: {filename} ({gear})",
    "IR {k}: {filename}, erro RMS {rms} dB": "IR {k}: {filename}, RMS error {rms} dB",
}


def verify(files):
    """Problems in the t("...") calls of the given files: missing EN entries, mismatched fields, unused entries."""
    import ast
    import string
    fields = lambda s: sorted(f for _, f, _, _ in string.Formatter().parse(s) if f)
    used_keys, errors = set(), []
    for fname in files:
        tree = ast.parse(open(fname, encoding="utf-8").read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "t" and n.args:
                keys, stack = [], [n.args[0]]
                while stack:                                     # literal, or literals inside (nested) a if c else b
                    a = stack.pop()
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        keys.append(a.value)
                    elif isinstance(a, ast.IfExp):
                        stack += [a.body, a.orelse]
                for k in keys:
                    used_keys.add(k)
                    if k not in EN:
                        errors.append(f"{fname}:{n.lineno}: no translation: {k!r}")
                    elif fields(k) != fields(EN[k]):
                        errors.append(f"{fname}:{n.lineno}: fields differ: {k!r}")
                    kw = sorted(x.arg for x in n.keywords)
                    if fields(k) and sorted(set(fields(k))) != kw:
                        errors.append(f"{fname}:{n.lineno}: fields {fields(k)} vs arguments {kw}: {k!r}")
    leftover = [k for k in EN if k not in used_keys and k not in DYNAMIC_KEYS]
    errors += [f"no translation: {k!r}" for k in DYNAMIC_KEYS if k not in EN]
    return errors, leftover


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")   # CI's console is cp1252 (no ✓/✗)
    here = Path(__file__).resolve().parent
    errors, leftover = verify([here / f for f in ("core.py", "update.py", "pedals.py", "zoom_usb.py")])
    print("\n".join(errors) or "ok: every text has a translation")
    if leftover:
        print("unused entries:", leftover)
    raise SystemExit(1 if errors else 0)
