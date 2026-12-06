"""First-run tour: the window goes dark except for the part being explained, with a callout next
to it. It opens every time the app starts until "Não mostrar mais" is ticked; Configurações can
show it again. Keys: → / Enter next, ← back, Esc closes."""
from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import theme
from .i18n import t

PAD = 8            # room around the highlighted part
GAP = 16           # between the highlight and the callout
WIDTH = 380        # callout width


class Step:
    def __init__(self, title, body, targets=lambda: [], enter=None):
        self.title, self.body, self.targets, self.enter = title, body, targets, enter


def steps(win):
    """The tour of the main window, in order. Texts in Portuguese and English."""
    ed, fw = win.editor_page, win.firmware_page
    nav = win.nav.button
    return [
        Step(t("Bem-vindo ao PedalForge", "Welcome to PedalForge"),
             t("Este tour rápido mostra as partes principais do app. Use Próximo e Voltar (ou as setas do "
               "teclado); Esc fecha. Você pode ver o tour de novo em Configurações.",
               "This quick tour shows the main parts of the app. Use Next and Back (or the arrow keys); Esc "
               "closes it. You can see it again in Settings."),
             enter=lambda: win._go(0)),
        Step(t("Conexão com a pedaleira", "Pedal connection"),
             t("Aqui aparece se a pedaleira está conectada pela USB, com o modelo e a versão do firmware. Se "
               "estiver \"desconectada\", confira o cabo USB e feche o Edit&Share, que ocupa a porta MIDI.",
               "This shows whether the pedal is connected over USB, with its model and firmware version. If it "
               "says \"desconectada\" (disconnected), check the USB cable and close Edit&Share, which holds the "
               "MIDI port."),
             lambda: [win.pill]),
        Step(t("Seus patches", "Your patches"),
             t("A lista mostra os patches da pedaleira com os mesmos números do display. Clique para abrir, "
               "arraste para mudar de lugar (com Ctrl, copia) e use a busca para achar pelo nome. O botão "
               "direito copia, cola e apaga.",
               "The list shows the pedal's patches, numbered as on its display. Click to open one, drag to move "
               "it (Ctrl copies) and search by name. Right click copies, pastes and deletes."),
             lambda: [ed.t_side]),
        Step(t("Nome e salvar", "Name and save"),
             t("O nome do patch é editado aqui. As mudanças tocam na hora na pedaleira; \"Salvar no pedal\" "
               "grava de vez. \"Descartar mudanças\" volta ao que está salvo.",
               "Edit the patch name here. Changes play on the pedal at once; \"Salvar no pedal\" (Save to pedal) "
               "stores them. \"Descartar mudanças\" (Discard changes) goes back to what is stored."),
             lambda: [ed.patch_no, ed.patch_name, ed.btn_store]),
        Step(t("Uso do DSP", "DSP use"),
             t("Soma o custo dos efeitos do patch. Quando passa do limite, a pedaleira pode recusar o efeito ou "
               "o som pode estalar; o número fica vermelho antes disso.",
               "The sum of the patch's effect costs. Past the limit the pedal may refuse the effect or the sound "
               "may crackle; the number turns red before that."),
             lambda: [ed.t_dsp]),
        Step(t("A pedaleira", "The pedalboard"),
             t("Os 6 pedais do patch, na ordem do sinal (entrada → saída). Clique num pedal para editar, "
               "arraste para trocar de lugar e gire os knobs com a roda do mouse.",
               "The patch's 6 pedals in signal order (input → output). Click a pedal to edit it, drag it to "
               "move it and turn knobs with the mouse wheel."),
             lambda: [ed.t_board]),
        Step(t("Parâmetros", "Parameters"),
             t("Os knobs do pedal selecionado, com os valores atuais. Aqui também se liga e desliga o efeito.",
               "The knobs of the selected pedal and their values. The effect is switched on and off here too."),
             lambda: [ed.t_knobs]),
        Step(t("Biblioteca de efeitos", "Effect library"),
             t("Todos os efeitos da pedaleira, com o custo de DSP de cada um. Clique num efeito para colocá-lo "
               "no pedal selecionado. A busca aceita nome ou tipo.",
               "Every effect of the pedal with its DSP cost. Click an effect to put it in the selected pedal. "
               "Search by name or type."),
             lambda: [ed.t_library]),
        Step(t("Firmware: CabIR e NAM", "Firmware: CabIR and NAM"),
             t("Aqui você escolhe o que vai na imagem da pedaleira: seus IRs de gabinete (CabIR), uma captura "
               "NAM ou IRs no lugar dos CABs dos amps. À direita, a imagem é montada e gravada na pedaleira.",
               "Choose what goes in the pedal's image: your cabinet IRs (CabIR), a NAM capture or IRs in place of "
               "the amps' CABs. On the right the image is built and written to the pedal."),
             lambda: [nav(1), fw.t_modes, fw.t_flash], enter=lambda: win._go(1)),
        Step(t("Configurações", "Settings"),
             t("Porta MIDI, forma de gravar o firmware, pasta dos backups, limites de DSP, roda do mouse e "
               "atualizações. Aqui ficam também o idioma do app e o botão \"Ver o tutorial\".",
               "MIDI port, how the firmware is written, backup folder, DSP limits, mouse wheel and updates. The "
               "app's language and the \"Ver o tutorial\" (Show the tour) button are here too."),
             lambda: [nav(2), win.settings_page.lang, win.settings_page.t_tour], enter=lambda: win._go(2)),
        Step(t("Pronto!", "All set!"),
             t("Marque \"Não mostrar mais\" para o tour não abrir de novo. Bons timbres!",
               "Tick \"Don't show again\" so the tour does not open again. Enjoy your tones!"),
             enter=lambda: win._go(0)),
    ]


