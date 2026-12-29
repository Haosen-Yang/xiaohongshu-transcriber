"""小红书转文字 · Windows 图形界面。"""
from __future__ import annotations

import ctypes as C
import os
import sys
import queue
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSize, QStandardPaths, QUrl, QSettings
from PySide6.QtGui import QIcon, QPainter, QPixmap, QDesktopServices
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QComboBox, QDialog, QCheckBox,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

import core
import deepseek
import proofread
import note_browser
from xhs_source import extract_url, UserError

TITLE = "小红书转文字"
RED = "#E62D4B"
SLATE = "#5A6173"
ICONS = {
 "down":"M6 9l6 6 6-6",
 "account":"M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 6 0 0 1 16 0",
 "link":"M9 7H7a5 5 0 1 0 0 10h2 M15 7h2a5 5 0 1 1 0 10h-2 M8 12h8",
 "folder":"M3 9V5a1 1 0 0 1 1-1h5l3 3h7a2 2 0 0 1 2 2v1 M3 10h18a1 1 0 0 1 1 1l-2 8H3L2 11a1 1 0 0 1 1-1Z",
 "copy":"M9 9h11v12H9z M15 6V3H4v12h2",
 "paste":"M8 5H5v16h14V5h-3M9 3h6v4H9z M9 12h6M9 16h4",
 "audio":"M3 10v4M7.5 6v12M12 3v18M16.5 7v10M21 10v4",
 "video":"M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2z M10 9v6l5-3z",
 "txt":"M6 3h8l5 5v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z M14 3v6h5 M9 13h6M9 17h5",
 "check":"M4 12l5 5L20 6",
 "help":"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M9.5 9.5a2.5 2.5 0 1 1 3.3 2.4Q12 12.2 12 14 M12 17h.01",
 "stop":"M6 6h12v12H6z",
 "external":"M12 5H4v15h15v-8 M14 3h7v7 M21 3l-11 11",
 "alert":"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v6 M12 16.5h.01",
 "save":"M12 3v12m-4-4 4 4 4-4 M4 16v4h16v-4",
}
STYLE="""
QWidget {font-family:"Microsoft YaHei UI"; font-size:14px; color:#222636;}
QMainWindow,QMessageBox {background:#faf8f9;}
QDialog {background:white;}
QWidget#root {background:qlineargradient(x1:0,y1:0,x2:0.5,y2:1,stop:0 #fff1f2,stop:0.4 #fbf8f9,stop:1 #f4f6fa);}
QFrame#card {background:white;border:1px solid #e8e5e9;border-radius:16px;}
QFrame#rule {background:#eeeef2;min-height:1px;max-height:1px;}
QLabel {background:transparent;}
QLabel#title {font-size:25px;font-weight:700; color:#211e29;}
QLabel#headline {font-size:17px;font-weight:600;}
QLabel#caption {font-size:13px;color:#727789;}
QLabel#mainmsg {font-size:16px;font-weight:600;color:#36394a;}
QLabel#badge {border-radius:10px; color:#087358; background:#ddf6ee; font-weight:600; font-size:12px;padding:5px 10px;}
QLabel#round {background:#fff0f2;border-radius:18px;}
QLabel#status {font-size:13px;color:#5b6274;}
QPushButton {background:white;border:1px solid #dfdfe6;border-radius:10px;padding:0 14px;font-weight:500;}
QPushButton:hover {color:#bc203b;background:#fff5f7;border-color:#f6b1bf;}
QPushButton:pressed {background:#ffebef;}
QPushButton#go {background:#e52b4a;color:white;border:none;font-size:15px;font-weight:600;padding:0 23px;}
QPushButton#go:hover {background:#cf213e;}
QPushButton#go:pressed {background:#b91e36;}
QPushButton#light {background:#fff0f3;color:#c12641;border:none;font-weight:600;}
QPushButton#light:hover {background:#ffe4e9;}
QPushButton#plain {background:transparent;border:none;padding:0 7px;color:#52596c;}
QPushButton#plain:hover {background:#f2edf0;color:#b1213d;}
QPushButton:disabled, QPushButton#go:disabled, QPushButton#light:disabled {background:#f4f4f6;color:#9196a5;border:none;}
QLineEdit {background:#fcfbfc;border:1px solid #dfdfe6;border-radius:10px;padding:0 10px;selection-background-color:#ee536c;}
QLineEdit:focus {background:#fff;border-color:#ed647b;}
QLineEdit:disabled {background:#f7f7f8;color:#747888;}
QComboBox {background:#fcfbfc; border:1px solid #dfdfe6; padding:5px 9px; border-radius:8px; min-height:22px;}
QComboBox:hover {border-color:#ee7a8e;}
QComboBox::drop-down {border:none;width:22px;}
QComboBox QAbstractItemView {background:white;selection-background-color:#ffe4e9;selection-color:#ac1536;}
QPlainTextEdit#words {border:1px solid #dfdfe6;border-radius:9px; font-size:14px;}
QPlainTextEdit {background:white;border:none;selection-background-color:#ffe4e9;selection-color:#231a20;font-size:16px;padding:4px;}
QProgressBar {border:none;background:#f1edf0;border-radius:3px;}
QProgressBar::chunk {background:#ed415b;border-radius:3px;}
QScrollBar:vertical {background:transparent;width:10px;margin:1px;}
QScrollBar::handle:vertical {background:#d9dae1;min-height:24px;border-radius:4px;}
QScrollBar::handle:vertical:hover {background:#bcbfca;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:transparent;}
QToolTip {background:white;color:#343747;border:1px solid #e7e2e5;padding:5px;}
"""


