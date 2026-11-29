"""
g3_i18n.py - interface language for the G3 loader (Portuguese or English).

The Portuguese text is the key: t("texto {x}", x=1) returns it as is in Portuguese,
or the English entry from EN, formatted with the same fields. A missing entry falls
back to Portuguese, so nothing breaks; `python g3_i18n.py` lists missing entries and
entries whose {fields} differ from the Portuguese.
"""
import locale

IDIOMAS = {"pt": "Português", "en": "English"}
DINAMICOS = ("esquerdo", "direito", "media")      # translated from a variable (channel values stored in projects)
LANG = "pt"


def idioma_sistema():
    """'pt' if Windows/the system is in Portuguese, otherwise 'en'."""
    try:
        import ctypes
        nome = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
    except Exception:                                            # noqa: BLE001
        nome = (locale.getlocale()[0] or "")
    return "pt" if nome.lower().startswith(("pt", "portuguese")) else "en"


def define(lang):
    global LANG
    LANG = lang if lang in IDIOMAS else "pt"


def t(s, **kw):
    if LANG == "en":
        s = EN.get(s, s)
    return s.format(**kw) if kw else s


EN = {
    # --- startup / fatal errors
    "Loader G3 - erro ao abrir": "G3 Loader - error on startup",
    "Loader G3 - erro": "G3 Loader - error",
    "{erro}\n\nDetalhes em {arquivo}": "{erro}\n\nDetails in {arquivo}",
    "stompsmith - loader de IRs da Zoom G3 (2.10)": "stompsmith - Zoom G3 (2.10) IR loader",
    # --- top bar
    "Updater oficial 2.10:": "Official 2.10 updater:",
    "Procurar...": "Browse...",
    "Idioma:": "Language:",
    "✗ não confere": "✗ does not match",
    "✓ 2.10 original conferido": "✓ original 2.10 verified",
    ("Atenção: esta versão do CabIR (montada pelo loader, até {n} IRs) ainda não foi gravada num pedal real. "
     "Antes de gravar, faça o backup da flash (docs/hardware/backup-flash.md) e tenha à mão uma imagem que já "
     "funcionou ou o updater original para voltar."):
    ("Warning: this CabIR version (built by the loader, up to {n} IRs) has not been flashed to a real pedal yet. "
     "Before flashing, back up the flash (docs/hardware/backup-flash.md) and keep an image that already worked, or "
     "the original updater, at hand to go back."),
    # --- tabs
    "  CabIR: IRs  ": "  CabIR: IRs  ",
    "  IR no lugar de um CAB  ": "  IR in place of a CAB  ",
    # --- memory panel
    "Memória": "Memory",
    ("Seção nova: {total} de {limite} usados, {livre} livres  |  IRs: {n} de {nmax}  |  cabe mais: {a} de 1024, "
     "{b} de 512 ou {c} de 256 pontos"):
    ("New section: {total} of {limite} used, {livre} free  |  IRs: {n} of {nmax}  |  room for: {a} of 1024, "
     "{b} of 512 or {c} of 256 taps"),
    "NÃO CABE: faltam {falta}. Diminua os pontos de algum IR ou remova um IR.":
        "DOES NOT FIT: {falta} short. Reduce the taps of an IR or remove an IR.",
    ("Fixo do CabIR (interface, filtros, banco e nomes): {fixo}  |  arte do display: {arte}  |  código de áudio na "
     "área do Bomber: {codigo} de {limite}  |  trocas de CAB: {cabs} (0 B)"):
    ("CabIR fixed part (UI, filters, bank and names): {fixo}  |  display art: {arte}  |  audio code in Bomber's "
     "area: {codigo} of {limite}  |  CAB swaps: {cabs} (0 B)"),
    "arte": "art",
    # --- bottom bar
    "Abrir projeto...": "Open project...",
    "Salvar projeto...": "Save project...",
    "Enviar para a pedaleira...": "Send to the pedal...",
    "Gerar .bin": "Build .bin",
    "Trocar pasta...": "Change folder...",
    "Salvar em: {pasta}": "Save to: {pasta}",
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
    "Erro: {erro}": "Error: {erro}",
    "erro ao ler o IR": "error reading the IR",
    "  (perde pouco)": "  (loses little)",
    "  (perde parte do som: considere mais pontos)": "  (loses part of the sound: consider more taps)",
    "  (perde bastante: use mais pontos)": "  (loses a lot: use more taps)",
    "Original: {ms:.0f} ms, {fs} Hz, {canais} canal(is)": "Original: {ms:.0f} ms, {fs} Hz, {canais} channel(s)",
    "Usando {pontos} pontos = {ms:.1f} ms, ocupa {tam}": "Using {pontos} taps = {ms:.1f} ms, takes {tam}",
    "Energia cortada no fim: {cauda:.2f}%{aviso}": "Energy cut at the end: {cauda:.2f}%{aviso}",
    "Erro de quantização (int16): {erro:.0f} dB": "Quantization error (int16): {erro:.0f} dB",
    "Nome: {erro}": "Name: {erro}",
    "IR inteiro": "full IR",
    "{pontos} pontos (no pedal)": "{pontos} taps (on the pedal)",
    "O CabIR aceita no máximo {n} IRs.": "CabIR takes at most {n} IRs.",
    "Escolha os IRs (.wav)": "Choose the IRs (.wav)",
    "Todos": "All",
    "Só cabem mais {n} IR(s); os outros foram ignorados.": "Only {n} more IR(s) fit; the others were ignored.",
    "+ {arquivo} ({pontos} pontos)": "+ {arquivo} ({pontos} taps)",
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
    "CAB {n}: erro: {erro}": "CAB {n}: error: {erro}",
    "CAB {n}: o IR ou o canal mudou durante o ajuste; resultado descartado":
        "CAB {n}: the IR or the channel changed during the fit; result discarded",
    "CAB {n}: ajuste pronto, erro RMS {rms} dB (máx. {mx} dB)": "CAB {n}: fit done, RMS error {rms} dB (max {mx} dB)",
    "CAB {n}: ajustando {arquivo} (alguns segundos)...": "CAB {n}: fitting {arquivo} (a few seconds)...",
    "Escolha o updater oficial primeiro.": "Choose the official updater first.",
    "selecione um CAB": "select a CAB",
    "Rótulo: {erro}": "Label: {erro}",
    "não existe no firmware: {textos}": "not in the firmware: {textos}",
    "CAB original": "original CAB",
    "ajuste ({rms} dB RMS)": "fit ({rms} dB RMS)",
    "sem troca neste CAB": "no swap on this CAB",
    "clique em 'Ajustar agora'": "click 'Fit now'",
    "a ajustar": "to fit",
    # --- tasks / project
    "Espere a tarefa atual terminar.": "Wait for the current task to finish.",
    "Escolha o updater oficial da G3 (Zoom G3v2 G3X System v2.10 Updater.exe)":
        "Choose the official G3 updater (Zoom G3v2 G3X System v2.10 Updater.exe)",
    "Updater da Zoom": "Zoom updater",
    "Salvar projeto": "Save project",
    "Abrir projeto": "Open project",
    "Projeto do loader": "Loader project",
    "projeto salvo: {p}": "project saved: {p}",
    "arquivos de IR não encontrados:\n{lista}": "IR files not found:\n{lista}",
    "Não abri o projeto:\n{erro}": "Could not open the project:\n{erro}",
    "projeto aberto: {p}": "project opened: {p}",
    # --- build / send
    "nenhuma pasta escolhida": "no folder chosen",
    "a pasta fica dentro do projeto stompsmith": "the folder is inside the stompsmith project",
    "o caminho não é uma pasta": "the path is not a folder",
    "Pasta onde salvar o .bin (fora da pasta do stompsmith)": "Folder to save the .bin in (outside the stompsmith folder)",
    "Escolha outra pasta: {erro}.": "Choose another folder: {erro}.",
    "ERRO: {erro}": "ERROR: {erro}",
    "A imagem não foi gerada:\n{erro}": "The image was not built:\n{erro}",
    "pronto: {p}": "done: {p}",
    "Imagem gerada:\n{p}\n\nUse 'Enviar para a pedaleira' para gravar.":
        "Image built:\n{p}\n\nUse 'Send to the pedal' to flash it.",
    "gerando a imagem...": "building the image...",
    "Primeiro é preciso gerar o .bin com as escolhas atuais. Gerar agora?":
        "The .bin must be built with the current choices first. Build it now?",
    "Firmware recusado:\n{erro}": "Firmware rejected:\n{erro}",
    "\n\nATENÇÃO: esta versão do CabIR ainda não foi testada num pedal real. Tenha o backup da flash antes de continuar.":
        "\n\nWARNING: this CabIR version has not been tested on a real pedal yet. Have the flash backup before going on.",
    ("\n\nNo pedal: POWER em OFF, segure os dois PATCH SELECT (▼ e ▲) e conecte o USB até aparecer "
     "'Ready for version update!'. Depois clique em Execute no updater que vai abrir."):
    ("\n\nOn the pedal: POWER OFF, hold both PATCH SELECT buttons (▼ and ▲) and plug in USB until "
     "'Ready for version update!' appears. Then click Execute in the updater that will open."),
    " - enviar": " - send",
    "\n\nAbrir o updater agora?": "\n\nOpen the updater now?",
    "updater aberto: {p}": "updater opened: {p}",
    "Há alterações que não foram salvas nem geradas. Sair mesmo assim?":
        "There are changes that were neither saved nor built. Quit anyway?",
    # --- g3_atualizar.resumo (send confirmation)
    "Firmware: {p}": "Firmware: {p}",
    "Tamanho: {n} bytes (flash {ini:#x}..{fim:#x}; livre ate o limite {lim:#x}: {livre} B)":
        "Size: {n} bytes (flash {ini:#x}..{fim:#x}; free up to the {lim:#x} limit: {livre} B)",
    "Secoes AIS: {n}": "AIS sections: {n}",
    "E o firmware ORIGINAL 2.10 da Zoom.": "This is Zoom's ORIGINAL 2.10 firmware.",
    "Firmware MODIFICADO.": "MODIFIED firmware.",
    "relatorio.json confere: {n} bytes alterados, {p} alteracoes.": "relatorio.json matches: {n} bytes changed, {p} patches.",
    "ATENCAO: relatorio.json ao lado NAO corresponde a este .bin.":
        "WARNING: the relatorio.json next to it does NOT match this .bin.",
    "relatorio.json ilegivel: {erro}": "relatorio.json unreadable: {erro}",
    # --- g3_loader_nucleo messages
    "no maximo {n} IRs": "at most {n} IRs",
    "{arquivo}: pontos tem de ser um de {pontos}": "{arquivo}: taps must be one of {pontos}",
    "{arquivo}: canal invalido": "{arquivo}: invalid channel",
    "o nome precisa de 3 linhas": "the name needs 3 lines",
    "linha {n} ('{texto}') passa de {lim} caracteres": "line {n} ('{texto}') is longer than {lim} characters",
    "'{texto}': use so letras, numeros e simbolos simples (sem acentos, aspas ou \\)":
        "'{texto}': use only letters, digits and simple symbols (no accents, quotes or \\)",
    "o nome nao pode ficar vazio": "the name can't be empty",
    "{arquivo}: arquivo sem amostras": "{arquivo}: file has no samples",
    "este arquivo nao e o updater oficial 'Zoom G3v2 G3X System v2.10 Updater.exe' (SHA-256 diferente)":
        "this file is not the official 'Zoom G3v2 G3X System v2.10 Updater.exe' (SHA-256 differs)",
    "recurso BIN nao encontrado no updater": "BIN resource not found in the updater",
    "o firmware dentro do updater nao e o 2.10 esperado": "the firmware inside the updater is not the expected 2.10",
    "ajuste instavel (raio {raio:.5f}); tente outro IR": "unstable fit (radius {raio:.5f}); try another IR",
    "arquivo de projeto desconhecido": "unknown project file",
    "escolha uma pasta de saida fora da pasta do projeto stompsmith":
        "choose an output folder outside the stompsmith project folder",
    "nada a fazer: adicione IRs ao CabIR ou troque algum CAB": "nothing to do: add IRs to CabIR or swap a CAB",
    "no maximo {n} IRs no CabIR": "at most {n} IRs in CabIR",
    "IR {k}: {arquivo} -> {pontos} pontos, '{nome}', cauda cortada {cauda:.2f}%":
        "IR {k}: {arquivo} -> {pontos} taps, '{nome}', tail cut {cauda:.2f}%",
    "nao cabe: faltam {n} B na secao nova": "does not fit: {n} B short in the new section",
    "secao nova: {n} de {tam} B ({livre} B livres)": "new section: {n} of {tam} B ({livre} B free)",
    "CAB {n}: ajustando {arquivo} ...": "CAB {n}: fitting {arquivo} ...",
    "CAB {n}: {arquivo}, erro RMS {rms} dB": "CAB {n}: {arquivo}, RMS error {rms} dB",
    "textos que nao existem no firmware: {textos}": "texts not in the firmware: {textos}",
    "rotulo do CAB {n}: {erro}": "CAB {n} label: {erro}",
    "g3_rebuild_image.py recusou a imagem (veja o registro)": "g3_rebuild_image.py rejected the image (see the log)",
}


