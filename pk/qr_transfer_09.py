# -*- coding: utf-8 -*-
"""Передача истории и журнала с компьютера на телефон через QR-коды (УП.01-09, v0.2.2_dev).

Зависимости: только стандартная библиотека Python (tkinter, json, os, re).
Внешние пакеты (qrcode, Pillow) не требуются.

Использование из pk/karkas_09_form.py:
    from qr_transfer_09 import open_qr_transfer
    open_qr_transfer(root)  # или open_qr_transfer(root, history_lines, journal_lines)

Автономный запуск:
    python pk/qr_transfer_09.py
"""

import json
import os
import tkinter as tk
from tkinter import messagebox

INTERVAL_MS = 2000  # Смена QR-кода каждые 2 секунды
MAX_CHUNK_TEXT = 120  # Безопасный предел длины одной строки

# Спецификации QR-кода: ECC Level L, версии 1..14
# (total_cw, ec_per_block, g1_blocks, g1_data_cw, g2_blocks, g2_data_cw)
_QR_L_SPECS = {
    1:  (26,  7,  1,  19, 0,  0),
    2:  (44,  10, 1,  34, 0,  0),
    3:  (70,  15, 1,  55, 0,  0),
    4:  (100, 20, 1,  80, 0,  0),
    5:  (134, 26, 1, 108, 0,  0),
    6:  (172, 18, 2,  68, 0,  0),
    7:  (196, 20, 2,  78, 0,  0),
    8:  (242, 24, 2,  97, 0,  0),
    9:  (292, 30, 2, 116, 0,  0),
    10: (346, 18, 2,  68, 2, 69),
    11: (404, 20, 4,  81, 0,  0),
    12: (466, 24, 2,  92, 2, 93),
    13: (532, 26, 4, 107, 0,  0),
    14: (581, 30, 3, 115, 1, 116),
}

_ALIGNMENT_POS = {
    1:  [],
    2:  [6, 18],
    3:  [6, 22],
    4:  [6, 26],
    5:  [6, 30],
    6:  [6, 34],
    7:  [6, 22, 38],
    8:  [6, 24, 42],
    9:  [6, 26, 46],
    10: [6, 28, 50],
    11: [6, 30, 54],
    12: [6, 32, 58],
    13: [6, 34, 62],
    14: [6, 26, 46, 66],
}

_REMAINDER_BITS = {
    1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7,
    7: 0, 8: 0, 9: 0, 10: 0, 11: 0, 12: 0, 13: 0, 14: 3,
}

# Таблицы поля Галуа GF(256)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_gen_poly(degree):
    g = [1]
    for i in range(degree):
        ng = [0] * (len(g) + 1)
        root = _GF_EXP[i]
        for j, c in enumerate(g):
            ng[j] ^= c
            ng[j + 1] ^= _gf_mul(c, root)
        g = ng
    return g


def _rs_encode(data, ec_len):
    gen = _rs_gen_poly(ec_len)
    buf = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = buf[i]
        if coef != 0:
            for j in range(len(gen)):
                buf[i + j] ^= _gf_mul(gen[j], coef)
    return buf[len(data):]


def _bch_format_bits(ecc_bits, mask):
    data = (ecc_bits << 3) | mask
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    return ((data << 10) | rem) ^ 0x5412


def _bch_version_bits(version):
    rem = version << 12
    for i in range(5, -1, -1):
        if rem & (1 << (i + 12)):
            rem ^= 0x1F25 << i
    return (version << 12) | rem


def _choose_version(byte_len):
    for v in range(1, 15):
        _, _, g1b, g1d, g2b, g2d = _QR_L_SPECS[v]
        total_data_cw = g1b * g1d + g2b * g2d
        count_bits = 8 if v <= 9 else 16
        if 4 + count_bits + byte_len * 8 <= total_data_cw * 8:
            return v
    raise ValueError(f"Строка слишком длинная для QR-кода ({byte_len} байт)")


