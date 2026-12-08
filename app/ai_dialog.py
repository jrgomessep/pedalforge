"""Tone assistant: the modal of the copy and paste (mockup approved on 08/12/2026): the request is already
on the clipboard, the player pastes it into their own AI chat and brings the answer back. The panel reads
`answer` after exec()."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QVBoxLayout, QWidget)

from . import theme
from .i18n import t

QSS = f"""
QDialog {{ background: {theme.PANEL}; }}
QFrame#sendBox {{ background: {theme.PANEL2}; border-radius: 10px; }}
QLabel#stepNum {{ color: {theme.ACCENT}; background: {theme.ACCENT_BG}; border-radius: 13px; font-weight: 700;
    min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; }}
QLabel#stepDoneNum {{ color: #7fe0a3; background: #17351f; border-radius: 13px; font-weight: 700;
    min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; }}
"""
LINK = f"color:{theme.ACCENT}; text-decoration:none"


def _lbl(text, name=None, wrap=True, rich=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    if rich:
        w.setTextFormat(Qt.RichText)
        w.setOpenExternalLinks(True)
    w.setAttribute(Qt.WA_TransparentForMouseEvents, not rich)
    return w


def _step(n, text, done=False):
    row = QHBoxLayout()
    row.setSpacing(12)
    num = _lbl("✓" if done else str(n), "stepDoneNum" if done else "stepNum", wrap=False)
    num.setAlignment(Qt.AlignCenter)
    row.addWidget(num, 0, Qt.AlignTop)
    lab = _lbl(text, rich=True)
    row.addWidget(lab, 1)
    return row, lab


class SendDialog(QDialog):
    """clip: the text already on the clipboard (to copy again); intro says what it is (the request, an
    adjustment or a correction); first: the first request of a tone (a new chat) or a later one (the same chat)."""

    def __init__(self, panel, clip="", intro="", first=True):
        super().__init__(panel)
        self.panel, self.cfg = panel, panel.cfg
        self.clip, self.first = clip, first
        self.outcome, self.answer = None, ""
        self.setWindowTitle(t("Assistente de timbres", "Tone assistant"))
        self.setModal(True)
        self.setMinimumWidth(680)
        self.setStyleSheet(QSS)
        v = QVBoxLayout(self)
        v.setContentsMargins(30, 26, 30, 24)
        self.p_paste = self._paste(intro)
        v.addWidget(self.p_paste)
        self.ans.setFocus()

    def _paste(self, intro):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        v.addWidget(_lbl(t("Pelo chat de IA, sem custo extra", "Through an AI chat, at no extra cost"), "faint"))
        v.addWidget(_lbl(t("Pedir o timbre pela sua IA", "Ask your AI for the tone"), "h2"))
        box = QFrame()
        box.setObjectName("sendBox")
        bl = QHBoxLayout(box)
        bl.setContentsMargins(14, 12, 14, 12)
        bl.setSpacing(12)
        num = _lbl("✓", "stepDoneNum", wrap=False)
        num.setAlignment(Qt.AlignCenter)
        bl.addWidget(num)
        self.intro = _lbl(intro or t("<b>Pedido copiado</b> para a área de transferência.",
                                     "<b>Request copied</b> to the clipboard."), rich=True)
        bl.addWidget(self.intro, 1)
        again = QPushButton(t("Copiar de novo", "Copy again"))
        again.clicked.connect(lambda: QApplication.clipboard().setText(self.clip))
        bl.addWidget(again)
        v.addWidget(box)
        box = QFrame()
        box.setObjectName("sendBox")
        bv = QVBoxLayout(box)
        bv.setContentsMargins(14, 12, 14, 12)
        row, _ = _step(2, t("Abra uma <b>conversa nova</b> no chat da sua IA, cole com Ctrl+V e envie.<br>"
                            f"<span style='color:{theme.TEXT3}'>Abrir: <a href='https://claude.ai/new' style='{LINK}'>Claude</a>"
                            f" · <a href='https://chatgpt.com' style='{LINK}'>ChatGPT</a>"
                            f" · <a href='https://gemini.google.com' style='{LINK}'>Gemini</a></span>",
                            "Open a <b>new chat</b> in your AI, paste with Ctrl+V and send it.<br>"
                            f"<span style='color:{theme.TEXT3}'>Open: <a href='https://claude.ai/new' style='{LINK}'>Claude</a>"
                            f" · <a href='https://chatgpt.com' style='{LINK}'>ChatGPT</a>"
                            f" · <a href='https://gemini.google.com' style='{LINK}'>Gemini</a></span>")
                       if self.first else
                       t("Cole na <b>mesma conversa</b> de antes (Ctrl+V) e envie.",
                         "Paste it into the <b>same chat</b> as before (Ctrl+V) and send it."))
        bv.addLayout(row)
        v.addWidget(box)
        box = QFrame()
        box.setObjectName("sendBox")
        bv = QVBoxLayout(box)
        bv.setContentsMargins(14, 12, 14, 12)
        bv.setSpacing(10)
        row, _ = _step(3, t("Quando a IA responder, copie a <b>resposta inteira</b> e cole aqui.",
                            "When the AI answers, copy the <b>whole answer</b> and paste it here."))
        bv.addLayout(row)
        self.ans = QPlainTextEdit()
        self.ans.setPlaceholderText(t("Cole aqui a resposta da IA (pode vir com texto antes e depois, o PedalForge acha "
                                      "o patch)", "Paste the AI's answer here (text before and after is fine, "
                                      "PedalForge finds the patch)"))
        self.ans.setFixedHeight(120)
        bv.addWidget(self.ans)
        v.addWidget(box)
        v.addWidget(_lbl(t("Se a resposta vier com algum erro, o PedalForge copia um pedido de correção. Ele faz o mesmo "
                           "com os ajustes (\"menos grave\"): cole sempre na <b>mesma</b> conversa, não numa nova. Feito "
                           "e testado com o Claude; com outras IAs a resposta pode precisar de correção mais vezes.",
                           "If the answer has a mistake, PedalForge copies a correction request. It does the same for "
                           "adjustments (\"less bass\"): always paste into the <b>same</b> chat, not a new one. Made and "
                           "tested with Claude; with other AIs the answer may need correcting more often."),
                         "faint", rich=True))
        self.paste_err = _lbl("", "warnText")
        self.paste_err.hide()
        v.addWidget(self.paste_err)
        btns = QHBoxLayout()
        b = QPushButton(t("Cancelar", "Cancel"))
        b.clicked.connect(self.reject)
        btns.addWidget(b)
        btns.addStretch(1)
        b = QPushButton(t("Usar a resposta e ouvir", "Use the answer and listen"))
        b.setObjectName("primary")
        b.clicked.connect(self._use)
        btns.addWidget(b)
        v.addLayout(btns)
        return w

    def _use(self):
        txt = self.ans.toPlainText()
        if not txt.strip():
            self.paste_err.setText(t("Cole a resposta da IA primeiro.", "Paste the AI's answer first."))
            self.paste_err.show()
            return
        self.outcome, self.answer = "paste", txt
        self.accept()
