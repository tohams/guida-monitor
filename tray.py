"""Icona nell'area di notifica di Windows (accanto all'orologio).

Chiudendo la finestra con la X il programma resta qui: monitoraggio e avvisi continuano.
Usa pywin32 (la stessa libreria della voce); se manca, attiva() restituisce False.
"""
import threading

import lingua

CLASSE = "GuidaMonitorTray"
APRI, TERMINA = 1001, 1002      # voci del menu


class Tray(threading.Thread):
    def __init__(self, icona, apri, termina):
        super().__init__(daemon=True)
        self.icona, self.apri, self.termina = str(icona), apri, termina
        self.hwnd = self.hicon = None
        self.visibile = False
        self.pronta = threading.Event()
        self.start()

    def attiva(self):
        """True se l'icona c'e' davvero (aspetta che il thread abbia provato a crearla)."""
        self.pronta.wait(5)
        return self.visibile

    def run(self):
        try:
            import win32api, win32con, win32gui
            self.api, self.con, self.gui = win32api, win32con, win32gui
            self.msg_icona = win32con.WM_USER + 20
            rinata = win32gui.RegisterWindowMessage("TaskbarCreated")   # Explorer riavviato
            wc = win32gui.WNDCLASS()
            wc.hInstance = win32api.GetModuleHandle(None)
            wc.lpszClassName = CLASSE
            wc.lpfnWndProc = {self.msg_icona: self._icona, win32con.WM_COMMAND: self._comando,
                              rinata: lambda *a: self._mostra() or 0}
            win32gui.RegisterClass(wc)
            self.hwnd = win32gui.CreateWindow(CLASSE, CLASSE, 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None)
            try:
                self.hicon = win32gui.LoadImage(0, self.icona, win32con.IMAGE_ICON,
                                                win32api.GetSystemMetrics(win32con.SM_CXSMICON),
                                                win32api.GetSystemMetrics(win32con.SM_CYSMICON),
                                                win32con.LR_LOADFROMFILE)
            except Exception:
                self.hicon = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)
            self._mostra()
        except Exception:
            pass
        self.pronta.set()
        if self.hwnd:
            self.gui.PumpMessages()

    def _mostra(self):
        g = self.gui
        try:
            g.Shell_NotifyIcon(g.NIM_ADD, (self.hwnd, 0, g.NIF_ICON | g.NIF_MESSAGE | g.NIF_TIP,
                                           self.msg_icona, self.hicon, "Guida Monitor"))
            self.visibile = True
        except Exception:
            self.visibile = False

    def avviso(self, testo):
        """Fumetto di Windows accanto all'icona."""
        g = self.gui
        try:
            g.Shell_NotifyIcon(g.NIM_MODIFY, (self.hwnd, 0, g.NIF_INFO, self.msg_icona, self.hicon,
                                              "Guida Monitor", lingua.t(testo), 10, "Guida Monitor", g.NIIF_INFO))
        except Exception:
            pass

    def togli(self):
        if self.visibile:
            self.visibile = False
            try:
                self.gui.Shell_NotifyIcon(self.gui.NIM_DELETE, (self.hwnd, 0))
            except Exception:
                pass

    # ---- messaggi di Windows
    def _icona(self, hwnd, msg, wparam, lparam):
        if lparam == self.con.WM_LBUTTONUP:
            self._avvia(self.apri)
        elif lparam == self.con.WM_RBUTTONUP:
            self._menu()
        return 0

    def _menu(self):
        g, c = self.gui, self.con
        m = g.CreatePopupMenu()
        g.AppendMenu(m, c.MF_STRING, APRI, lingua.t("Apri Guida Monitor"))
        g.AppendMenu(m, c.MF_SEPARATOR, 0, "")
        g.AppendMenu(m, c.MF_STRING, TERMINA, lingua.t("Termina sessione e crea il report"))
        g.SetMenuDefaultItem(m, APRI, 0)
        x, y = g.GetCursorPos()
        try:
            g.SetForegroundWindow(self.hwnd)      # altrimenti il menu non si chiude cliccando fuori
        except Exception:
            pass
        g.TrackPopupMenu(m, c.TPM_LEFTALIGN | c.TPM_RIGHTBUTTON, x, y, 0, self.hwnd, None)
        g.PostMessage(self.hwnd, c.WM_NULL, 0, 0)
        g.DestroyMenu(m)

    def _comando(self, hwnd, msg, wparam, lparam):
        n = wparam & 0xFFFF
        if n == APRI:
            self._avvia(self.apri)
        elif n == TERMINA:
            self._avvia(self.termina)
        return 0

    @staticmethod
    def _avvia(f):
        threading.Thread(target=f, daemon=True).start()    # non blocca l'icona