def vector(name, color=SLATE, size=18):
    source = f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="{ICONS[name]}" stroke="{color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" fill="none"/></svg>'
    pix = QPixmap(size*3, size*3)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(source.encode()).render(painter)
    painter.end()
    pix.setDevicePixelRatio(3)
    return pix


def label(text, kind=""):
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(kind)
    widget.setText(text)
    return widget


def button(text, action, symbol="", kind="", height=38):
    btn = QPushButton((" " if symbol else "") + text)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setObjectName(kind)
    btn.setFixedHeight(height)
    if symbol:
        color = {"light":RED,"go":"white"}.get(kind, SLATE)
        btn.setIcon(QIcon(vector(symbol, color)))
        btn.setIconSize(QSize(18,18))
    btn.clicked.connect(action)
    return btn


def row(box, space=10):
    line = QHBoxLayout()
    line.setSpacing(space)
    box.addLayout(line)
    return line


def card(box, stretch=0):
    frame = QFrame()
    frame.setObjectName("card")
    inner = QVBoxLayout(frame)
    inner.setContentsMargins(22,17,22,18)
    inner.setSpacing(13)
    box.addWidget(frame,stretch)
    return inner


def open_path(path):
    try:
        os.startfile(str(path))
    except OSError:
        QMessageBox.warning(None,TITLE,"文件或目录无法打开，请检查是否仍然存在。")