def _build_codewords(payload_bytes, version):
    _, ec_len, g1b, g1d, g2b, g2d = _QR_L_SPECS[version]
    total_data_cw = g1b * g1d + g2b * g2d
    count_bits = 8 if version <= 9 else 16

    bits = []

    def push(val, n):
        for i in range(n - 1, -1, -1):
            bits.append((val >> i) & 1)

    push(0b0100, 4)  # Byte mode (UTF-8)
    push(len(payload_bytes), count_bits)
    for b in payload_bytes:
        push(b, 8)

    max_bits = total_data_cw * 8
    push(0, min(4, max_bits - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)

    data_cw = []
    for i in range(0, len(bits), 8):
        byte = 0
        for b in bits[i:i + 8]:
            byte = (byte << 1) | b
        data_cw.append(byte)

    pad = (0xEC, 0x11)
    pi = 0
    while len(data_cw) < total_data_cw:
        data_cw.append(pad[pi % 2])
        pi += 1

    blocks, ec_blocks = [], []
    idx = 0
    for _ in range(g1b):
        blk = data_cw[idx:idx + g1d]
        idx += g1d
        blocks.append(blk)
        ec_blocks.append(_rs_encode(blk, ec_len))
    for _ in range(g2b):
        blk = data_cw[idx:idx + g2d]
        idx += g2d
        blocks.append(blk)
        ec_blocks.append(_rs_encode(blk, ec_len))

    interleaved = []
    max_len = max(len(b) for b in blocks)
    for i in range(max_len):
        for b in blocks:
            if i < len(b):
                interleaved.append(b[i])
    for i in range(ec_len):
        for eb in ec_blocks:
            interleaved.append(eb[i])

    out_bits = []
    for cw in interleaved:
        for i in range(7, -1, -1):
            out_bits.append((cw >> i) & 1)
    out_bits.extend([0] * _REMAINDER_BITS[version])
    return out_bits


def _mask_fn(mask, r, c):
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _penalty(mat):
    n = len(mat)
    score = 0
    for r in range(n):
        run = 1
        for c in range(1, n):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    for c in range(n):
        run = 1
        for r in range(1, n):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)
    for r in range(n - 1):
        for c in range(n - 1):
            v = mat[r][c]
            if v == mat[r][c + 1] == mat[r + 1][c] == mat[r + 1][c + 1]:
                score += 3
    p1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    p2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
    for r in range(n):
        row = mat[r]
        for c in range(n - 10):
            seg = row[c:c + 11]
            if seg == p1 or seg == p2:
                score += 40
    for c in range(n):
        for r in range(n - 10):
            seg = [mat[r + k][c] for k in range(11)]
            if seg == p1 or seg == p2:
                score += 40
    dark = sum(sum(row) for row in mat)
    pct = (dark * 100) / (n * n)
    prev5 = int(pct // 5) * 5
    score += min(abs(prev5 - 50) // 5, abs(prev5 + 5 - 50) // 5) * 10
    return score


def make_qr_matrix(text):
    """Возвращает (матрица 0/1, номер версии QR)."""
    payload = text.encode("utf-8")
    version = _choose_version(len(payload))
    size = 17 + 4 * version
    base = [[None] * size for _ in range(size)]
    func = [[False] * size for _ in range(size)]

    def set_mod(r, c, val):
        base[r][c] = 1 if val else 0
        func[r][c] = True

    def place_finder(top, left):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    if not (0 <= dr <= 6 and 0 <= dc <= 6):
                        set_mod(r, c, 0)
                    elif dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4):
                        set_mod(r, c, 1)
                    else:
                        set_mod(r, c, 0)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    centers = _ALIGNMENT_POS[version]
    for cy in centers:
        for cx in centers:
            if (cy < 9 and cx < 9) or (cy < 9 and cx >= size - 8) or (cy >= size - 8 and cx < 9):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0)
                    set_mod(cy + dr, cx + dc, 1 if val else 0)

    for i in range(8, size - 8):
        if not func[6][i]:
            set_mod(6, i, 1 if i % 2 == 0 else 0)
        if not func[i][6]:
            set_mod(i, 6, 1 if i % 2 == 0 else 0)

    set_mod(4 * version + 9, 8, 1)

    for i in range(9):
        if not func[8][i]:
            func[8][i] = True
        if not func[i][8]:
            func[i][8] = True
    for i in range(8):
        func[8][size - 1 - i] = True
    for i in range(7):
        func[size - 1 - i][8] = True

    if version >= 7:
        vbits = _bch_version_bits(version)
        for i in range(18):
            bit = (vbits >> i) & 1
            a, b = i // 3, i % 3
            set_mod(size - 11 + b, a, bit)
            set_mod(a, size - 11 + b, bit)

    data_bits = _build_codewords(payload, version)
    bi = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not func[r][c]:
                    base[r][c] = data_bits[bi] if bi < len(data_bits) else 0
                    bi += 1
        upward = not upward
        col -= 2

    best_mat, best_score = None, None
    for mask in range(8):
        mat = [row[:] for row in base]
        for r in range(size):
            for c in range(size):
                if not func[r][c] and _mask_fn(mask, r, c):
                    mat[r][c] ^= 1
        fbits = _bch_format_bits(0b01, mask)
        for i in range(6):
            mat[8][i] = (fbits >> (14 - i)) & 1
        mat[8][7] = (fbits >> 8) & 1
        mat[8][8] = (fbits >> 7) & 1
        mat[7][8] = (fbits >> 6) & 1
        for i in range(6):
            mat[5 - i][8] = (fbits >> (5 - i)) & 1
        for i in range(7):
            mat[size - 1 - i][8] = (fbits >> (14 - i)) & 1
        for i in range(8):
            mat[8][size - 8 + i] = (fbits >> (7 - i)) & 1
        sc = _penalty(mat)
        if best_score is None or sc < best_score:
            best_score = sc
            best_mat = mat

    return best_mat, version