def verifica(arquivos):
    """Problems in the t("...") calls of the given files: missing EN entries, mismatched fields, unused entries."""
    import ast
    import string
    campos = lambda s: sorted(f for _, f, _, _ in string.Formatter().parse(s) if f)
    usados, erros = set(), []
    for arq in arquivos:
        arvore = ast.parse(open(arq, encoding="utf-8").read())
        for n in ast.walk(arvore):
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "t" and n.args:
                chaves, pilha = [], [n.args[0]]
                while pilha:                                     # literal, or literals inside (nested) a if c else b
                    a = pilha.pop()
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        chaves.append(a.value)
                    elif isinstance(a, ast.IfExp):
                        pilha += [a.body, a.orelse]
                for k in chaves:
                    usados.add(k)
                    if k not in EN:
                        erros.append(f"{arq}:{n.lineno}: sem traducao: {k!r}")
                    elif campos(k) != campos(EN[k]):
                        erros.append(f"{arq}:{n.lineno}: campos diferentes: {k!r}")
                    kw = sorted(x.arg for x in n.keywords)
                    if campos(k) and sorted(set(campos(k))) != kw:
                        erros.append(f"{arq}:{n.lineno}: campos {campos(k)} x argumentos {kw}: {k!r}")
    sobra = [k for k in EN if k not in usados and k not in DINAMICOS]
    erros += [f"sem traducao: {k!r}" for k in DINAMICOS if k not in EN]
    return erros, sobra


if __name__ == "__main__":
    from pathlib import Path
    aqui = Path(__file__).resolve().parent
    erros, sobra = verifica([aqui / f for f in ("g3_loader.py", "g3_loader_nucleo.py", "g3_atualizar.py")])
    print("\n".join(erros) or "ok: todos os textos tem traducao")
    if sobra:
        print("entradas sem uso:", sobra)
    raise SystemExit(1 if erros else 0)