class Choice(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.drawPixmap(self.width()-25,(self.height()-16)//2, vector("down",size=16))
        painter.end()


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(TITLE)
        self.setMinimumSize(715,560)
        self.resize(848,min(700,self.screen().availableGeometry().height()-55))
        self.setAcceptDrops(True)
        docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        self.output = (Path(docs) if docs else Path.home())/"小红书逐字稿"
        self.current = None
        self.api_key = ""
        self.settings = QSettings("NoteVoiceXHS","Transcription")
        self.versions = {}
        self.notice = ""
        self.busy = self.quitting = False
        self.cancel = threading.Event()
        self.finish = threading.Event()
        self.queue = queue.Queue()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.receive)
        self.timer.setInterval(70)
        body = QWidget()
        body.setObjectName("root")
        self.setCentralWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(26,19,26,18)
        root.setSpacing(13)
        header = row(root,11)
        logo = label("")
        pic = QPixmap(str(core.ASSETS/"assets"/"note.png")).scaled(144,144,Qt.KeepAspectRatio,Qt.SmoothTransformation)
        pic.setDevicePixelRatio(3)
        logo.setPixmap(pic)
        header.addWidget(logo)
        self.title_label = label(TITLE,"title")
        header.addWidget(self.title_label)
        self.badge = label("本地免费","badge")
        header.addWidget(self.badge,0,Qt.AlignVCenter)
        header.addStretch()
        self.account = button("登录小红书",self.sign_in,"account","light")
        header.addWidget(self.account)
        header.addWidget(button("使用帮助",self.help,"help","plain"))
        header.addWidget(button("稿件文件夹",self.folder,"folder"))
        src = card(root)
        head = row(src,14)
        head.addWidget(label("视频链接","headline"))
        head.addStretch()
        head.addWidget(label("首次使用请先在软件内登录，再粘贴分享链接","caption"))
        source = row(src)
        self.field = QLineEdit()
        self.field.setFixedHeight(46)
        self.field.setPlaceholderText("粘贴分享链接，可以带文案")
        self.field.addAction(QIcon(vector("link")),QLineEdit.LeadingPosition)
        self.field.setClearButtonEnabled(True)
        self.field.returnPressed.connect(self.link)
        self.paste = button("粘贴",self.paste_link,"paste","",46)
        self.start = button("开始转写",self.link,"","go",46)
        source.addWidget(self.field,1)
        source.addWidget(self.paste)
        source.addWidget(self.start)
        alt = row(src)
        self.local = button("选择本地视频",self.pick,"video")
        self.record = button("录电脑声音",self.recording,"audio")
        alt.addWidget(self.local)
        alt.addWidget(self.record)
        alt.addStretch()
        self.word_btn = button("校稿词表",self.edit_words,"txt","plain",34)
        self.key_btn = button("DeepSeek 密钥",self.key_dialog,"","plain",34)
        alt.addWidget(self.word_btn)
        alt.addWidget(self.key_btn)
        options = row(src,10)
        options.addWidget(label("语音转写","caption"))
        self.speech = Choice()
        self.speech.addItem("本地千问  ·  免费","local")
        self.speech.addItem("DeepSeek  ·  付费","ds")
        options.addWidget(self.speech,1)
        options.addSpacing(10)
        options.addWidget(label("自动校稿","caption"))
        self.proof = Choice()
        self.proof.addItem("本地基础  ·  免费","local")
        self.proof.addItem("DeepSeek 智能  ·  付费","ds")
        self.proof.addItem("关闭校稿","off")
        options.addWidget(self.proof,1)
        self.proof.currentIndexChanged.connect(self.mode_changed)
        self.speech.currentIndexChanged.connect(self.mode_changed)
        for combo in (self.proof,self.speech):
            combo.setCursor(Qt.PointingHandCursor)
            combo.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        out = card(root,1)
        toolbar = row(out)
        toolbar.addWidget(label("逐字稿","headline"))
        self.version = Choice()
        self.version.setMinimumWidth(94)
        self.version.currentIndexChanged.connect(self.switch_version)
        self.version.hide()
        toolbar.addWidget(self.version)
        self.length = label("","caption")
        toolbar.addWidget(self.length)
        toolbar.addStretch()
        self.open = button("打开 TXT",self.open_result,"txt","plain",36)
        self.copy = button("复制全文",self.copy_text,"copy","light",36)
        toolbar.addWidget(self.open)
        toolbar.addWidget(self.copy)
        self.open.setEnabled(False)
        self.copy.setEnabled(False)
        line = QFrame()
        line.setObjectName("rule")
        out.addWidget(line)
        self.pages = QStackedWidget()
        out.addWidget(self.pages,1)
        empty = QWidget()
        center = QVBoxLayout(empty)
        center.setContentsMargins(0,0,0,0)
        center.setSpacing(9)
        self.mark = label("","round")
        self.mark.setAlignment(Qt.AlignCenter)
        self.mark.setFixedSize(60,60)
        self.heading = label("","mainmsg")
        self.hint = label("","caption")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)
        center.addStretch()
        center.addWidget(self.mark,0,Qt.AlignHCenter)
        center.addWidget(self.heading,0,Qt.AlignHCenter)
        center.addWidget(self.hint)
        self.original = button("在浏览器打开原笔记",self.open_note,"external","light")
        center.addWidget(self.original,0,Qt.AlignHCenter)
        center.addStretch()
        self.pages.addWidget(empty)
        self.content = QPlainTextEdit()
        self.content.setReadOnly(True)
        self.content.setPlaceholderText("识别结果会逐段出现在这里")
        self.pages.addWidget(self.content)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(6)
        self.bar.setTextVisible(False)
        self.bar.hide()
        out.addWidget(self.bar)
        footer = row(root)
        self.status = label("","status")
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        footer.addWidget(self.status,1)
        self.stop = button("取消",self.abort,"","",38)
        self.done = button("结束录音并转写",self.finish_recording,"stop","go",40)
        self.stop.hide()
        self.done.hide()
        footer.addWidget(self.stop)
        footer.addWidget(self.done)
        self.status.setText("自动保存到「文档 → 小红书逐字稿」")
        self.status.setToolTip(str(self.output))
        self.show_message("audio","视频里说的话会显示在这里","自动保留原稿。基础校稿可纠正常见误听，常用人名和术语可以添加到词表。")
        self.field.setFocus()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"title_label"):
            self.title_label.setStyleSheet("font-size:21px" if event.size().width()<775 else "")

    def show_message(self,symbol,title,tip,open_note=False):
        self.mark.setPixmap(vector(symbol,RED,31))
        self.heading.setText(title)
        self.hint.setText(tip)
        self.original.setVisible(open_note)
        self.pages.setCurrentIndex(0)

    def mode_changed(self):
        remote = "ds" in (self.speech.currentData(),self.proof.currentData())
        self.badge.setText("按次确认" if remote else "本地免费")
        self.badge.setStyleSheet("color:#aa4011;background:#ffeddc" if remote else "")
        self.word_btn.setEnabled(self.proof.currentData()=="local")
        self.status.setText("使用 DeepSeek 前会单独确认上传内容与计费项目。" if remote else
                            "本地千问使用 CPU，转写和基础校稿均免费。")

    def edit_words(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("本地校稿词表")
        dlg.setMinimumWidth(460)
        box = QVBoxLayout(dlg)
        box.setContentsMargins(22,20,22,20)
        box.addWidget(label("每行填一对「常错词=正确词」","headline"))
        box.addWidget(label("只应用于本地基础校稿，逐字稿原文不会改动。","caption"))
        edit = QPlainTextEdit()
        edit.setObjectName("words")
        edit.setPlaceholderText("例如\n千问模型儿=千问模型\n集电级电流=集电极电流")
        edit.setPlainText(self.settings.value("words",""))
        box.addWidget(edit)
        info = label("保存后从下一次转写开始生效。","caption")
        box.addWidget(info)
        def save():
            value = edit.toPlainText()
            try:
                proofread.dictionary(value)
            except UserError as exc:
                info.setText(str(exc))
                return
            self.settings.setValue("words",value)
            dlg.accept()
        bottom = row(box)
        bottom.addStretch()
        bottom.addWidget(button("取消",dlg.reject))
        bottom.addWidget(button("保存词表",save,"","go"))
        dlg.exec()

    def key_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("DeepSeek 密钥")
        dlg.setMinimumWidth(458)
        box = QVBoxLayout(dlg)
        box.setContentsMargins(23,20,23,20)
        box.setSpacing(14)
        box.addWidget(label("使用自己的 DeepSeek API Key","headline"))
        box.addWidget(label("本地模式不需要密钥。填写或保存密钥不会发起请求。","caption"))
        try:
            stored = bool(deepseek.load_key())
        except UserError:
            stored = False
        edit = QLineEdit()
        edit.setFixedHeight(42)
        edit.setEchoMode(QLineEdit.Password)
        edit.setPlaceholderText("已配置密钥，粘贴新密钥可替换" if stored or self.api_key else "粘贴 API Key")
        box.addWidget(edit)
        remember = QCheckBox("记在这台电脑的 Windows 凭据管理器中")
        remember.setChecked(stored)
        box.addWidget(remember)
        hint = label("不勾选时，新密钥仅在软件关闭前有效。","caption")
        box.addWidget(hint)
        def save():
            key = edit.text().strip()
            if not deepseek.valid(key):
                hint.setText("请粘贴完整密钥，不要带空格或说明文字。")
                return
            if remember.isChecked():
                try:
                    deepseek.store_key(key)
                except UserError as exc:
                    hint.setText(str(exc))
                    return
            self.api_key = key
            dlg.accept()
        def remove():
            if QMessageBox.question(dlg,"移除密钥","清除本软件在这台电脑上保存的密钥？",
                    QMessageBox.Yes|QMessageBox.No,QMessageBox.No) != QMessageBox.Yes:
                return
            try:
                deepseek.store_key("")
            except UserError as exc:
                hint.setText(str(exc))
                return
            self.api_key = ""
            dlg.reject()
            self.status.setText("已移除本软件保存的密钥。")
        bottom = row(box)
        if self.api_key or stored:
            bottom.addWidget(button("移除密钥",remove,"","plain"))
        bottom.addStretch()
        bottom.addWidget(button("取消",dlg.reject))
        bottom.addWidget(button("确认",save,"","go"))
        edit.returnPressed.connect(save)
        if dlg.exec():
            self.status.setText("密钥已设置。付费请求仍需单独确认。")

    def confirm_cost(self,seconds,characters):
        if self.cancel.is_set():
            return False
        box = QMessageBox(self)
        box.setWindowTitle("确认本次 DeepSeek 用量")
        box.setText("允许本次任务使用付费 API 吗？")
        if seconds is not None:
            detail = f"将上传约 {core.timecode(seconds)} 的音频，分段进行语音识别，按音频时长计费。"
            if self.proof.currentData()=="ds":
                detail += "\n转写后还会上传逐字稿进行智能校稿，另按文字用量计费。"
        else:
            detail = f"已在本机保存原稿。仅上传约 {characters} 字的逐字稿进行智能校稿，按文字用量计费。音频留在本机。"
        box.setInformativeText(detail + "\n\n由 DeepSeek 官方 API 用你的密钥扣费，价格以官网为准。不会发送视频画面、分享链接或登录信息。")
        yes = box.addButton("同意本次付费",QMessageBox.AcceptRole)
        no = box.addButton("取消" if seconds is not None else "只保留原稿",QMessageBox.RejectRole)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        box.exec()
        return box.clickedButton()==yes

    def switch_version(self):
        item = self.versions.get(self.version.currentText())
        if item:
            self.current,text = item
            self.content.setPlainText(text)
            self.length.setText(f"{len(text)} 字")
            self.open.setToolTip(str(self.current))

    def folder(self):
        try:
            self.output.mkdir(parents=True,exist_ok=True)
        except OSError:
            QMessageBox.warning(self,TITLE,"无法访问文档文件夹，请检查当前用户的写入权限。")
            return
        open_path(self.output)

    def open_result(self):
        if self.current:
            open_path(self.current)

    def copy_text(self):
        QApplication.clipboard().setText(self.content.toPlainText())
        self.copy.setText(" 已复制")
        QTimer.singleShot(1800,lambda: self.copy.setText(" 复制全文"))

    def help(self):
        box = QMessageBox(self)
        box.setWindowTitle("使用帮助")
        box.setTextFormat(Qt.PlainText)
        box.setText("怎样把视频里的话变成文字？")
        box.setInformativeText(
            "① 点击「登录小红书」，在小红书官网扫码。完成后返回，粘贴一条视频分享链接并点「开始转写」。工具会自动读取能正常播放且提供视频文件的笔记。\n\n"
            "登录状态由内置浏览器保存在这台电脑上，过期后需重新登录。共用电脑时，请在登录窗口点「清除本机登录」。\n\n"
            "② 如果需要登录或链接不可用，可把已获准保存的视频拖进窗口。支持 MP4、MOV、M4A、MP3、WAV 等格式。\n\n"
            "③ 能在电脑上正常播放时，可先点「录电脑声音」，确认后再播放。播完点「结束录音并转写」。录制期间请关闭其他声音。\n\n"
            "本地千问无需显卡。基础校稿按常见搭配和自定义词表纠错，无法保证听准所有词。改动会另存为校对稿，原稿一直保留。\n\n"
            "DeepSeek 语音转写和智能校稿可分别选择。请点「DeepSeek 密钥」填写自己的密钥，逐次确认后才会上传和计费。长音频自动分段。请只处理有权使用的内容。")
        box.addButton("知道了",QMessageBox.AcceptRole)
        box.exec()

    def paste_link(self):
        text = QApplication.clipboard().text().strip()
        if not text:
            self.status.setText("剪贴板里还没有链接，请先在小红书复制分享链接。")
            return
        self.field.setText(" ".join(text.splitlines()))
        self.field.setCursorPosition(0)
        self.field.setFocus()

    def sign_in(self):
        if self.busy:
            return
        self.cancel.clear()
        self.set_busy(True)
        self.start.setText("登录中…")
        self.bar.hide()
        self.status.setText("请在小红书官网完成登录，再点「完成并返回」。")
        self.timer.start()
        def worker():
            try:
                status = note_browser.login(self.cancel)
                msg = "本机登录数据已清除。" if status == "cleared" else "若已完成登录，现在可以粘贴小红书视频链接。"
            except UserError as exc:
                msg = str(exc)
            except Exception:
                msg = note_browser.RUNTIME
            self.queue.put(("account",msg,None))
        threading.Thread(target=worker,daemon=True).start()

    def link(self):
        if self.busy:
            return
        try:
            url = extract_url(self.field.text())
        except UserError as exc:
            self.status.setText(str(exc))
            self.field.setFocus()
            return
        self.begin(url)

    def open_note(self):
        if isinstance(self.source,str):
            QDesktopServices.openUrl(QUrl(self.source))

    def pick(self):
        patterns = " ".join("*"+s for s in sorted(core.FORMATS))
        name,_ = QFileDialog.getOpenFileName(self,"选择要转写的视频或音频","",f"视频和音频 ({patterns})")
        if name:
            self.begin(Path(name))

    def dragEnterEvent(self,e):
        urls = e.mimeData().urls()
        if not self.busy and len(urls) == 1 and urls[0].isLocalFile():
            e.acceptProposedAction()

    def dropEvent(self,e):
        if self.busy:
            return
        urls = e.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            e.acceptProposedAction()
            self.begin(Path(urls[0].toLocalFile()))

    def recording(self):
        if self.busy:
            return
        dialog = QMessageBox(self)
        dialog.setWindowTitle("录电脑声音")
        dialog.setText("准备好要播放的视频了吗？")
        dialog.setInformativeText("确认后会录下默认扬声器或耳机播放的所有声音，包括通知和通话。请先关闭其他有声程序，只录已获授权的内容。\n\n不会打开麦克风。录音临时保存在本机，转写结束后自动删除。")
        yes = dialog.addButton("开始录电脑声音",QMessageBox.AcceptRole)
        no = dialog.addButton("取消",QMessageBox.RejectRole)
        dialog.setDefaultButton(no)
        dialog.exec()
        if dialog.clickedButton() == yes:
            self.begin(None)

    def finish_recording(self):
        self.finish.set()
        self.done.hide()
        self.status.setText("录音已结束，正在准备转写…")

    def abort(self):
        self.cancel.set()
        self.stop.setEnabled(False)
        self.done.hide()
        self.status.setText("正在停止，等待当前操作结束…")

    def set_busy(self,active):
        self.busy = active
        for widget in (self.start,self.paste,self.field,self.record,self.local,self.account,
                       self.speech,self.proof,self.key_btn,self.word_btn):
            widget.setEnabled(not active)
        self.word_btn.setEnabled(not active and self.proof.currentData()=="local")
        self.start.setText("处理中…" if active else "开始转写")
        self.stop.setVisible(active)
        self.stop.setEnabled(active)
        self.done.hide()
        self.bar.setVisible(active)
        self.bar.setValue(0)

    def begin(self,source):
        if self.busy:
            return
        if isinstance(source,Path) and source.suffix.lower() not in core.FORMATS:
            self.status.setText("暂不支持这种文件，请选择 MP4、MOV、MP3 或 WAV 等格式。")
            return
        speech, proof = self.speech.currentData(), self.proof.currentData()
        if "ds" in (speech,proof) and not self.api_key:
            try:
                self.api_key = deepseek.load_key()
            except UserError as exc:
                self.status.setText(str(exc))
            if not self.api_key:
                self.key_dialog()
                if not self.api_key:
                    self.status.setText("未配置密钥。选择本地千问和基础校稿即可免费使用。")
                    return
        words = proofread.dictionary(self.settings.value("words","")) if proof=="local" else {}
        self.source = source
        self.current = None
        self.versions.clear()
        self.version.clear()
        self.version.hide()
        self.notice = ""
        self.length.clear()
        self.open.setEnabled(False)
        self.copy.setEnabled(False)
        self.content.clear()
        self.show_message("audio","正在准备…","使用 DeepSeek 前会再次确认。" if "ds" in (speech,proof) else "转写会在本机完成。")
        self.status.setText("正在准备…")
        self.cancel.clear()
        self.finish.clear()
        self.set_busy(True)
        self.timer.start()
        threading.Thread(target=self.worker, args=(source,speech,proof,words), daemon=True).start()

    def worker(self,source,speech,proof,words):
        def emit(kind,value,percent=None):
            self.queue.put((kind,value,percent))
        def authorize(seconds,characters):
            reply = queue.Queue(1)
            emit("confirm",(seconds,characters,reply))
            while not self.cancel.is_set():
                try:
                    return reply.get(timeout=.1)
                except queue.Empty:
                    pass
        try:
            self.output.mkdir(exist_ok=True,parents=True)
            result = core.run(source,self.output,self.cancel,self.finish,emit,
                              speech=speech,proof=proof,words=words,authorize=authorize)
        except Exception as exc:
            if self.cancel.is_set() or isinstance(exc,core.Cancelled):
                emit("cancel","")
            elif isinstance(exc,UserError):
                emit("error",str(exc))
            elif isinstance(exc,PermissionError):
                emit("error","文件无法读写，请检查视频和「文档」文件夹的使用权限。")
            elif isinstance(exc,OSError):
                emit("error","请检查可用磁盘空间、视频文件和安装文件是否完整。")
            else:
                emit("error",f"本机处理遇到问题（{type(exc).__name__}）。请重试或重新安装。")
        else:
            emit("saved",result)

    def receive(self):
        while not self.queue.empty():
            kind,value,percent = self.queue.get_nowait()
            if kind=="confirm":
                seconds,characters,reply = value
                reply.put(self.api_key if self.confirm_cost(seconds,characters) else None)
                continue
            if kind=="original":
                self.versions["原稿"] = (value,self.content.toPlainText())
                self.current = value
                self.open.setEnabled(True)
                self.copy.setEnabled(True)
                continue
            if kind=="notice":
                self.notice = value
                continue
            if kind == "text":
                self.pages.setCurrentIndex(1)
                self.content.appendPlainText(value)
                self.length.setText(f"{self.content.document().characterCount()-1} 字")
                continue
            if kind in ("progress","record"):
                if self.cancel.is_set():
                    continue
                self.status.setText(value)
                if kind == "record" and not self.finish.is_set():
                    self.show_message("audio","正在录电脑声音","现在播放视频，播完后点右下方「结束录音并转写」。")
                    self.done.show()
                    self.bar.hide()
                elif kind == "progress":
                    self.bar.show()
                    self.bar.setValue(percent or 0)
                    if not self.content.toPlainText():
                        self.show_message("audio",value,"第一段识别完成后就能看到文字。")
                continue
            self.timer.stop()
            self.set_busy(False)
            self.copy.setEnabled(bool(self.content.toPlainText()))
            if self.quitting:
                self.close()
                return
            if kind == "account":
                self.status.setText(value)
                self.status.setToolTip(value)
                self.field.setFocus()
            elif kind == "saved":
                self.current = value
                self.open.setEnabled(True)
                self.pages.setCurrentIndex(1)
                self.open.setToolTip(str(value))
                msg = self.notice or ("已保存到「文档 → 小红书逐字稿」  ·  " + value.name)
                if self.versions and value != self.versions["原稿"][0]:
                    try:
                        text = value.read_text(encoding="utf-8-sig").rstrip("\n")
                    except OSError:
                        self.current = self.versions["原稿"][0]
                        msg = "暂时无法打开校对稿，当前显示原稿。"
                    else:
                        self.versions["校对稿"] = (value,text)
                        self.version.addItems(["校对稿","原稿"])
                        self.version.show()
                        msg = "已保存原稿和校对稿，可在「逐字稿」旁切换对照。"
                self.status.setText(msg)
                self.status.setToolTip(msg)
            elif kind == "cancel":
                self.status.setText("已取消。已发出的付费请求仍可能计费。" if "ds" in (self.speech.currentData(),self.proof.currentData()) else "已取消，未生成 TXT。")
                if not self.content.toPlainText():
                    self.show_message("audio","已取消","可以重新选择视频。")
            elif self.content.toPlainText():
                self.status.setText("未能保存完整稿件，可先复制已显示的文字。" + value)
                self.status.setToolTip(value)
            else:
                link = isinstance(self.source,str)
                self.show_message("alert","这次转写没有完成",value,link)
                self.status.setText("请检查登录状态或重新复制链接。也可播放视频并录制声音。" if link and "DeepSeek" not in value else "请按上方提示重试。")
            return

    def closeEvent(self,evt):
        if self.busy:
            evt.ignore()
            self.quitting = True
            self.abort()
            self.setWindowTitle("正在清理临时音频…")
        else:
            evt.accept()


def main():
    kernel = C.WinDLL("kernel32",use_last_error=True)
    kernel.CreateMutexW.restype = C.c_void_p
    kernel.CreateMutexW.argtypes = [C.c_void_p,C.c_int,C.c_wchar_p]
    mutex = kernel.CreateMutexW(None,0,r"Local\XHSNoteVoice_Desktop_v1")
    if mutex and C.get_last_error() == 183:
        user = C.windll.user32
        hwnd = user.FindWindowW(None,TITLE)
        if hwnd:
            if user.IsIconic(hwnd):
                user.ShowWindow(hwnd,9)
            user.SetForegroundWindow(hwnd)
        return
    C.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NoteVoice.XHS.Desktop")
    app = QApplication([sys.argv[0]])
    app.setApplicationName(TITLE)
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(core.ASSETS/"assets"/"note.ico")))
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    if len(sys.argv) == 2 and Path(sys.argv[1]).is_absolute() and Path(sys.argv[1]).is_file():
        QTimer.singleShot(80,lambda: window.begin(Path(sys.argv[1])))
    app.exec()


if __name__ == "__main__":
    main()

