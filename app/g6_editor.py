"""Patches page of the Zoom G6, as in the approved mockup: the 240 patches in banks of 4, the chain of the open one, its DSP use
and its knobs. The patches come from the reading that the Firmware page does (G6Page.read); after it, G6Live keeps the open patch
and the pedal together: knobs and on/off are heard at once. Salvar stores the open patch, after a backup."""
import copy
import math
import time
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEventLoop, QPoint, QPointF, QRegularExpression, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QRegularExpressionValidator
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from . import g6_tone, settings, theme
from .ai_panel import AiPanel
from .editor import ChainStrip, DropDelegate, DspMeter, PatchList, Toggle, WheelSlider, fold, popup_menu
from .firmware import frame, label, restyle
from .g6_board import GROUPS, SLOTS, ChainRow, FootRow, SlotCard, chain
from .g6_library import Entry, Library
from .g6_looks import light_of
from .g6_page import g6_catalogue, g6_chain, g6_control, g6_patch, nam_file, nam_setup, ptcf
from .g6_rhythm import RhythmPanel
from .i18n import t

BANK = 4
NUMBER, CHANGED = Qt.UserRole, Qt.UserRole + 1


class ChangedDelegate(DropDelegate):
    """Also a dot at the right of the patch with changes not stored."""

    def paint(self, p, option, index):
        super().paint(p, option, index)
        if index.data(CHANGED):
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.ACCENT))
            p.drawEllipse(QPointF(option.rect.right() - 12, option.rect.center().y() + 0.5), 4, 4)
            p.restore()


def patch_name(patch):
    free = all(b.effect == ptcf.EMPTY for b in patch.blocks)
    return (t("Vazio", "Empty"), True) if free and patch.name in ("", "Empty") else (patch.name or "---", False)


class TempoBox(QSpinBox):
    """The tempo in BPM. The wheel does nothing unless it was clicked first."""

    def __init__(self):
        super().__init__()
        self.setRange(g6_control.TEMPOS[0], g6_control.TEMPOS[-1])
        self.setObjectName("tempo")
        self.setSuffix(" BPM")
        self.setButtonSymbols(QSpinBox.NoButtons)    # typed, or the arrow keys
        self.setKeyboardTracking(False)              # a typed number goes out when it is complete
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(t("Andamento da G6", "G6 tempo"))

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()


