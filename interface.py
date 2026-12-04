#!/usr/bin/python3
"""
Solis Robot - SoBot

interface.py: Study interface of the Yahboom 8-LP line sensor (8 channels) over UART.
              Shows the 8 channels in real time (analog and digital), the estimated
              line position, the analog history and the raw serial data.
              Without the sensor, check "Simulator" and click Connect.

Run          : python3 interface.py
Created By   : <name>
Version      : 1.0

Company: Solis Tecnologia
"""

import csv
import math
import queue
import random
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


BAUD = 115200                                   # Line sensor baudrate
MODES = {"digital": "$0,0,1#", "analog": "$0,1,0#", "both": "$0,1,1#", "off": "$0,0,0#"}
FRAME_RE = re.compile(r"\$([DA]),((?:x\d:-?\d+,?){8})#")
PAIR_RE = re.compile(r"x(\d):(-?\d+)")

VMAX = 4096                                     # Analog scale (12 bits ADC)
COLORS = ["#e6194b", "#f58231", "#c9a800", "#3cb44b", "#16a5c4", "#4363d8", "#911eb4", "#d61fc4"]
POS = [i - 3.5 for i in range(8)]               # Physical position of x1..x8 (x1 = left)


def parse_frames(buf):
    # Extracts the complete frames of a text buffer
    # Returns (list of (type, [8 values]), rest of the buffer)
    out = []
    pos = 0
    for m in FRAME_RE.finditer(buf):
        vals = {int(i): int(v) for i, v in PAIR_RE.findall(m.group(2))}
        if sorted(vals) == list(range(1, 9)):
            out.append((m.group(1), [vals[i] for i in range(1, 9)]))
        pos = m.end()
    rest = buf[pos:]
    # Keeps only from the last '$' so the buffer does not grow without limit
    k = rest.rfind("$")
    rest = rest[k:] if k >= 0 else ""
    return out, rest


'''
###################################
Data sources
###################################
'''
class SerialSource:
    def __init__(self, port, q):
        import serial
        self.s = serial.Serial(port, BAUD, timeout=0.05)
        self.q, self.alive = q, True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        buf = ""
        while self.alive:
            try:
                d = self.s.read(512)
            except Exception as e:  # Cable removed, etc.
                if self.alive:
                    self.q.put(("err", str(e)))
                return
            if d:
                txt = d.decode("ascii", "ignore")
                self.q.put(("raw", txt))
                buf += txt
                frames, buf = parse_frames(buf)
                now = time.time()
                for k, v in frames:
                    self.q.put(("frame", k, v, now))

    def send(self, cmd):
        self.s.write(cmd.encode())
        self.q.put(("tx", cmd))

    def close(self):
        try:
            self.send(MODES["off"])
        except Exception:
            pass
        self.alive = False
        time.sleep(0.1)
        self.s.close()


class SimSource:
    """Imitates the module: a black line moving under the 8 sensors.
    Simulated convention: white ~3600, black ~400."""

    def __init__(self, q):
        self.q, self.alive = q, True
        self.analog = self.digital = False
        self.center_fn = None
        threading.Thread(target=self._run, daemon=True).start()

    def send(self, cmd):
        self.q.put(("tx", cmd))
        m = re.fullmatch(r"\$([01]),([01]),([01])#", cmd.strip())
        if m:
            self.analog, self.digital = m.group(2) == "1", m.group(3) == "1"

    def _run(self):
        t0 = time.time()
        while self.alive:
            t = time.time() - t0
            # center_fn (optional) sets the line position; None = no line
            c = self.center_fn() if self.center_fn else 4.2 * math.sin(t * 0.7)
            vals = []
            for p in POS:
                dark = 0.0 if c is None else math.exp(-((p - c) / 0.75) ** 2)
                vals.append(max(0, min(VMAX, int(3600 - 3200 * dark + random.gauss(0, 40)))))
            out = ""
            if self.digital:
                out += "$D," + ",".join(f"x{i+1}:{0 if v < 2000 else 1}" for i, v in enumerate(vals)) + "#"
            if self.analog:
                out += "$A," + ",".join(f"x{i+1}:{v}" for i, v in enumerate(vals)) + "#"
            if out:
                self.q.put(("raw", out))
                frames, _ = parse_frames(out)
                now = time.time()
                for k, v in frames:
                    self.q.put(("frame", k, v, now))
            time.sleep(0.02)

    def close(self):
        self.alive = False