def _read_lines(path):
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            with open(path, "r", encoding=enc) as f:
                return [line.strip() for line in f if line.strip()]
        except UnicodeDecodeError:
            continue
        except OSError:
            return []
    return []


def _find_data_file(preferred_names, keywords):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    parent_dir = os.path.dirname(script_dir)
    search_dirs = [script_dir, os.getcwd(), parent_dir]

    for d in search_dirs:
        for name in preferred_names:
            candidate = os.path.join(d, name)
            if os.path.isfile(candidate):
                return candidate

    for d in search_dirs:
        try:
            entries = sorted(os.listdir(d))
        except OSError:
            continue
        for entry in entries:
            low = entry.lower()
            if low.endswith(".txt") and any(kw in low for kw in keywords):
                candidate = os.path.join(d, entry)
                if os.path.isfile(candidate):
                    return candidate
    return None


def load_records():
    """Читает записи истории и строки журнала из файлов рядом с программой."""
    hist_path = _find_data_file(
        ["history_09.txt", "history.txt", "istoriya.txt"],
        ("history", "istoriya", "истори"),
    )
    jour_path = _find_data_file(
        ["journal_09.txt", "journal.txt", "zhurnal.txt"],
        ("journal", "zhurnal", "журнал"),
    )
    history = _read_lines(hist_path) if hist_path else []
    journal = _read_lines(jour_path) if jour_path else []
    return history, journal