class Tour(QWidget):
    """Covers the window; paints the dark layer with a hole over the targets."""
    finished = Signal(bool)                       # True = "Não mostrar mais" ticked

    def __init__(self, win, step_list):
        super().__init__(win)
        self.win, self.steps, self.i = win, step_list, 0
        self.holes, self.path = [], QPainterPath()
        self.scrolled = {}                        # scroll area -> where it was, put back on close
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setFocusPolicy(Qt.StrongFocus)
        self.bubble = QFrame(self)
        self.bubble.setObjectName("tourBubble")
        self.bubble.setStyleSheet(
            f"QFrame#tourBubble {{ background: {theme.PANEL}; border: 1px solid {theme.ACCENT}; border-radius: 10px; }}"
            f"QLabel#tourCount {{ color: {theme.ACCENT}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}"
            f"QLabel#tourTitle {{ color: {theme.TEXT}; font-size: 17px; font-weight: 700; }}"
            f"QLabel#tourBody {{ color: {theme.TEXT}; font-size: 13px; }}")
        self.bubble.setFixedWidth(WIDTH)
        v = QVBoxLayout(self.bubble)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(8)
        self.count = QLabel()
        self.count.setObjectName("tourCount")
        self.title = QLabel()
        self.title.setObjectName("tourTitle")
        self.title.setWordWrap(True)
        self.body = QLabel()
        self.body.setObjectName("tourBody")
        self.body.setWordWrap(True)
        v.addWidget(self.count)
        v.addWidget(self.title)
        v.addWidget(self.body)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.skip = QPushButton(t("Pular", "Skip"))
        self.skip.clicked.connect(self.close_tour)
        self.back = QPushButton(t("Voltar", "Back"))
        self.back.clicked.connect(lambda: self.go(self.i - 1))
        self.next = QPushButton()
        self.next.setObjectName("primary")
        self.next.clicked.connect(self._next)
        row.addWidget(self.skip)
        row.addStretch(1)
        row.addWidget(self.back)
        row.addWidget(self.next)
        v.addSpacing(4)
        v.addLayout(row)
        self.never = QCheckBox(t("Não mostrar mais", "Don't show again"))
        v.addWidget(self.never)
        win.installEventFilter(self)
        self.setGeometry(win.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.go(0)

    # -------------------------------------------------------------- steps
    def go(self, i):
        if not 0 <= i < len(self.steps):
            return
        self.i = i
        s = self.steps[i]
        if s.enter:
            s.enter()
        self.count.setText(t(f"PASSO {i + 1} DE {len(self.steps)}", f"STEP {i + 1} OF {len(self.steps)}"))
        self.title.setText(s.title)
        self.body.setText(s.body)
        self.back.setEnabled(i > 0)
        last = i == len(self.steps) - 1
        self.next.setText(t("Concluir", "Finish") if last else t("Próximo", "Next"))
        self.skip.setVisible(not last)
        self._place()

    def _next(self):
        if self.i == len(self.steps) - 1:
            self.close_tour()
        else:
            self.go(self.i + 1)

    def close_tour(self):
        self.win.removeEventFilter(self)
        for a, v in self.scrolled.items():
            a.verticalScrollBar().setValue(v)
        self.finished.emit(self.never.isChecked())
        self.hide()
        self.deleteLater()

    # -------------------------------------------------------------- geometry
    def _holes(self):
        """One padded rectangle per visible target, scrolled into view first; the last one is the
        callout's anchor."""
        out = []
        for w in self.steps[self.i].targets():
            if w is None or not w.isVisible():
                continue
            a = w.parentWidget()
            while a is not None and not isinstance(a, QScrollArea):
                a = a.parentWidget()
            if a is not None and w.height() < a.viewport().height():
                self.scrolled.setdefault(a, a.verticalScrollBar().value())
                a.ensureWidgetVisible(w, 40, 60)
            r = QRect(w.mapTo(self.win, QPoint(0, 0)), w.size()).adjusted(-PAD, -PAD, PAD, PAD)
            r = r.intersected(self.rect().adjusted(4, 4, -4, -4))
            if not r.isEmpty():
                out.append(r)
        return out

    def _place(self):
        self.holes = self._holes()
        self.path = QPainterPath()
        for r in self.holes:
            one = QPainterPath()
            one.addRoundedRect(QRectF(r), 10, 10)
            self.path = self.path.united(one)
        self.bubble.adjustSize()
        bw, bh = self.bubble.width(), self.bubble.sizeHint().height()
        W, H = self.width(), self.height()
        if not self.holes:
            x, y = (W - bw) // 2, (H - bh) // 2
        else:
            h = self.holes[-1]
            cy = max(12, min(H - bh - 12, h.center().y() - bh // 2))
            cx = max(12, min(W - bw - 12, h.center().x() - bw // 2))
            options = [(h.right() + GAP, cy), (cx, h.bottom() + GAP), (h.left() - GAP - bw, cy), (cx, h.top() - GAP - bh)]

            def ok(x, y):
                b = QRect(x, y, bw, bh)
                return (x >= 12 and y >= 12 and x + bw <= W - 12 and y + bh <= H - 12
                        and not any(b.intersects(r) for r in self.holes))
            fits = [(x, y) for x, y in options if ok(x, y)]
            # inside a big highlight (a whole page): bottom right corner of it
            x, y = fits[0] if fits else (min(W - bw - 12, h.right() - bw - 16), min(H - bh - 12, h.bottom() - bh - 16))
        self.bubble.setGeometry(x, y, bw, bh)
        self.update()

    def eventFilter(self, obj, ev):
        if obj is self.win and ev.type() == QEvent.Resize:
            self.setGeometry(self.win.rect())
            self._place()
        return False

    # -------------------------------------------------------------- painting and input
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dim = QPainterPath()
        dim.addRect(QRectF(self.rect()))
        p.fillPath(dim.subtracted(self.path), QColor(4, 5, 6, 205))
        if self.holes:
            p.setPen(QPen(QColor(theme.ACCENT), 2))
            p.drawPath(self.path)

    def mousePressEvent(self, e):                 # the app behind does not get clicks during the tour
        e.accept()

    def wheelEvent(self, e):
        e.accept()

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Right, Qt.Key_Return, Qt.Key_Enter):
            self._next()
        elif k == Qt.Key_Left:
            self.go(self.i - 1)
        elif k == Qt.Key_Escape:
            self.close_tour()
        else:
            super().keyPressEvent(e)