'''
###################################
Interface
###################################
'''
class App:
    HIST = 300

    def __init__(self, root):
        self.root = root
        root.title("Yahboom 8-LP - line sensor study")
        self.q = queue.Queue()
        self.src = None
        self.analog, self.digital = [0] * 8, [1] * 8
        self.has_a = self.has_d = False
        self.vmin, self.vmax = [None] * 8, [None] * 8
        self.hist = [[] for _ in range(8)]
        self.stamps = []
        self.count = {"D": 0, "A": 0}
        self.rec = self.rec_file = None
        self.t0 = time.time()
        self.raw_pending = []
        self._build()
        self.refresh_ports()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(33, self.tick)

    # ---------- Layout
    def _build(self):
        r = self.root
        top = ttk.Frame(r, padding=6)
        top.pack(fill="x")
        ttk.Label(top, text="Port:").pack(side="left")
        self.port_var = tk.StringVar()
        self.port_cb = ttk.Combobox(top, textvariable=self.port_var, width=34, state="readonly")
        self.port_cb.pack(side="left", padx=4)
        ttk.Button(top, text="⟳", width=3, command=self.refresh_ports).pack(side="left")
        self.sim_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Simulator", variable=self.sim_var).pack(side="left", padx=8)
        self.conn_btn = ttk.Button(top, text="Connect", command=self.toggle_conn)
        self.conn_btn.pack(side="left")
        self.status = ttk.Label(top, text="Disconnected", foreground="#a00")
        self.status.pack(side="left", padx=12)

        ctl = ttk.Frame(r, padding=(6, 0))
        ctl.pack(fill="x")
        ttk.Label(ctl, text="Mode:").pack(side="left")
        self.mode_var = tk.StringVar(value="both")
        for txt, val in (("Digital", "digital"), ("Analog", "analog"), ("Both", "both")):
            ttk.Radiobutton(ctl, text=txt, value=val, variable=self.mode_var,
                            command=self.apply_mode).pack(side="left")
        ttk.Separator(ctl, orient="vertical").pack(side="left", fill="y", padx=8)
        ttk.Button(ctl, text="Stop sending", command=lambda: self.send(MODES["off"])).pack(side="left")
        ttk.Button(ctl, text="Enter calibration", command=self.calib).pack(side="left", padx=4)
        ttk.Button(ctl, text="Reset min/max", command=self.reset_minmax).pack(side="left")
        self.rec_btn = ttk.Button(ctl, text="● Record CSV", command=self.toggle_rec)
        self.rec_btn.pack(side="left", padx=4)
        # Real sensor: black line = HIGH analog value (digital 0), so leave it unchecked
        self.low_is_line = tk.BooleanVar(value=False)
        ttk.Checkbutton(ctl, text="Line = low analog", variable=self.low_is_line).pack(side="left", padx=8)

        body = ttk.Frame(r, padding=6)
        body.pack(fill="both", expand=True)
        W = 760
        ttk.Label(body, text="Channels  (bar = analog · circle = digital, black = line · marks = min/max)").pack(anchor="w")
        self.cv_bars = tk.Canvas(body, width=W, height=270, bg="white", highlightthickness=1, highlightbackground="#ccc")
        self.cv_bars.pack(fill="x")
        ttk.Label(body, text="Estimated line position  (▼ analog · ■ digital)").pack(anchor="w", pady=(6, 0))
        self.cv_pos = tk.Canvas(body, width=W, height=70, bg="white", highlightthickness=1, highlightbackground="#ccc")
        self.cv_pos.pack(fill="x")

        hrow = ttk.Frame(body)
        hrow.pack(fill="x", pady=(6, 0))
        ttk.Label(hrow, text="Analog history:").pack(side="left")
        self.show = []
        for i in range(8):
            v = tk.BooleanVar(value=True)
            tk.Checkbutton(hrow, text=f"x{i+1}", variable=v, fg=COLORS[i], selectcolor="white").pack(side="left")
            self.show.append(v)
        self.cv_hist = tk.Canvas(body, width=W, height=200, bg="white", highlightthickness=1, highlightbackground="#ccc")
        self.cv_hist.pack(fill="both", expand=True)

        con = ttk.LabelFrame(r, text="Serial console (raw bytes · >> sent)", padding=4)
        con.pack(fill="x", padx=6, pady=(0, 6))
        self.raw_var = tk.BooleanVar(value=True)
        row = ttk.Frame(con)
        row.pack(fill="x")
        ttk.Checkbutton(row, text="Show received", variable=self.raw_var).pack(side="left")
        self.cmd_entry = ttk.Entry(row, width=20)
        self.cmd_entry.insert(0, "$0,1,1#")
        self.cmd_entry.pack(side="right")
        self.cmd_entry.bind("<Return>", lambda e: self.send(self.cmd_entry.get()))
        ttk.Button(row, text="Send", command=lambda: self.send(self.cmd_entry.get())).pack(side="right", padx=4)
        self.console = tk.Text(con, height=6, font=("Consolas", 9), wrap="char")
        self.console.pack(fill="x")

    # ---------- Connection
    def refresh_ports(self):
        try:
            from serial.tools import list_ports
            ports = [f"{p.device} — {p.description}" for p in list_ports.comports()]
        except Exception:
            ports = []
        self.port_cb["values"] = ports or ["(no port found)"]
        self.port_cb.current(0)

    def toggle_conn(self):
        if self.src:
            self.disconnect()
            return
        try:
            if self.sim_var.get():
                self.src, name = SimSource(self.q), "Simulator"
            else:
                port = self.port_var.get().split(" ")[0]
                if not port.upper().startswith("COM") and not port.startswith("/dev"):
                    messagebox.showwarning("Port", "No port selected. Plug the USB-serial adapter and click ⟳.")
                    return
                self.src, name = SerialSource(port, self.q), port
        except Exception as e:
            messagebox.showerror("Error opening port", str(e))
            self.src = None
            return
        self.conn_btn.config(text="Disconnect")
        self.status.config(text=f"Connected: {name}", foreground="#070")
        self.t0 = time.time()
        self.apply_mode()

    def disconnect(self):
        if self.src:
            self.src.close()
        self.src = None
        self.conn_btn.config(text="Connect")
        self.status.config(text="Disconnected", foreground="#a00")
        if self.rec:
            self.toggle_rec()

    def send(self, cmd):
        if not self.src:
            return
        try:
            self.src.send(cmd.strip())
        except Exception as e:
            messagebox.showerror("Error sending", str(e))

    def apply_mode(self):
        self.has_a = self.has_d = False
        self.send(MODES[self.mode_var.get()])

    def calib(self):
        if messagebox.askyesno("Calibration",
                               "Sends $1,0,0# (enters the calibration mode).\n\n"
                               "Then: sensor on BLACK for 3 s -> press key1;\n"
                               "sensor on WHITE for 3 s -> press key1.\n"
                               "LED off = OK · slow blinking = failed.\n\n"
                               "During the calibration the module does not send data.\nContinue?"):
            self.send("$1,0,0#")

    def reset_minmax(self):
        self.vmin, self.vmax = [None] * 8, [None] * 8

    def toggle_rec(self):
        if self.rec:
            self.rec_file.close()
            self.rec = self.rec_file = None
            self.rec_btn.config(text="● Record CSV")
            return
        fn = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="reading_8lp.csv",
                                          filetypes=[("CSV", "*.csv")])
        if not fn:
            return
        self.rec_file = open(fn, "w", newline="")
        self.rec = csv.writer(self.rec_file)
        self.rec.writerow(["t_s", "type"] + [f"x{i}" for i in range(1, 9)])
        self.rec_btn.config(text="■ Stop recording")

    # ---------- Processing
    def tick(self):
        n = 0
        while n < 2000:
            try:
                msg = self.q.get_nowait()
            except queue.Empty:
                break
            n += 1
            kind = msg[0]
            if kind == "frame":
                _, k, v, ts = msg
                self.count[k] += 1
                self.stamps.append(ts)
                if self.rec:
                    self.rec.writerow([f"{ts - self.t0:.3f}", k] + v)
                if k == "A":
                    self.has_a, self.analog = True, v
                    for i, x in enumerate(v):
                        self.vmin[i] = x if self.vmin[i] is None else min(self.vmin[i], x)
                        self.vmax[i] = x if self.vmax[i] is None else max(self.vmax[i], x)
                        h = self.hist[i]
                        h.append(x)
                        if len(h) > self.HIST:
                            del h[0]
                else:
                    self.has_d, self.digital = True, v
            elif kind == "raw":
                if self.raw_var.get():
                    self.raw_pending.append(msg[1])
            elif kind == "tx":
                self.raw_pending.append(f"\n>> {msg[1]}\n")
            elif kind == "err":
                self.disconnect()
                messagebox.showerror("Serial port", msg[1])
        self._flush_console()
        self._draw()
        self.root.after(33, self.tick)

    def _flush_console(self):
        if not self.raw_pending:
            return
        txt = "".join(self.raw_pending).replace("#", "#\n").replace("\n\n", "\n")
        self.raw_pending.clear()
        self.console.insert("end", txt)
        lines = int(self.console.index("end-1c").split(".")[0])
        if lines > 300:
            self.console.delete("1.0", f"{lines - 300}.0")
        self.console.see("end")

    def line_pos_analog(self):
        if not self.has_a:
            return None
        ws = []
        for i, v in enumerate(self.analog):
            lo, hi = self.vmin[i], self.vmax[i]
            n = (v - lo) / (hi - lo) if hi is not None and hi - lo > 300 else v / VMAX
            d = 1 - n if self.low_is_line.get() else n
            ws.append(max(0.0, d - 0.25))
        s = sum(ws)
        return None if s < 0.15 else sum(w * p for w, p in zip(ws, POS)) / s

    def line_pos_digital(self):
        if not self.has_d:
            return None
        on = [POS[i] for i, x in enumerate(self.digital) if x == 0]
        return sum(on) / len(on) if on else None

    # ---------- Drawing
    def _draw(self):
        now = time.time()
        self.stamps = [t for t in self.stamps if now - t < 1.0]
        if self.src:
            self.status.config(text=f"{self.status.cget('text').split('  ·')[0]}  ·  {len(self.stamps)} frames/s"
                                    f"  ·  D={self.count['D']}  A={self.count['A']}")
        self._draw_bars()
        self._draw_pos()
        self._draw_hist()

    def _draw_bars(self):
        c = self.cv_bars
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        top, bot = 22, H - 60
        slot = W / 8
        for y in (0, 1024, 2048, 3072, 4096):
            yy = bot - (bot - top) * y / VMAX
            c.create_line(0, yy, W, yy, fill="#eee")
            c.create_text(3, yy, text=str(y), anchor="w", fill="#aaa", font=("Segoe UI", 7))
        for i in range(8):
            x0, x1 = i * slot + slot * 0.25, i * slot + slot * 0.75
            xm = (x0 + x1) / 2
            if self.has_a:
                v = self.analog[i]
                yv = bot - (bot - top) * v / VMAX
                c.create_rectangle(x0, yv, x1, bot, fill=COLORS[i], outline="")
                c.create_text(xm, yv - 9, text=str(v), font=("Segoe UI", 9, "bold"))
                for m in (self.vmin[i], self.vmax[i]):
                    if m is not None:
                        ym = bot - (bot - top) * m / VMAX
                        c.create_line(x0 - 6, ym, x1 + 6, ym, fill="#333", width=2)
                if self.vmin[i] is not None:
                    c.create_text(xm, bot + 12, text=f"{self.vmin[i]}–{self.vmax[i]}", fill="#666", font=("Segoe UI", 7))
            else:
                c.create_rectangle(x0, top, x1, bot, outline="#ddd", dash=(3, 3))
            r = 11
            yc = H - 24
            if self.has_d:
                on = self.digital[i] == 0
                c.create_oval(xm - r, yc - r, xm + r, yc + r, fill="#111" if on else "white", outline="#111", width=2)
                c.create_text(xm, yc, text=str(self.digital[i]), fill="white" if on else "#111", font=("Segoe UI", 8, "bold"))
            else:
                c.create_oval(xm - r, yc - r, xm + r, yc + r, outline="#ccc", dash=(2, 2))
            c.create_text(xm, 9, text=f"x{i+1}", fill=COLORS[i], font=("Segoe UI", 10, "bold"))
        if not self.has_a:
            c.create_text(W / 2, (top + bot) / 2, text="no analog data (Analog or Both mode)", fill="#999")

    def _draw_pos(self):
        c = self.cv_pos
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        mx = lambda p: W / 2 + p * (W / 8)
        c.create_line(10, H / 2, W - 10, H / 2, fill="#bbb", width=2)
        for i, p in enumerate(POS):
            c.create_line(mx(p), H / 2 - 6, mx(p), H / 2 + 6, fill=COLORS[i], width=2)
        c.create_line(mx(0), 4, mx(0), H - 4, fill="#ddd", dash=(4, 3))
        pa, pd = self.line_pos_analog(), self.line_pos_digital()
        if pa is not None:
            x = mx(pa)
            c.create_polygon(x - 9, 8, x + 9, 8, x, H / 2 - 4, fill="#d22")
        if pd is not None:
            x = mx(pd)
            c.create_rectangle(x - 7, H / 2 + 6, x + 7, H / 2 + 20, fill="#22d", outline="")
        fmt = lambda p: "—" if p is None else f"{p:+.2f}"
        c.create_text(W - 6, H - 10, anchor="e", font=("Segoe UI", 9),
                      text=f"analog {fmt(pa)}   digital {fmt(pd)}   (-3.5 = x1 · +3.5 = x8)")

    def _draw_hist(self):
        c = self.cv_hist
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        for y in (0, 2048, 4096):
            yy = H - 4 - (H - 8) * y / VMAX
            c.create_line(0, yy, W, yy, fill="#eee")
        for i in range(8):
            h = self.hist[i]
            if len(h) < 2 or not self.show[i].get():
                continue
            pts = []
            for j, v in enumerate(h):
                pts += [W * j / (self.HIST - 1), H - 4 - (H - 8) * v / VMAX]
            c.create_line(*pts, fill=COLORS[i], width=1.5)

    def on_close(self):
        self.disconnect()
        self.root.destroy()


if __name__ == '__main__':

    root = tk.Tk()
    root.geometry("800x860")
    app = App(root)

    # Test mode: --demo SECONDS [file.png] -> runs the simulator, saves a screenshot and exits
    if len(sys.argv) >= 3 and sys.argv[1] == "--demo":
        secs = float(sys.argv[2])
        shot = sys.argv[3] if len(sys.argv) > 3 else None
        app.sim_var.set(True)
        root.after(300, app.toggle_conn)

        def finish():
            if shot:
                from PIL import ImageGrab
                root.update()
                x, y = root.winfo_rootx(), root.winfo_rooty()
                ImageGrab.grab((x, y, x + root.winfo_width(), y + root.winfo_height())).save(shot)
            print(f"demo: D={app.count['D']} A={app.count['A']} pos_a={app.line_pos_analog()} pos_d={app.line_pos_digital()}")
            app.on_close()
        root.after(int(secs * 1000), finish)

    root.mainloop()