def build_qr_frames(history_lines, journal_lines):
    """Формирует последовательность кадров: Начало -> Кусок 1..N -> Конец."""
    chunks = []
    for line in history_lines:
        text = str(line).strip()
        if text:
            chunks.append(("history", text[:MAX_CHUNK_TEXT]))
    for line in journal_lines:
        text = str(line).strip()
        if text:
            chunks.append(("journal", text[:MAX_CHUNK_TEXT]))

    if not chunks:
        return []

    total = len(chunks)
    frames = []

    start_payload = json.dumps({"t": "start", "n": total}, ensure_ascii=False, separators=(",", ":"))
    frames.append({
        "label": f"Начало (всего кусков: {total})",
        "payload": start_payload,
        "detail": "Начало передачи",
    })

    for idx, (kind, value) in enumerate(chunks, start=1):
        payload = json.dumps(
            {"t": "chunk", "i": idx, "n": total, "k": kind, "v": value},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        kind_ru = "история" if kind == "history" else "журнал"
        frames.append({
            "label": f"Кусок {idx} из {total}",
            "payload": payload,
            "detail": f"[{kind_ru}] {value}",
        })

    end_payload = json.dumps({"t": "end", "n": total}, ensure_ascii=False, separators=(",", ":"))
    frames.append({
        "label": "Конец",
        "payload": end_payload,
        "detail": "После конца показ начнётся снова",
    })
    return frames


def open_qr_transfer(parent=None, history_lines=None, journal_lines=None):
    """Открывает окно с поочерёдным показом QR-кодов (смена каждые 2 секунды)."""
    if history_lines is None and journal_lines is None:
        history_lines, journal_lines = load_records()
    else:
        history_lines = history_lines or []
        journal_lines = journal_lines or []

    frames = build_qr_frames(history_lines, journal_lines)
    if not frames:
        messagebox.showinfo(
            "Передача на телефон",
            "Нет записей истории и журнала.\nСначала выполните расчёт на компьютере.",
            parent=parent,
        )
        return None

    owns_root = parent is None
    win = tk.Tk() if owns_root else tk.Toplevel(parent)
    win.title("Передача на телефон — Мебель «Каркас»")
    win.configure(bg="#ffffff")
    win.resizable(False, False)

    canvas_px = 380
    quiet = 4

    title_lbl = tk.Label(
        win,
        text="Передача данных на телефон (QR-коды, каждые 2 сек.)",
        font=("Segoe UI", 11, "bold"),
        bg="#ffffff",
        fg="#222222",
        pady=8,
    )
    title_lbl.pack(padx=16, pady=(8, 0))

    canvas = tk.Canvas(
        win,
        width=canvas_px,
        height=canvas_px,
        bg="#ffffff",
        highlightthickness=1,
        highlightbackground="#cccccc",
    )
    canvas.pack(padx=20, pady=10)

    # Подпись куска прямо под QR-кодом
    label_var = tk.StringVar(value="")
    code_lbl = tk.Label(
        win,
        textvariable=label_var,
        font=("Segoe UI", 16, "bold"),
        bg="#ffffff",
        fg="#1b3a5c",
    )
    code_lbl.pack(pady=(2, 2))

    detail_var = tk.StringVar(value="")
    detail_lbl = tk.Label(
        win,
        textvariable=detail_var,
        font=("Segoe UI", 9),
        bg="#ffffff",
        fg="#555555",
        wraplength=390,
        justify="center",
    )
    detail_lbl.pack(padx=16, pady=(0, 8))

    btn_frame = tk.Frame(win, bg="#ffffff")
    btn_frame.pack(pady=(0, 14))

    state = {"idx": 0, "running": True, "after_id": None}

    def draw_qr(text):
        canvas.delete("all")
        mat, _ver = make_qr_matrix(text)
        n = len(mat)
        total_mods = n + 2 * quiet
        cell = max(2, canvas_px // total_mods)
        used_px = total_mods * cell
        offset = (canvas_px - used_px) // 2
        for r in range(n):
            y0 = offset + (r + quiet) * cell
            for c in range(n):
                if mat[r][c]:
                    x0 = offset + (c + quiet) * cell
                    canvas.create_rectangle(
                        x0, y0, x0 + cell, y0 + cell,
                        fill="#000000", outline="#000000",
                    )

    def show_current():
        frame = frames[state["idx"]]
        draw_qr(frame["payload"])
        label_var.set(frame["label"])
        detail_var.set(frame["detail"])

    def tick():
        if not state["running"]:
            return
        state["idx"] = (state["idx"] + 1) % len(frames)
        show_current()
        state["after_id"] = win.after(INTERVAL_MS, tick)

    def toggle_run():
        if state["running"]:
            state["running"] = False
            if state["after_id"] is not None:
                win.after_cancel(state["after_id"])
                state["after_id"] = None
            stop_btn.configure(text="Продолжить")
        else:
            state["running"] = True
            stop_btn.configure(text="Остановить")
            state["after_id"] = win.after(INTERVAL_MS, tick)

    def on_close():
        state["running"] = False
        if state["after_id"] is not None:
            win.after_cancel(state["after_id"])
            state["after_id"] = None
        win.destroy()

    stop_btn = tk.Button(
        btn_frame, text="Остановить", width=14, font=("Segoe UI", 10),
        command=toggle_run,
    )
    stop_btn.pack(side="left", padx=6)

    close_btn = tk.Button(
        btn_frame, text="Закрыть", width=14, font=("Segoe UI", 10),
        command=on_close,
    )
    close_btn.pack(side="left", padx=6)

    win.protocol("WM_DELETE_WINDOW", on_close)

    show_current()
    state["after_id"] = win.after(INTERVAL_MS, tick)

    if owns_root:
        win.mainloop()
    return win


if __name__ == "__main__":
    open_qr_transfer()