class G6Patches(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win, self.source, self.pedal = win, win.g6_page, win.g6_live
        self.setObjectName("page")
        self.state = None                            # the nam_setup.State on screen; it stays when the pedal goes away
        self.patches = []                            # as stored on the pedal
        self.patch = None                            # the open one, with the changes not stored
        self.shown = {}                              # {block: on} on the pedal, see Slot.on
        self.live = "off"                            # "opening": waiting for the pedal to be in this patch; "on"
        self.changed = False                         # changes not stored
        self.fx_clip = None                          # the effect to paste: a Unit
        self.entries = []                            # the library's effects
        self.new_name = None                         # typed here and not stored yet: it is stored with the other changes
        self.clip = None                             # the number of the patch to paste
        self.doing, self.done = "", None             # while storing: what the banner says; what to do once it is stored
        self.saving_to = None                        # the file for the backup of every patch, while they are read
        self.storing = False                         # Salvar is on its way; the window stays open meanwhile
        self.backup = None                           # the open patch was just stored: the file with it as it was before
        self.asking = False                          # leave() waits for the patch as the pedal has it now
        self.undoing = self.stuck = False            # an undo is on its way; one did not undo everything
        self.number, self.sel = 1, 0                 # the open patch (1 to 240) and the chosen Slot of its chain
        self.slots, self.cards, self.knobs = [], [], []
        self.giving = False                          # the footswitches are being given: a click on an effect gives or takes one
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._side())
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self._main())
        self.page_scroll = scroll
        row.addWidget(scroll, 1)
        self.source.changed.connect(self._follow)
        self.pedal.opened.connect(self._opened)
        self.pedal.patch.connect(self._reread)
        self.pedal.knob.connect(self._turned_there)
        self.pedal.autosave.connect(self._autosave_is)
        self.pedal.tempo.connect(self._tempo_is)
        self.pedal.rhythm.connect(self._rhythm_is)
        self.pedal.beat.connect(self.rhythm.show_playing)
        self.pedal.moving.connect(self._moving)
        self.pedal.not_played.connect(self._not_played)
        self.pedal.stored.connect(self._stored)
        self.pedal.not_stored.connect(self._not_stored)
        self.pedal.all_read.connect(self._all_read)
        self.pedal.progress.connect(self._progress)
        self.pedal.lost.connect(self._lost)
        self._follow()

    # ------------------------------------------------------------ layout
    def _side(self):
        side, v = frame("side", (14, 16, 14, 14), 10)
        side.setFixedWidth(240)
        v.addWidget(label("PATCHES", "caps"))
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(t("Buscar patch", "Search patch"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        v.addWidget(self.search)
        self.list = PatchList()
        self.list.setObjectName("patchList")
        self.list.setItemDelegate(ChangedDelegate(self.list))
        self.list.itemClicked.connect(self._picked)
        self.list.key_picked.connect(self._picked)
        self.list.menu_requested.connect(self._patch_menu)
        self.list.clip_action.connect(self._patch_clip)
        self.list.rename_requested.connect(self._name_typed)
        for signal, fn in ((self.list.swap_requested, self._swap_patches), (self.list.move_requested, self._move_patch),
                           (self.list.copy_requested, self._copy_patch)):
            signal.connect(lambda a, b, fn=fn: fn(a + 1, b + 1))
        v.addWidget(self.list, 1)
        self.none = label(t("Nenhum patch encontrado.", "No patch found."), "faint", wrap=True)
        self.none.hide()
        v.addWidget(self.none)
        self.btn_backup = QPushButton(t("Backup de todos os patches...", "Back up all patches..."))
        self.btn_backup.setToolTip(t("Lê os 240 patches da G6 e guarda todos num arquivo .zip, onde você escolher.",
                                     "Reads the G6's 240 patches and keeps them all in a .zip file, wherever you choose."))
        self.btn_backup.clicked.connect(self._back_up)
        self.btn_restore = QPushButton(t("Restaurar backup...", "Restore backup..."))
        self.btn_restore.setToolTip(t("Abre um backup .zip e grava de volta na G6 os patches que ele tem (antes, guarda uma cópia de como está agora)",
                                      "Opens a .zip backup and writes its patches back to the G6 (first it keeps a copy of how things are now)"))
        self.btn_restore.clicked.connect(self._restore)
        self.btn_export = QPushButton(t("Exportar...", "Export..."))
        self.btn_export.setToolTip(t("Salva o patch aberto (como está na tela) num arquivo .zptc", "Saves the open patch (as it is on screen) to a .zptc file"))
        self.btn_export.clicked.connect(self._export)
        self.btn_import = QPushButton(t("Importar...", "Import..."))
        self.btn_import.setToolTip(t("Abre um .zptc no lugar do patch aberto: toca na hora e só fica gravado com \"Salvar no pedal\"",
                                     "Opens a .zptc in place of the open patch: it plays at once and is only kept with \"Save to pedal\""))
        self.btn_import.clicked.connect(self._import)
        v.addWidget(self.btn_backup)
        v.addWidget(self.btn_restore)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.btn_export)
        row.addWidget(self.btn_import)
        v.addLayout(row)
        self.drag_hint = label(t("Arraste um patch: entre dois, ele muda de posição; em cima de outro, os dois trocam de lugar; "
                                 "com Ctrl, o de baixo vira uma cópia.", "Drag a patch: between two, it moves; onto another, the two swap places; with Ctrl, the one below becomes a copy."), "faint", wrap=True)
        v.addWidget(self.drag_hint)
        tip = t("O andamento da G6 inteira: vale para todos os patches, o ritmo e o looper. Muda na hora e não faz parte do patch.",
                "The tempo of the whole G6: every patch, the rhythm and the looper. It changes at once and is not part of the patch.")
        self.tempo = TempoBox()
        self.tempo.setToolTip(tip)
        self.tempo.valueChanged.connect(lambda bpm: self.pedal.set_tempo(bpm))
        self.tempo.editingFinished.connect(lambda: self.tempo.lineEdit().setModified(False))    # Qt does it only for Enter
        self.btn_tap = QPushButton("Tap")
        self.btn_tap.setToolTip(t("Clique no ritmo da música, pelo menos 2 vezes.\n", "Click along with the music, at least twice.\n") + tip)
        self.btn_tap.pressed.connect(self._tap)
        self.taps = []
        self.tempo_row = QWidget()
        row = QHBoxLayout(self.tempo_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        for w, stretch in ((self.tempo, 1), (self.btn_tap, 0)):
            w.setFixedHeight(40)
            row.addWidget(w, stretch)
        keep = self.tempo_row.sizePolicy()
        keep.setRetainSizeWhenHidden(True)
        self.tempo_row.setSizePolicy(keep)
        self.tempo_row.hide()                        # until the pedal says its tempo
        v.addWidget(self.tempo_row)
        self.autosave = Toggle(t("AUTOSAVE da G6", "G6 AUTOSAVE"))
        self.autosave.setToolTip(t("O ajuste AUTOSAVE da própria G6, o mesmo do menu dela.\nLigado: a G6 grava sozinha as mudanças.",
                                   "The G6's own AUTOSAVE setting, the one in its menu.\nOn: the G6 stores changes by itself."))
        self.autosave.clicked.connect(lambda on: self.pedal.set_autosave(on))
        keep = self.autosave.sizePolicy()
        keep.setRetainSizeWhenHidden(True)           # or the list would shrink over the open patch when it appears
        self.autosave.setSizePolicy(keep)
        self.autosave.hide()                         # until the pedal says how it is
        v.addWidget(self.autosave)
        return side

    def _main(self):
        body = QWidget()
        body.setObjectName("page")
        v = QVBoxLayout(body)
        v.setContentsMargins(22, 16, 22, 20)
        v.setSpacing(14)
        row = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        self.where, self.name = label("", "muted"), QLineEdit()
        self.name.setObjectName("patchName")
        self.name.setMaxLength(ptcf.NAME_LEN)
        self.name.setValidator(QRegularExpressionValidator(QRegularExpression(r'[ !#-\[\]-~]*'), self.name))
        self.name.setAccessibleName(t("Nome do patch", "Patch name"))
        self.name.setToolTip(t("Nome do patch (até 10 caracteres, sem acento). Fica gravado com Salvar no pedal.",
                               "Patch name (up to 10 characters, no accents). It is kept with Save to pedal."))
        self.name.editingFinished.connect(self._renamed)
        col.addWidget(self.where)
        col.addWidget(self.name)
        row.addLayout(col)
        row.addStretch(1)
        self.btn_ai = QPushButton(t("✨ Criar timbre com IA", "✨ Make a tone with AI"))
        self.btn_ai.setToolTip(t("Descreva o som e o seu equipamento: a IA propõe um patch, que toca na hora sem gravar.",
                                 "Describe the sound and your gear: the AI proposes a patch, which plays right away without being stored."))
        self.btn_rhythm = QPushButton(t("Ritmo", "Rhythm"))
        self.btn_rhythm.setToolTip(t("A bateria da G6 e os ajustes do looper", "The G6's drum machine and the looper's settings"))
        for b, name in ((self.btn_ai, "ai"), (self.btn_rhythm, "rhythm")):
            b.setCheckable(True)
            b.clicked.connect(lambda on, name=name: self._open_panel(name if on else None))
            row.addWidget(b, 0, Qt.AlignBottom)
        self.btn_read = QPushButton(t("Ler de novo", "Read again"))
        self.btn_read.setToolTip(t("Lê de novo todos os patches da G6", "Reads all the G6's patches again"))
        self.btn_read.clicked.connect(self.source.read_again)
        row.addWidget(self.btn_read, 0, Qt.AlignBottom)
        self.btn_discard = QPushButton(t("Descartar mudanças", "Discard changes"))
        self.btn_discard.setToolTip(t("Põe o patch de volta como está gravado", "Puts the patch back as it is stored"))
        self.btn_discard.clicked.connect(self.discard)
        row.addWidget(self.btn_discard, 0, Qt.AlignBottom)
        self.btn_store = QPushButton(t("Salvar no pedal", "Save to pedal"))
        self.btn_store.setObjectName("primary")
        self.btn_store.setToolTip(t("Grava este patch na G6. Antes, guarda uma cópia de como ele está.",
                                    "Stores this patch on the G6. First, it keeps a copy of how it is."))
        self.btn_store.clicked.connect(self._save)
        row.addWidget(self.btn_store, 0, Qt.AlignBottom)
        v.addLayout(row)

        self.banner, bv = frame("okBox", (14, 10, 14, 10), 0)
        self.banner_text = label("", "okText", wrap=True)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.banner_text, 1)
        self.btn_connect = QPushButton(t("Conectar", "Connect"))          # as on the G3 and G5
        self.btn_connect.setObjectName("primary")
        self.btn_connect.clicked.connect(self.source.read_again)
        row.addWidget(self.btn_connect)
        bv.addLayout(row)
        v.addWidget(self.banner)

        self.content = QWidget()
        cv = QVBoxLayout(self.content)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(14)
        card, dv = frame("card", (18, 12, 18, 14), 8)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(label(t("DSP do patch", "Patch DSP"), "strong"))
        self.dsp, self.left, self.used = label("", "dspNum"), label("", "muted"), label("", "muted")
        row.addWidget(self.dsp)
        row.addWidget(self.left)
        row.addStretch(1)
        row.addWidget(self.used)
        dv.addLayout(row)
        self.meter = DspMeter()
        self.meter.scale, self.meter.limit = nam_setup.LIMIT, 2 * nam_setup.LIMIT       # the end of the bar is the limit
        dv.addWidget(self.meter)
        cv.addWidget(card)

        board, bv = frame("boardWrap", (16, 10, 16, 14), 8)
        row = QHBoxLayout()
        row.addWidget(label(t("ENTRADA →", "INPUT →"), "boardTitle"))
        row.addStretch(1)
        self.hint = label("", "boardHint")
        row.addWidget(self.hint)
        row.addSpacing(6)
        self.btn_feet = QPushButton()
        self.btn_feet.setObjectName("footMode")
        self.btn_feet.setCheckable(True)
        self.btn_feet.setToolTip(t("Escolher quais efeitos os 4 footswitches da G6 ligam e desligam",
                                   "Choose which effects the G6's 4 footswitches turn on and off"))
        self.btn_feet.clicked.connect(self._give_feet)
        row.addWidget(self.btn_feet)
        row.addSpacing(6)
        row.addWidget(label(t("→ SAÍDA", "→ OUTPUT"), "boardTitle"))
        bv.addLayout(row)
        self.strip = ChainRow()
        self.strip.swapped.connect(self._swap_effects)
        self.strip.moved.connect(self._move_effect)
        scroll = QScrollArea()
        scroll.setObjectName("boardScroll")
        self.feet = FootRow(self.strip)
        self.feet.pressed.connect(self._foot_clicked)
        both = QWidget()
        both.setObjectName("chainRow")
        both.setStyleSheet("QWidget#chainRow { background: transparent; }")
        column = QVBoxLayout(both)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.strip)
        column.addWidget(self.feet)
        column.addStretch(1)
        scroll.setWidget(both)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedHeight(SlotCard.HEIGHT + self.feet.height() + 12)
        self.strip.dragged_to.connect(lambda x: self.board_scroll.ensureVisible(x, 0, 60, 0))
        self.board_scroll = scroll
        bv.addWidget(scroll)
        self.chain = ChainStrip(SLOTS, self._card_clicked, knob=False)       # the small chain, as on the G3 and G5
        self.chain.swap_requested.connect(self._swap_effects)
        self.chain.move_requested.connect(self._move_effect)
        bv.addWidget(self.chain)
        cv.addWidget(board)

        card, kv = frame("card", (18, 14, 18, 16), 12)
        self.fx_card = card
        self.fx, self.fx_text = label("", "h2"), label("", "muted", wrap=True)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.fx, 1)
        self.btn_left, self.btn_right, self.btn_remove = QPushButton("←"), QPushButton("→"), QPushButton(t("Tirar", "Remove"))
        for b, tip, kind in ((self.btn_left, t("Mover para a esquerda", "Move left"), "left"),
                             (self.btn_right, t("Mover para a direita", "Move right"), "right"),
                             (self.btn_remove, t("Tirar este efeito do patch", "Take this effect out of the patch"), "delete")):
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.clicked.connect(lambda _=False, kind=kind: self._effect_clip(self.sel, kind))
            row.addWidget(b)
        kv.addLayout(row)
        kv.addWidget(self.fx_text)
        self.knob_grid = QGridLayout()
        self.knob_grid.setHorizontalSpacing(28)
        self.knob_grid.setVerticalSpacing(10)
        self.knob_grid.setColumnStretch(0, 1)
        self.knob_grid.setColumnStretch(1, 1)
        kv.addLayout(self.knob_grid)
        kv.addStretch(1)
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(card, 3)
        self.library = Library(bool(self.win.cfg["library_fit_only"]))
        self.library.chosen.connect(self._use_effect)
        self.library.refused.connect(lambda text: self.win.statusBar().showMessage(text, 6000))
        self.library.fit_only_set.connect(self._set_fit_only)
        row.addWidget(self.library, 2)
        self.ai, self.rhythm = AiPanel(self), RhythmPanel()   # they take the library's place while open
        self.beating = False                                  # the rhythm was started here
        self.rhythm.play.connect(self._beat)
        self.rhythm.changed.connect(self.pedal.set_rhythm)
        for w in (self.ai, self.rhythm):
            w.closed.connect(lambda: self._open_panel(None, asked=True))
            w.hide()
            row.addWidget(w, 2)
        cv.addLayout(row)
        v.addWidget(self.content)
        v.addStretch(1)
        return body

    # ------------------------------------------------------------ the reading, done by the Firmware page
    def _follow(self):
        page = self.source
        if page.state is not None and page.state is not self.state:
            self.state = page.state
            self.patches = [ptcf.Patch(data) for data in self.state.stored]
            self.patch, self.shown, self.live = copy.deepcopy(self.patches[self.number - 1]), {}, "off"
            self.new_name, self.backup = None, None
            self.ai.let_go()
            self.entries = self._effects()
            self._fill_list()
            self._show()
        if not page.port_free:
            if self.live != "off":                   # the Firmware page has the port now
                self.live = "off"
                self._show()
        elif self.live == "off" and self.win.is_g6 and self.win.root.currentIndex() == 1:
            self.live = "opening"
            self.pedal.start(self.patches)
        self._banner()

    def resume(self):
        """Called when a page of the G6 is shown: the live connection comes back after the start screen."""
        if self.live != "off" and not self.pedal.running:
            self.live = "off"
        self._follow()

    def _banner(self):
        page = self.source
        phase, box, name = page.phase, "okBox", "okText"
        if phase in ("unread", "reading"):
            done, total = page.progress.value(), page.progress.maximum()
            text = t("Lendo os patches da G6...", "Reading the G6's patches...") + (f" {done} / {total}" if done > 0 and total else "")
            box, name = "banner", "muted"
        elif phase == "writing":
            text = t("Gravando o NAM na G6...", "Writing NAM to the G6...")
            box, name = "banner", "muted"
        elif phase == "done":
            text = t("NAM gravado na G6. Agora desligue e ligue a G6.", "NAM is on the G6. Now turn the G6 off and on.")
        elif page.state is None:
            text = page.problem.replace(t("Tentar de novo", "Try again"), t("Conectar", "Connect"))      # the buttons' names
            box, name = "dangerBox", "dangerText"
            if self.patches:
                text += t(" Os patches abaixo são da última leitura.", " The patches below are from the last reading.")
        elif phase == "error" and not page.port_free:
            text, box, name = page.problem.replace(t("Tentar de novo", "Try again"), t("Conectar", "Connect")), "dangerBox", "dangerText"
        elif self.storing:
            text = self.doing
            box, name = "banner", "muted"
        elif self.backup:
            text = t("<b>Salvo na G6.</b> O PedalForge guardou uma cópia de como o patch estava antes.",
                     "<b>Saved to the G6.</b> PedalForge kept a copy of the patch as it was before.")
        elif self.live != "on":
            text, box, name = t("Abrindo o patch na G6...", "Opening the patch on the G6..."), "banner", "muted"
        elif self.stuck:
            text, box, name = t("<b>Nem tudo voltou como estava.</b> Escolha outro patch e volte para este.",
                                "<b>Not everything went back.</b> Choose another patch and come back to this one."), "warnBox", "warnText"
        elif self.changed:
            text = t("<b>Tocando na G6.</b> O AUTOSAVE da G6 está ligado: ela pode gravar estas mudanças sozinha.",
                     "<b>Playing on the G6.</b> The G6's AUTOSAVE is on: it may store these changes by itself.") \
                if self.autosave.isChecked() else \
                t("<b>Tocando na G6.</b> As mudanças ainda não estão salvas.",
                  "<b>Playing on the G6.</b> The changes are not saved yet.")
            box, name = "warnBox", "warnText"
        else:
            text = t("<b>Ao vivo.</b> O que você girar aqui toca na hora na G6.",
                     "<b>Live.</b> What you turn here is heard at once on the G6.")
        self.banner_text.setText(text)
        self.banner.setToolTip(str(self.backup) if self.backup and phase == "ready" and not self.storing else "")
        if self.banner.objectName() != box:
            restyle(self.banner, box)
            restyle(self.banner_text, name)
        apart = phase == "done" or phase == "error" and not page.port_free or page.state is None and phase not in ("unread", "reading", "writing")
        self.btn_connect.setVisible(apart)
        self.btn_read.setEnabled(not apart and phase not in ("unread", "reading", "writing") and not self.storing)
        ready = self.live == "on" and not self.storing
        self.autosave.setEnabled(ready)
        self.tempo_row.setEnabled(ready)
        self.name.setReadOnly(not ready)
        self.btn_discard.setEnabled(ready and self.changed)
        self.btn_store.setEnabled(ready and self.changed)
        if self.giving and not ready:
            self._give_feet(False)
            return
        self.strip.drag_enabled = self.chain.drag_enabled = ready and not self.giving
        self.library.setEnabled(ready and not self.giving)
        self.ai.setEnabled(ready and not self.giving)
        self.rhythm.setEnabled(ready)
        self.btn_ai.setEnabled(self.btn_ai.isChecked() or ready and not self.giving)
        self.btn_rhythm.setEnabled(self.btn_rhythm.isChecked() or ready)
        self.fx_card.setEnabled(not self.giving)
        self.btn_feet.setEnabled(ready)
        self.btn_feet.setChecked(self.giving)
        self.btn_feet.setText(t("Concluir", "Done") if self.giving else t("Editar footswitches", "Edit footswitches"))
        self._effect_buttons()
        self.content.setEnabled(not self.storing)
        self.list.setEnabled(not self.storing)
        self.list.drag_enabled = ready
        for b in (self.btn_backup, self.btn_restore, self.btn_export, self.btn_import):
            b.setEnabled(ready)
        self.hint.setText(
                          (t("Os 4 estão em uso. Clique num efeito aceso para liberar um.", "All 4 are in use. Click a lit effect to free one.")
                           if len(g6_chain.on_foot(self.patch)) == 4 else
                           t("Clique nos efeitos que você quer ligar com o pé.", "Click the effects you want to turn on with your foot."))
                          if self.giving else
                          t("Clique num efeito para editar · arraste: entre dois, ele vai para lá; sobre outro, trocam de lugar",
                            "Click an effect to edit it · drag it: between two, it goes there; onto another, they swap places") if self.live == "on" else
                          t("Clique num efeito para ver os botões", "Click an effect to see its knobs"))
        self.content.setVisible(bool(self.patches))
        self.search.setEnabled(bool(self.patches))

    def _fill_list(self):
        self.list.blockSignals(True)
        self.list.clear()
        for n, patch in enumerate(self.patches, 1):
            if n % BANK == 1:
                head = QListWidgetItem(t(f"Banco {n // BANK + 1}", f"Bank {n // BANK + 1}"))
                head.setFlags(Qt.NoItemFlags)
                head.setForeground(QColor(theme.TEXT2))
                self.list.addItem(head)
            name, free = patch_name(patch)
            it = QListWidgetItem(f"{n:03d}   {name}")
            it.setData(NUMBER, n)
            if free:
                it.setForeground(QColor(theme.TEXT2))
            self.list.addItem(it)
            if n == self.number:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self._filter()
        self.list.scrollToItem(self.list.currentItem(), QListWidget.PositionAtCenter)

    def _filter(self, *_):
        want, head, any_shown = fold(self.search.text().strip()), None, False
        for k in range(self.list.count()):
            it = self.list.item(k)
            if it.data(NUMBER) is None:
                head = it
                head.setHidden(True)
                continue
            hit = want in fold(it.text())
            it.setHidden(not hit)
            if hit:
                head.setHidden(False)
                any_shown = True
        self.none.setVisible(bool(self.patches) and not any_shown)

    def _picked(self, item, _before=None):
        if item is not None and item.data(NUMBER):
            number = item.data(NUMBER)
            QTimer.singleShot(0, self, lambda: self._go_to(number))       # a question may come, and not in the middle of the click

    def _go_to(self, number):
        if number == self.number:
            return
        name = f"{number:03d} {patch_name(self.patches[number - 1])[0]}"
        if self.leave(t(f"Ao abrir {name}", f"When {name} opens")):
            self.open(number)
        else:
            self._mark_row()

    def open(self, number):
        """Opens this patch here and, with the pedal live, on the pedal."""
        self.number, self.sel, self.patch, self.shown = number, 0, copy.deepcopy(self.patches[number - 1]), {}
        self.new_name, self.backup = None, None
        if self.live != "off":
            self.live = "opening"
            self.pedal.select(number)
        self._mark_row()
        self._show()
        self._banner()

    def _item(self, number):
        return next(it for it in map(self.list.item, range(self.list.count())) if it.data(NUMBER) == number)

    def _mark_row(self):
        self.list.blockSignals(True)
        self.list.setCurrentItem(self._item(self.number))
        self.list.blockSignals(False)

    # ------------------------------------------------------------ changes not stored
    def leave(self, when):
        """Before the open patch is left (when: "Ao abrir ..."): True to go on. The changes are stored, or undone on the pedal (its
        AUTOSAVE could keep them)."""
        self._renamed()
        self._ask_pedal()
        if self.live != "on" or not self.changed:
            return True
        number, name = self.number, self.new_name or patch_name(self.patch)[0]
        box = QMessageBox(QMessageBox.Question, "PedalForge", t(
            f"O patch {self.number:03d} ({name}) tem mudanças que não foram salvas.",
            f"Patch {self.number:03d} ({name}) has changes that were not saved."), parent=self.win)
        box.setTextFormat(Qt.PlainText)
        box.setInformativeText(when + t(", as mudanças não salvas se perdem.", ", the changes not saved are lost."))
        keep = box.addButton(t("Salvar", "Save"), QMessageBox.AcceptRole)
        go = box.addButton(t("Descartar", "Discard"), QMessageBox.DestructiveRole)
        stay = box.addButton(t("Cancelar", "Cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(keep)
        box.setEscapeButton(stay)
        box.exec()
        if box.clickedButton() is stay:
            return False
        if self.live != "off" and self._moved_from(number):  # the answer was about the other patch
            return False
        if box.clickedButton() is keep:
            return self._store_now()
        if box.clickedButton() is not go:
            return False
        self.discard()
        return True

    def _moved_from(self, number):
        """While a question was open: whether patch `number` is no longer the one being edited. Says so."""
        if self.live == "on" and self.number == number:
            return False
        self.win.statusBar().showMessage(t("A G6 mudou de patch: nada foi salvo.", "The G6 changed patches: nothing was saved."), 6000)
        return True

    def _ask_pedal(self, limit=3):
        """Reads the open patch again and waits for it: the pedal does not tell of every change made on it."""
        if self.live != "on":
            return
        self.asking = True
        self.pedal.check()
        end = time.monotonic() + limit
        while self.asking and self.live == "on" and time.monotonic() < end:
            QCoreApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 50)
        self.asking = False

    def _save(self):
        """The Salvar no pedal button."""
        number, name = self.number, self.new_name or patch_name(self.patch)[0]
        if self.win.cfg["confirm_store"] and QMessageBox.question(
                self.win, "PedalForge", t(f"Salvar as mudanças no patch {self.number:03d} ({name}) da pedaleira? O patch salvo antes é substituído.",
                                          f"Save the changes to patch {self.number:03d} ({name}) on the pedal? The patch saved before is replaced.")
                ) != QMessageBox.Yes or self._moved_from(number):
            return
        self.store()

    def store(self, name=None, number=None):
        """Writes a patch to the pedal's memory: the open one as it is playing or, for a new name alone, any one as stored, with that name."""
        number = number or self.number
        edited = self.changed and number == self.number
        if self.live == "off" or self.storing or not (edited or name):
            return
        self._begin(t("Gravando o patch na G6... Não desligue a G6.", "Storing the patch on the G6... Do not turn the G6 off."),
                    (lambda: self._tell(number, t("renomeado para", "renamed to"))) if name else None)
        self.pedal.store(number, name or self.new_name or self.patch.name, edited, settings.backups(self.win.cfg), self.patch.texts)

    def _begin(self, doing, done=None):
        self.storing, self.backup, self.doing, self.done = True, None, doing, done
        self.win.set_busy(True, 0)
        self._banner()

    def _progress(self, done, total):
        if self.storing and total > 1:
            self.banner_text.setText(f"{self.doing} {done} / {total}")

    def _store_now(self, limit=60):
        """store(), waiting for it: True when the patch was stored."""
        self.store()
        end = time.monotonic() + limit
        while self.storing and time.monotonic() < end:
            QCoreApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 50)
        return self.backup is not None

    def _end_storing(self):
        self.storing, self.saving_to = False, None
        self.win.set_busy(False, 0)

    def _stored(self, patches, path):
        done = self.done
        self._end_storing()
        self._have(patches)
        self.live, self.backup = "opening", path
        self._show()
        self.source.patches_stored(patches)                  # its changed signal updates the banner
        if done:
            done()

    def _have(self, patches):
        """These ({number: bytes}) are the patches stored on the pedal now."""
        for n, data in patches.items():
            self.patches[n - 1] = ptcf.Patch(data)
            name, free = patch_name(self.patches[n - 1])
            it = self._item(n)
            it.setText(f"{n:03d}   {name}")
            it.setData(Qt.ForegroundRole, QColor(theme.TEXT2) if free else None)
        if self.number in patches:
            self.patch, self.shown, self.new_name = copy.deepcopy(self.patches[self.number - 1]), {}, None

    def _flash(self, numbers, **kw):
        self.list.flash([self.list.row(self._item(n)) for n in numbers], **kw)

    def _tell(self, n, what):
        name = patch_name(self.patches[n - 1])[0]
        self._flash([n], colour=(127, 224, 163), start=170)
        self.win.statusBar().showMessage(f"Patch {n:03d} {what} {name}.", 6000)

    def _not_stored(self, error):
        """Then the pedal says what it has: _opened, or _lost."""
        self._end_storing()
        if error.written:
            self._have(error.written)
            self.source.patches_stored(error.written)
        self.live = "opening"
        self._show()
        self._banner()
        text = t(f"A gravação parou no meio: {len(error.written)} patch(es) já gravado(s). A cópia abaixo tem todos como estavam antes; "
                 "use \"Restaurar backup...\" para voltar.", f"The writing stopped halfway: {len(error.written)} patch(es) already written. The copy below has "
                 "them all as they were before; use \"Restore backup...\" to go back.") if error.written else \
            t("Não consegui conferir o patch gravado. Ouça o patch na G6 e, se algo estiver errado, grave de novo.",
                 "The stored patch could not be checked. Listen to it on the G6 and, if something is wrong, store it again.") \
            if error.touched else t("Não consegui gravar o patch. Nada foi gravado.", "The patch could not be stored. Nothing was written.")
        if error.backup:
            text += t(f"\n\nCópia de antes: {error.backup}", f"\n\nCopy from before: {error.backup}")
        QTimer.singleShot(0, self, lambda: QMessageBox.warning(self.win, "PedalForge", f"{text}\n\n{t('Detalhe', 'Detail')}: {error}"))

    # ------------------------------------------------------------ the name
    def _renamed(self):
        """The name at the top was edited: a change like the others, it waits for Salvar no pedal."""
        if not self.name.isModified():
            return
        name = self.name.text().strip()
        self.name.setModified(False)
        if name and self.live == "on" and not self.storing and name != (self.new_name or self.patch.name):
            self.new_name, self.backup = name, None
        self._mark()
        self.name.setText(self.new_name or patch_name(self.patch)[0])
        self._banner()

    def _patch_menu(self, number, pos):
        on = self.live == "on" and not self.storing
        clip = self.clip
        popup_menu(self, pos, [
            (t("Copiar patch", "Copy patch"), "Ctrl+C", True, lambda: self._patch_clip(number, "copy")),
            (t(f"Colar {clip:03d} aqui", f"Paste {clip:03d} here") if clip else t("Colar patch aqui", "Paste patch here"), "Ctrl+V",
             on and clip and clip != number, lambda: self._patch_clip(number, "paste")),
            (t("Renomear patch", "Rename patch"), "F2", on, lambda: self._patch_clip(number, "rename")),
            (t("Apagar patch", "Delete patch"), "Del", on, lambda: self._patch_clip(number, "delete"))])

    def _patch_clip(self, number, kind):
        if kind == "copy":
            self.clip = number
            self.win.statusBar().showMessage(t(f"Patch {self._nm(number)} copiado. Escolha outro e use Ctrl+V (ou o botão direito) para colar.",
                                               f"Patch {self._nm(number)} copied. Choose another one and use Ctrl+V (or right-click) to paste."), 6000)
        elif self.live != "on" or self.storing:
            return
        elif kind == "paste" and self.clip:
            self._copy_patch(self.clip, number)
        elif kind == "delete":
            self._delete_patch(number)
        elif kind == "rename":
            name = self.new_name if number == self.number and self.new_name else self.patches[number - 1].name
            self.list.edit_name(self.list.row(self._item(number)), name, f"{number:03d}   ")

    # ------------------------------------------------------------ patches moved, copied and erased, as on the G3 and G5
    def _nm(self, n):
        return f"{n:03d} ({patch_name(self.patches[n - 1])[0]})"

    def _write(self, question, numbers, change, done, over=False, when=""):
        """Asks, settles the changes of the open patch (over: they go anyway, it is being replaced) and writes change({number: Patch})."""
        if self.live != "on" or self.storing:
            return
        folder = settings.backups(self.win.cfg)
        if QMessageBox.question(self.win, "PedalForge", question + t(f" Antes, o PedalForge guarda uma cópia em {folder}.",
                                f" First, PedalForge keeps a copy in {folder}.")) != QMessageBox.Yes \
                or not over and not self.leave(when or t("Ao gravar os patches", "When the patches are written")) or self.live == "off":
            self._mark_row()
            return
        self._begin(t("Gravando na G6... Não desligue a G6.", "Writing to the G6... Do not turn the G6 off."), done)
        self.pedal.put(list(numbers), lambda old, _playing: change(old), folder)

    def _swap_patches(self, a, b):
        def done():
            self._flash([a, b])
            self.win.statusBar().showMessage(t(f"Patches {a:03d} e {b:03d} trocados de lugar.", f"Patches {a:03d} and {b:03d} swapped places."), 6000)
        if a != b:
            self._write(t(f"Trocar de lugar os patches {self._nm(a)} e {self._nm(b)}?\n\nIsso grava os dois na memória da G6.",
                          f"Swap patches {self._nm(a)} and {self._nm(b)}?\n\nThis writes both to the G6's memory."),
                        (a, b), lambda old: {a: old[b], b: old[a]}, done)

    def _move_patch(self, a, to):
        if a == to:
            return
        lo, hi = min(a, to), max(a, to)
        if hi - lo == 1:
            others = t(f"O {self._nm(to)} vai para {a:03d}", f"{self._nm(to)} goes to {a:03d}")
        elif to > a:
            others = t(f"Os patches de {a + 1:03d} a {to:03d} sobem uma posição", f"Patches {a + 1:03d} to {to:03d} move up one place")
        else:
            others = t(f"Os patches de {to:03d} a {a - 1:03d} descem uma posição", f"Patches {to:03d} to {a - 1:03d} move down one place")

        def change(old):
            order = [n for n in range(lo, hi + 1) if n != a]
            order.insert(to - lo, a)
            return {n: old[source] for n, source in zip(range(lo, hi + 1), order)}

        def done():
            self._flash([to], start=190, duration=1600)
            self.win.statusBar().showMessage(t(f"Patch {a:03d} movido para {to:03d}.", f"Patch {a:03d} moved to {to:03d}."), 6000)
        self._write(t(f"Mover o patch {self._nm(a)} para {to:03d}?\n\n{others}. Isso grava {hi - lo + 1} patches na memória da G6.",
                      f"Move patch {self._nm(a)} to {to:03d}?\n\n{others}. This writes {hi - lo + 1} patches to the G6's memory."),
                    range(lo, hi + 1), change, done)

    def _copy_patch(self, a, b):
        def done():
            self._flash([b], colour=(127, 224, 163), start=200, duration=1600)
            self.win.statusBar().showMessage(t(f"Patch {b:03d} agora é uma cópia de {a:03d}.", f"Patch {b:03d} is now a copy of {a:03d}."), 6000)
        if a != b:
            self._write(t(f"Substituir o patch {self._nm(b)} por uma cópia de {self._nm(a)}?\n\nO {b:03d} de agora é apagado.",
                          f"Replace patch {self._nm(b)} with a copy of {self._nm(a)}?\n\nThe current {b:03d} is deleted."),
                        (a, b), lambda old: {b: old[a]}, done, over=b == self.number)

    def _delete_patch(self, n):
        def done():
            self._flash([n], colour=(255, 138, 122), start=170)
            self.win.statusBar().showMessage(t(f"Patch {n:03d} apagado.", f"Patch {n:03d} deleted."), 6000)
        self._write(t(f"Apagar o patch {self._nm(n)}?\n\nEle fica vazio, sem efeitos.", f"Delete patch {self._nm(n)}?\n\nIt becomes empty, with no effects."),
                    (n,), lambda old: {n: ptcf.Patch.empty()}, done, over=n == self.number)

    # ------------------------------------------------------------ files
    def _file_folder(self):
        return Path(self.win.cfg.get("syx_folder") or Path.home())

    def _remember(self, path):
        self.win.cfg["syx_folder"] = str(Path(path).parent)
        settings.save(self.win.cfg)

    def _file_error(self, text, error=""):
        QMessageBox.warning(self.win, "PedalForge", text + (f"\n\n{t('Detalhe', 'Detail')}: {error}" if error else ""))

    def _export(self):
        if self.live != "on":
            return
        patch = copy.deepcopy(self.patch)
        patch.name = self.new_name or patch.name
        start = self._file_folder() / g6_patch.file_name(self.number, patch.to_bytes())
        path, _ = QFileDialog.getSaveFileName(self.win, t("Exportar patch", "Export patch"), str(start), "Zoom G6 (*.zptc)")
        if not path:
            return
        try:
            Path(path).write_bytes(patch.to_bytes())
        except OSError as e:
            self._file_error(t("Não consegui salvar o arquivo.", "The file could not be saved."), e)
            return
        self._remember(path)
        self.win.statusBar().showMessage(t(f"Patch exportado: {path}", f"Patch exported: {path}"), 8000)

    def _why_not(self, patch):
        """Why this G6 cannot take the patch, or ""."""
        loads = [self.state.load_of(b.effect) for b in patch.blocks if b.effect not in (ptcf.EMPTY, ptcf.SECOND_HALF)]
        if None in loads:
            return t("usa um efeito que esta G6 não tem", "uses an effect this G6 does not have")
        return t("não cabe no DSP", "does not fit in the DSP") if sum(loads) >= nam_setup.LIMIT else ""

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self.win, t("Importar patch", "Import patch"), str(self._file_folder()),
                                              t("Zoom G6 (*.zptc);;Todos os arquivos (*)", "Zoom G6 (*.zptc);;All files (*)"))
        if not path:
            return
        self._remember(path)
        try:
            with open(path, "rb") as f:
                patch = ptcf.Patch(f.read(g6_patch.SIZE))
        except (OSError, ptcf.PatchError) as e:
            self._file_error(t("Este arquivo não é um patch da G6.", "This file is not a G6 patch."), e)
            return
        why = self._why_not(patch)
        if not why and not g6_chain.sound(patch):
            why = t("tem dados que a G6 não usa", "has data that the G6 does not use")
        if not why and g6_chain.why_not(patch, self.state.load_of):
            why = t("tem mais de um pedal, envio ou retorno", "has more than one pedal, send or return")
        if why:
            self._file_error(t(f"O patch \"{patch.name}\" {why}. Nada mudou na G6.", f"The patch \"{patch.name}\" {why}. Nothing changed on the G6."))
            return
        if self.live != "on":
            return
        self._renamed()
        self._ask_pedal()
        n = self.number
        text = t(f"Carregar \"{patch.name}\" no patch {self._nm(n)}?\n\n", f"Load \"{patch.name}\" into patch {self._nm(n)}?\n\n")
        text += t("Ele toca na hora. O AUTOSAVE da G6 está ligado: ela pode gravá-lo sozinha.",
                  "It plays at once. The G6's AUTOSAVE is on: it may store it by itself.") if self.autosave.isChecked() else \
            t("Ele toca na hora, mas só fica gravado na pedaleira quando você clicar em \"Salvar no pedal\".",
              "It plays at once, but it is only kept on the pedal when you click \"Save to pedal\".")
        if self.changed:
            text += t("\n\nAs mudanças não salvas do patch aberto se perdem.", "\n\nThe open patch's changes not saved are lost.")
        if QMessageBox.question(self.win, "PedalForge", text) != QMessageBox.Yes:
            return
        if self.number != n:                                 # another one was chosen on the pedal meanwhile
            self.win.statusBar().showMessage(t("A G6 mudou de patch: nada foi carregado.", "The G6 changed patches: nothing was loaded."), 6000)
            return

        def change(_):
            self.new_name = None
            return patch, 0
        self._rebuild(change)

    def _back_up(self):
        if self.live != "on":
            return
        name = time.strftime("%Y-%m-%d %H%M") + t(" G6 todos os patches.zip", " G6 all patches.zip")
        path, _ = QFileDialog.getSaveFileName(self.win, t("Salvar backup de todos os patches", "Save a backup of all patches"),
                                              str(settings.backups(self.win.cfg) / name), "Zip (*.zip)")
        if not path or not self.leave(t("Ao ler os patches", "When the patches are read")) or self.live == "off":
            return
        path = Path(path)
        self._begin(t("Lendo os patches da G6...", "Reading the G6's patches..."))
        self.saving_to = path if path.suffix.lower() == ".zip" else path.with_name(path.name + ".zip")
        self.pedal.read_all()

    def _all_read(self, patches):
        path = self.saving_to
        self._end_storing()
        self._have(patches)
        self.live = "opening"
        self._show()
        self.source.patches_stored(patches)
        half = path.with_name(path.name + ".part")           # the file of before is replaced only by a whole one
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            half.unlink(missing_ok=True)
            g6_patch.pack(half, patches)
            half.replace(path)
        except OSError as e:
            QTimer.singleShot(0, self, lambda e=e: self._file_error(t("Não consegui salvar o backup.", "The backup could not be saved."), e))
            return
        self.win.statusBar().showMessage(t(f"Backup dos patches salvo em: {path}", f"Patch backup saved to: {path}"), 10000)

    def _restore(self):
        folder = settings.backups(self.win.cfg)
        path, _ = QFileDialog.getOpenFileName(self.win, t("Restaurar backup", "Restore backup"), str(folder if folder.exists() else Path.home()),
                                              t("Zip (*.zip);;Todos os arquivos (*)", "Zip (*.zip);;All files (*)"))
        if not path:
            return
        try:
            patches = g6_patch.unpack(path)
        except ValueError as e:
            self._file_error(t("Este arquivo não é um backup de patches da G6.", "This file is not a backup of G6 patches."), e)
            return
        bad = {n: why for n, p in patches.items() if (why := self._why_not(p))}
        good = {n: p for n, p in patches.items() if n not in bad}
        skipped = "".join(f"\n{n:03d} {patches[n].name}: {why}" for n, why in list(bad.items())[:6]) + ("\n..." if len(bad) > 6 else "")
        if not good:
            self._file_error(t("Nenhum patch deste backup pode ser gravado:", "No patch in this backup can be written:") + skipped)
            return
        names = ", ".join(f"{n:03d} {p.name}" for n, p in list(good.items())[:6]) + (" ..." if len(good) > 6 else "")
        text = t(f"Restaurar {len(good)} patches ({min(good):03d} a {max(good):03d}) deste arquivo na G6?\n\n{names}",
                 f"Restore {len(good)} patches ({min(good):03d} to {max(good):03d}) from this file to the G6?\n\n{names}")
        if bad:
            text += t("\n\nEstes ficam de fora:", "\n\nThese are left out:") + skipped
        self._write(text + t("\n\nOs patches com esses números são substituídos.", "\n\nThe patches with these numbers are replaced."),
                    good, lambda old: good, lambda: self.win.statusBar().showMessage(
                        t(f"{len(good)} patches gravados na G6.", f"{len(good)} patches written to the G6."), 8000), over=self.number in good)

    def _name_typed(self, row, name):
        number = self.list.item(row).data(NUMBER)
        QTimer.singleShot(0, self, lambda: self._rename_patch(number, name.strip()))        # a question may come

    def _rename_patch(self, number, name):
        """A name typed in the list is stored at once. The open patch with changes only takes it on screen: it is stored with them."""
        if not name or self.live != "on" or self.storing:
            return
        if number != self.number:                            # storing drops the changes of the open patch
            old = f"{number:03d} {patch_name(self.patches[number - 1])[0]}"
            if self.leave(t(f"Ao renomear {old}", f"When {old} is renamed")):
                self.store(name, number)
            else:
                self._mark_row()
            return
        self._ask_pedal()
        if self.changed:
            self.new_name, self.backup = name, None
            self._mark()
            self.name.setText(self.new_name or patch_name(self.patch)[0])
            self._banner()
        else:
            self.store(name)

    def discard(self):
        if self.live != "on" or not self.changed:
            return
        self.ai.let_go()
        want = self.patches[self.number - 1]
        self.undoing, self.new_name = True, None
        self.pedal.undo(self.number, copy.deepcopy(want), settings.backups(self.win.cfg))
        self.patch, self.shown = copy.deepcopy(want), {}
        self._show()
        self._banner()

    def _mark(self):
        """Whether the open patch differs from the stored one: the dot in the list, the banner and the button."""
        stored = self.patches[self.number - 1]
        if self.new_name == self.patch.name:
            self.new_name = None
        self.changed = self.live == "on" and (self.new_name is not None or self.patch.to_bytes() != stored.to_bytes()
                                               and not g6_chain.alike(self.patch, stored))
        if self.changed:
            self.backup = None
        it = self._item(self.number)
        if bool(it.data(CHANGED)) != self.changed:
            it.setData(CHANGED, self.changed)

    # ------------------------------------------------------------ what the pedal says
    def _opened(self, number, patch, loaded):
        """The pedal is in this patch. loaded: it has just read it from its memory, so this is what is stored there."""
        if self.live == "off":
            return
        if loaded or number != self.number:
            self.ai.let_go()
        known = self.patch if number == self.number and not loaded else self.patches[number - 1]
        if patch.name == known.name:                         # the pedal leaves the texts out
            patch.texts = known.texts
        if number != self.number:
            self.sel, self.new_name, self.backup, self.giving = 0, None, None, False
            self.name.setModified(False)                     # a name being typed was for the other patch
            self._item(self.number).setData(CHANGED, False)
        self.number, self.live, self.stuck, self.undoing = number, "on", False, False
        self.patch, self.shown = patch, patch.shown
        if loaded:
            self.patches[number - 1] = copy.deepcopy(patch)
            self._item(number).setText(f"{number:03d}   {patch_name(patch)[0]}")
        self._mark_row()
        self.list.scrollToItem(self.list.currentItem())
        self._show()
        self._banner()

    def _autosave_is(self, on):
        self.autosave.setVisible(on is not None)
        self.autosave.setChecked(bool(on))
        self._banner()

    # ------------------------------------------------------------ the panels in place of the library
    tone = g6_tone

    def _open_panel(self, name, asked=False):
        """name: "ai", "rhythm" or None (the library). A tone not used yet is asked about first, unless it was already."""
        if name != "ai" and not asked and not self.ai.isHidden() and self.live == "on" and not self.ai.ask_close():
            name = "ai"                                      # Cancelar: it stays open
        if name == "ai" and self.ai.isHidden():
            self.ai.load_setup()
        for b, w, key in ((self.btn_ai, self.ai, "ai"), (self.btn_rhythm, self.rhythm, "rhythm")):
            b.setChecked(name == key)
            w.setVisible(name == key)
        self.library.setVisible(name is None)
        self.pedal.watch_rhythm(name == "rhythm")
        self._banner()
        if name:
            self._reveal(self.ai if name == "ai" else self.rhythm)

    def _reveal(self, w):
        """Scrolls down to w once it is laid out: in a small window it is below the chain."""
        def go():
            if not w.isVisible():
                return
            top, view, bar = w.mapTo(self.page_scroll.widget(), QPoint()).y(), self.page_scroll.viewport().height(), self.page_scroll.verticalScrollBar()
            bar.setValue(max(bar.value(), min(top - 14, top + w.height() + 14 - view)))
        QTimer.singleShot(0, self, lambda: QTimer.singleShot(0, self, go))

    @property
    def program(self):
        return self.number

    def ai_ready(self):
        return self.live == "on" and not self.storing

    def ai_context(self):
        return g6_tone.Context.of(self.state, self.ai.original or self.patch)

    def ai_original(self):
        """The open patch as the pedal has it now, with the name typed here."""
        self._ask_pedal()
        patch = copy.deepcopy(self.patch)
        patch.name = self.new_name or patch.name
        return patch

    def ai_show(self, patch):
        """The assistant's preview, or the patch it gives back: the G6 plays it without storing it."""
        def change(_):
            self.new_name = None
            return copy.deepcopy(patch), 0
        back = patch is self.ai.original                     # it was playing before the preview: it fits, whatever its effects are
        if self._rebuild(change, back) and not back:
            self._reveal(self.ai.result)

    def _beat(self, on):
        self.beating = on
        self.pedal.play_rhythm(on)

    def hush(self):
        """The window closes, or goes to another pedal: a rhythm started here does not go on without it."""
        if self.beating and self.live != "off":              # "opening" too: it is asked, and G6Live.stop() does what was asked
            self._beat(False)

    def _rhythm_is(self, state):
        if state is not None:
            self.rhythm.show_state(state)

    def _tempo_is(self, bpm):
        """Shown without sending it back. A number being typed is left alone."""
        self.rhythm.show_tempo(bpm)
        self.tempo_row.setVisible(bpm is not None)
        if bpm is not None and not self.tempo.lineEdit().isModified():
            self.tempo.blockSignals(True)
            self.tempo.setValue(bpm)
            self.tempo.blockSignals(False)

    def _tap(self):
        """The tempo of the last clicks: up to 4 intervals; after a pause it starts again."""
        now = time.monotonic()
        if self.taps and now - self.taps[-1] > 60 / g6_control.TEMPOS[0] * 1.2:
            self.taps = []
        self.taps = [*self.taps[-4:], now]
        if len(self.taps) > 1 and now > self.taps[0]:
            bpm = round(60 * (len(self.taps) - 1) / (now - self.taps[0]))
            self.tempo.setValue(max(g6_control.TEMPOS[0], min(g6_control.TEMPOS[-1], bpm)))

    def _moving(self):
        self.live = "opening"
        self._show()
        self._banner()

    def _not_played(self):
        """Then the pedal says what it has: _reread."""
        self.patch.texts = self.patches[self.number - 1].texts
        self.win.statusBar().showMessage(t("A G6 não aceitou a mudança: ela continua como estava.",
                                           "The G6 did not take the change: it is as it was."), 8000)

    def _reread(self, patch):
        if self.live != "on":
            return
        self.asking = False
        patch.texts = self.patch.texts                       # the pedal leaves them out
        if self.patch.to_bytes() != patch.to_bytes() or any(
                patch.shown.get(s.at - 1, s.block.on) != s.on for s in self.slots if s.effect):
            self.patch, self.shown = patch, patch.shown
            self._show()
        self.stuck, self.undoing = self.undoing and self.changed, False
        self._banner()

    def _turned_there(self, block, index, value):
        s = next((s for s in self.slots if s.effect and s.at == block + 1), None)
        knob = s and next((k for k in s.effect.knobs if k.index == index), None)
        if self.live != "on" or knob is None or value > knob.max:
            return
        s.block.set_param(index, value)
        for k, _, slider in self.knobs if self.slots[self.sel] is s else ():
            if k is knob:
                slider.show_value(value)
        self._after(s)

    def _lost(self, error):
        if self.storing:
            self._end_storing()
        self.live, self.new_name, self.backup = "off", None, None
        self.ai.let_go()
        self.beating = False
        self.rhythm.show_playing(None)
        self.source.gone(error)
        self._show()

    # ------------------------------------------------------------ the open patch
    def _after(self, slot):
        """A knob or the switch of this slot changed."""
        self.stuck = self.undoing = False
        self.cards[self.slots.index(slot)].refresh()
        self.feet.refresh()
        self._show_chain()
        self._mark()
        self._banner()

    def _show_chain(self):
        for k, s in enumerate(self.slots):
            name = s.effect.name if s.effect else t("Vazio", "Empty")
            self.chain.show_item(k, name, light_of(s.effect) if s.effect else "#3a3d45", s.on, s.effect is None,
                                 k == self.sel and not self.giving, f"{s.place}: {name}" + ("" if s.on or not s.effect else t(" (desligado)", " (off)")))

    def _turned(self, slot, knob, value):
        slot.block.set_param(knob.index, value)
        self.pedal.set_knob(slot.at - 1, knob.index, value)
        self._after(slot)

    def _switched(self, slot):
        slot.on = slot.block.on = self.shown[slot.at - 1] = not slot.on
        self.pedal.switch(slot.at - 1, slot.on)
        self._after(slot)
        self._describe()

    def _show(self):
        patch = self.patch
        self._mark()
        self.where.setText(t(f"Patch {self.number:03d} · Banco {(self.number - 1) // BANK + 1}",
                             f"Patch {self.number:03d} · Bank {(self.number - 1) // BANK + 1}"))
        if not (self.name.isModified() and self.name.hasFocus()):       # not over a name being typed
            self.name.setText(self.new_name or patch_name(patch)[0])
        self.slots = chain(patch, self.shown)
        focus = any(c.hasFocus() for c in self.cards)
        foot = next((b.number for b in self.feet.feet if b.hasFocus()), None)
        self.cards = []
        for k, s in enumerate(self.slots):
            c = SlotCard(s)
            c.clicked.connect(lambda _=False, k=k: self._card_clicked(k))
            if c.power:
                c.power.set_live(self.live == "on" and not self.giving)
                c.power.clicked.connect(lambda _=False, s=s: self._switched(s))
            c.menu_requested.connect(lambda pos, k=k: self._effect_menu(k, pos))
            c.clip_action.connect(lambda kind, k=k: self._effect_clip(k, kind))
            self.cards.append(c)
        self.strip.set_cards(self.cards)
        self.chain.cancel()                                  # what was being dragged may be another effect now
        self.chain.set_count(len(self.slots))
        on_foot = g6_chain.on_foot(patch)
        self.feet.set_feet([s for k in on_foot for s in self.slots if s.effect and s.at == k + 1], self.live == "on", self.giving)
        if self.giving:
            for c in self.cards:
                c.set_foot("has" if c.slot.at - 1 in on_foot else "cannot" if c.slot.effect is None or len(on_foot) == 4 else "can")
        self._show_dsp()
        self.select(min(self.sel, len(self.slots) - 1))
        if focus:
            self.cards[self.sel].setFocus()

        elif foot:                                           # a footswitch without an effect lets go of the focus
            (self.feet.feet[foot - 1] if self.feet.feet[foot - 1].slot else self.cards[self.sel]).setFocus()

    # ------------------------------------------------------------ the footswitches
    def _give_feet(self, on):
        """As on the pedal's screen: while it is on, a click on an effect gives it a footswitch or takes it back."""
        self.giving = bool(on) and self.live == "on" and not self.storing
        self._show()
        self._banner()

    def _card_clicked(self, k):
        if not self.giving:
            self.select(k)
            return
        at = self.slots[k].at

        def change(patch):
            if not any(s.at == at and s.effect for s in self.slots):         # the pedal told of another chain meanwhile
                return None
            k = next(i for i, s in enumerate(self.slots) if s.at == at)
            new = g6_chain.switch(patch, k)
            return new and (new, k)
        self._rebuild(change)

    def _foot_clicked(self, k):
        """As on the pedal: a footswitch turns its effect on and off."""
        if self.giving:
            self._card_clicked(k)
        elif self.live == "on" and not self.storing:
            self._switched(self.slots[k])

    def keyPressEvent(self, e):
        if self.giving and e.key() == Qt.Key_Escape:
            self._give_feet(False)
            self.btn_feet.setFocus()
            return
        super().keyPressEvent(e)

    # ------------------------------------------------------------ other effects in the chain
    def _effects(self):
        """The library: what this pedal has, by kind and name."""
        ids = [*g6_catalogue.stock(), *nam_setup.IDS, *range(g6_catalogue.IR_FIRST, g6_catalogue.IR_FIRST + g6_catalogue.IRS)]
        order = list(GROUPS)
        out = [Entry(g6_catalogue.effect(i), nam_setup.percent(load)) for i in ids
               if self.state.has_effect(i) and (load := self.state.load_of(i)) is not None]
        return sorted(out, key=lambda e: (order.index(e.effect.group), e.effect.id if e.effect.is_ir else 0, e.name.lower()))

    def _refusal(self, k, effect):
        """Why this effect cannot go in place k, or ""."""
        load = self.state.load_of
        why = g6_chain.refusal(self.patch, k, effect.id, load)
        if why == "load":
            others = [load(s.effect.id) for i, s in enumerate(self.slots) if s.effect and i != k]
            over = max(1, math.ceil(100 * (sum(others) + load(effect.id) - nam_setup.LIMIT) / nam_setup.LIMIT))
            return t(f"Passa do limite do DSP em {over}%", f"Past the DSP limit by {over}%")
        return {None: "", "room": t("Precisa de 2 espaços", "Needs 2 blocks"),
                "pedal": t("Já tem um pedal neste patch", "This patch already has a pedal"),
                "send": t("Já tem um envio neste patch", "This patch already has a send"),
                "return": t("Já tem um retorno neste patch", "This patch already has a return"),
                "unknown": t("Não sei quanto do DSP outro efeito usa", "The DSP use of another effect is not known")}[why]

    def _rebuild(self, change, fits=False):
        """change(patch) gives (the patch with other effects or another order, the place to choose), or None. The G6 plays it
        at once; as with a knob, it is stored only with Salvar no pedal. fits: the pedal has played it already."""
        if self.live != "on" or self.storing:
            return False
        number = self.number
        self._ask_pedal()                                    # what was changed on the pedal goes along
        if self.live != "on" or self.number != number:
            return False
        new = change(self.patch)
        if new is None:
            return False
        patch, self.sel = new
        self.patch, self.shown, self.backup, self.stuck = patch, {}, None, False
        self._show()
        self.pedal.play(number, patch, None if fits else self.state.load_of, self.slots[self.sel].at - 1)
        self._banner()
        return True

    def _use_effect(self, effect_id):
        values = self._first_capture(effect_id)
        self._put(self.sel, g6_chain.new(effect_id, values), values)

    def _first_capture(self, effect_id):
        """The knobs of our NAM effects start at a capture that is there; None: the defaults."""
        if effect_id not in nam_setup.IDS:
            return None
        return [min(self.state.captures, default=0), *(k.default for k in g6_catalogue.effect(effect_id).knobs[1:])]

    def _put(self, k, unit, values):
        """values: the knobs of the effect; None: the defaults. In place of one of the same size it is heard at once."""
        effect = g6_catalogue.effect(unit.effect)
        if self.live != "on" or self.storing:
            return
        if self.slots[k].effect and self.slots[k].span == unit.span:
            number, block, old = self.number, self.slots[k].at - 1, self.slots[k].effect.id
            self._ask_pedal()
            slot = next((s for s in self.slots if s.at == block + 1 and s.effect), None)
            if self.live != "on" or self.number != number or slot is None or slot.effect.id != old:
                return
            if why := self._refusal(self.slots.index(slot), effect):
                self.win.statusBar().showMessage(f"{effect.name}: {why}.", 6000)
                return
            unit = copy.deepcopy(unit)
            unit.blocks[0].on = slot.on
            self.patch, self.sel = g6_chain.put(self.patch, k, unit)
            self.shown = {b: on for b, on in self.shown.items() if b != block}
            self.backup, self.stuck = None, False
            self.pedal.change(block, effect.id, self.state.load_of, values)
            self._show()
            self._banner()
            return

        def change(patch):                                   # asked again: the pedal may have told of another effect meanwhile
            if why := self._refusal(k, effect):
                self.win.statusBar().showMessage(f"{effect.name}: {why}.", 6000)
                return None
            return g6_chain.put(patch, k, unit)
        self._rebuild(change)

    def _swap_effects(self, a, b):
        self._rebuild(lambda patch: (g6_chain.swap(patch, a, b), b))

    def _move_effect(self, k, to):
        self._rebuild(lambda patch: (g6_chain.move(patch, k, to), to))

    def _effect_buttons(self):
        slot = self.slots[self.sel] if self.slots else None
        on = self.live == "on" and not self.storing and not self.giving and slot is not None and slot.effect is not None
        self.btn_left.setEnabled(on and self.sel > 0)
        self.btn_right.setEnabled(on and self.sel < len(self.slots) - 1)
        self.btn_remove.setEnabled(on)

    def _effect_menu(self, k, pos):
        if self.giving:
            return
        self.select(k)
        slot, clip = self.slots[k], self.fx_clip
        on = self.live == "on" and not self.storing
        name = g6_catalogue.effect(clip.effect).name if clip else t("efeito", "effect")
        popup_menu(self, pos, [
            (t("Copiar efeito", "Copy effect"), "Ctrl+C", slot.effect and slot.effect.known, lambda: self._effect_clip(k, "copy")),
            (t(f"Colar {name}", f"Paste {name}"), "Ctrl+V", on and clip, lambda: self._effect_clip(k, "paste")),
            (t("Tirar efeito", "Remove effect"), "Del", on and slot.effect, lambda: self._effect_clip(k, "delete"))])

    def _effect_clip(self, k, kind):
        if self.giving:
            return
        slot = self.slots[k]
        if kind == "copy":
            if slot.effect and slot.effect.known:
                self.fx_clip = copy.deepcopy(g6_chain.units(self.patch)[k])
                self.win.statusBar().showMessage(t(f"{slot.effect.name} copiado. Escolha outro espaço, neste patch ou em outro, e use Ctrl+V.",
                                                   f"{slot.effect.name} copied. Choose another block, in this patch or another, and use Ctrl+V."), 6000)
        elif kind == "paste":
            if self.fx_clip:
                block = self.fx_clip.blocks[0]
                self._put(k, self.fx_clip, [block.param(i.index) for i in g6_catalogue.effect(block.effect).knobs])
        elif slot.effect is None:
            return
        elif kind == "delete":
            self._rebuild(lambda patch: (g6_chain.remove(patch, k), k))
        elif 0 <= (to := k + (1 if kind == "right" else -1)) < len(self.slots):
            self._move_effect(k, to)

    def _set_fit_only(self, on):
        self.win.cfg["library_fit_only"] = on
        settings.save(self.win.cfg)

    # ------------------------------------------------------------ views
    def _show_dsp(self):
        used = [s for s in self.slots if s.effect]
        loads = [self.state.load_of(s.effect.id) for s in used]
        total = sum(x or 0 for x in loads)
        unknown = None in loads
        percent = nam_setup.percent(total)
        self.dsp.setText("?" if unknown else f"{percent}%")
        restyle(self.dsp, "dspBad" if total >= nam_setup.LIMIT else "dspWarn" if percent >= 85 or unknown else "dspNum")
        self.left.setText(t("Não sei quanto um dos efeitos usa", "The use of one of the effects is not known") if unknown else
                          t("Não cabe", "Does not fit") if total >= nam_setup.LIMIT else
                          t(f"Sobram {int(100 * (1 - total / nam_setup.LIMIT))}%", f"{int(100 * (1 - total / nam_setup.LIMIT))}% left"))
        n = sum(s.span for s in used)
        self.used.setText(t(f"{n} de {SLOTS} espaços usados", f"{n} of {SLOTS} blocks used"))
        self.meter.parts = [(x or 0, GROUPS[s.effect.group][1], s.effect.name) for s, x in zip(used, loads)]
        self.meter.setToolTip("\n".join(f"{s.effect.name}: " + ("?" if x is None else f"{nam_setup.percent(x)}%")
                                        for s, x in zip(used, loads)))
        self.meter.update()

    def select(self, k):
        self.sel = k
        for i, c in enumerate(self.cards):
            c.setChecked(i == k and not self.giving)
        self._show_chain()
        slot = self.slots[k]
        while self.knob_grid.count():
            w = self.knob_grid.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self.knobs = []
        self._describe()
        self._effect_buttons()
        self.library.show_for(self.entries, slot.effect and slot.effect.id, lambda e: self._refusal(k, e.effect))
        if slot.effect is None:
            return
        for i, knob in enumerate(slot.effect.shown_knobs):
            w = self._knob(slot, knob)
            self.knob_grid.addWidget(w, i // 2, i % 2)

    def _describe(self):
        """The name of the chosen effect and what is known about it."""
        slot = self.slots[self.sel]
        if slot.effect is None:
            self.fx.setText(t(f"Espaço {slot.place}", f"Block {slot.place}"))
            self.fx_text.setText(t("Vazio. Escolha um efeito na biblioteca para pôr aqui.", "Empty. Choose an effect in the library to put here.")
                                 if self.live == "on" else t("Vazio.", "Empty."))
            return
        e, load = slot.effect, self.state.load_of(slot.effect.id)
        self.fx.setText(e.name)
        parts = [GROUPS[e.group][0]]
        if load is not None:
            parts.append(t(f"{nam_setup.percent(load)}% do DSP", f"{nam_setup.percent(load)}% of the DSP"))
        if slot.span == 2:
            parts.append(t("ocupa 2 espaços", "takes 2 blocks"))
        if slot in (feet := [b.slot for b in self.feet.feet]):
            parts.append(f"footswitch {feet.index(slot) + 1}")
        if not slot.on:
            parts.append(t("desligado", "off"))
        self.fx_text.setText(" · ".join(parts) if e.known else
                             t("O PedalForge não conhece este efeito, por isso não mostra os botões.",
                               "PedalForge does not know this effect, so it does not show its knobs."))

    def _capture(self, n):
        """What the pedal shows in the Model knob of our effects: the capture with this number."""
        if n == 0:
            return "NONE"
        try:
            return f"{n} {nam_file.parse(self.state.captures[n])[0].strip()}"
        except (KeyError, nam_file.NamFileError):
            return f"{n} ---"

    def _knob(self, slot, knob):
        """Name, value and position of a knob. Without the pedal it is only for looking: no mouse, no keyboard."""
        effect, value = slot.effect, slot.block.param(knob.index)
        model = effect.id in nam_setup.IDS and knob.name == "Model"
        cell = QWidget()
        v = QVBoxLayout(cell)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        row = QHBoxLayout()
        row.addWidget(label(knob.name, "knobName"))
        row.addStretch(1)
        shown = label("", "mono")
        row.addWidget(shown)
        v.addLayout(row)
        s = WheelSlider()

        def show(value):
            text = self._capture(value) if model else knob.text(value)
            shown.setText("—" if text is None else text)
            shown.setToolTip(t("Ainda não sei como a G6 mostra este valor. A posição do botão está certa.",
                               "How the G6 shows this value is not known yet. The knob's position is right.") if text is None else
                             t("Uma nota do andamento, em vez de um número", "A note of the tempo, instead of a number")
                             if text == g6_catalogue.NOTE else "")
            s.setAccessibleName(f"{knob.name} {text or ''}".strip())

        def show_value(value):
            """Moves the slider without sending anything."""
            s.blockSignals(True)
            s.setValue(value)
            s.blockSignals(False)
            show(value)
        s.show_value = show_value
        s.setRange(0, knob.max)
        s.setPageStep(max(1, knob.max // 10))
        show_value(min(value, knob.max))
        if self.live == "on":
            s.setTracking(not model)                 # each capture takes the pedal a moment to load: only the one it stops at
            s.sliderMoved.connect(show)
            s.valueChanged.connect(lambda value: (show(value), self._turned(slot, knob, value)))
        else:
            s.setFocusPolicy(Qt.NoFocus)
            s.setAttribute(Qt.WA_TransparentForMouseEvents)
        v.addWidget(s)
        self.knobs.append((knob, shown, s))
        return cell
