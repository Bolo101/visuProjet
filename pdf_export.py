"""Export PDF du planning (Gantt) avec reportlab. build_pdf(projets planifiés) -> BytesIO."""
from datetime import date, timedelta
from io import BytesIO

from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
          "novembre", "décembre"]
GREY, DARK = HexColor("#6b7280"), HexColor("#475569")


def lat(s):
    """Polices PDF standard : on retire ce qui n'est pas dans le jeu Latin (emojis...)."""
    return (s or "").replace("\n", " ").encode("cp1252", "ignore").decode("cp1252")


def fit(txt, font, size, width):
    if stringWidth(txt, font, size) <= width:
        return txt
    while txt and stringWidth(txt + "...", font, size) > width:
        txt = txt[:-1]
    return txt + "..."


def build_pdf(data):
    allt = [t for p in data for t in p["tasks"]]
    pw, ph = landscape(A4)
    M, LW, RH, HH = 28, 210, 18, 34
    X0, W = M + LW, pw - 2 * M - LW
    t0 = min([date.fromisoformat(p["start"]) for p in data] + [date.fromisoformat(t["start"]) for t in allt])
    t0 -= timedelta(days=t0.weekday())
    t1 = max([date.fromisoformat(t["end"]) for t in allt] + [t0 + timedelta(days=27)])
    N = (t1 - t0).days + 2
    dw = W / N
    px = lambda s: X0 + (date.fromisoformat(s) - t0).days * dw

    # lignes : projet, blocs, puis notes du projet
    items = []
    for p in data:
        items.append(("p", p))
        items += [("t", p, t) for t in p["tasks"]]
        for t in p["tasks"]:
            if t.get("note"):
                for l in simpleSplit(lat(f"Note - {t['name']} : {t['note']}"), "Helvetica", 7.5, pw - 2 * M - 16):
                    items.append(("n", l))
    top = ph - M - 24
    rows_top = top - HH
    pages, cur, y = [], [], rows_top
    for it in items:
        h = 10 if it[0] == "n" else RH
        if cur and y - h < M + 16:
            pages.append(cur)
            cur, y = [], rows_top
        cur.append((it, y - h, h))
        y -= h
    pages.append(cur)

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=(pw, ph))
    c.setTitle("Planning de projets")
    title = ", ".join(p["name"] for p in data) if len(data) <= 3 else "Planning de projets"
    today = date.today().strftime("%d/%m/%Y")

    for n, page in enumerate(pages, 1):
        c.setFillColor(black)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(M, ph - M - 4, fit(lat(title), "Helvetica-Bold", 14, pw - 2 * M - 160))
        c.setFillColor(GREY)
        c.setFont("Helvetica", 8)
        c.drawRightString(pw - M, ph - M - 4, f"Exporté le {today}  -  page {n}/{len(pages)}")
        ybot = page[-1][1]

        c.setFillColor(HexColor("#f1f5f9"))  # week-ends
        for i in range(N):
            if (t0 + timedelta(days=i)).weekday() > 4 and dw >= 1:
                c.rect(X0 + i * dw, ybot, dw, rows_top - ybot, stroke=0, fill=1)
        c.setStrokeColor(HexColor("#d1d5db"))  # échelle de temps
        c.setLineWidth(.5)
        c.line(M, rows_top, pw - M, rows_top)
        c.line(X0, ybot, X0, top)
        for i in range(N):
            d_, x = t0 + timedelta(days=i), X0 + i * dw
            if d_.day == 1 or i == 0:
                c.setFillColor(black)
                c.setFont("Helvetica-Bold", 8)
                c.drawString(x + 2, top - 10, f"{MONTHS[d_.month - 1]} {d_.year}")
                c.line(x, rows_top, x, top)
            if d_.weekday() == 0 and dw * 7 >= 14:
                c.setFillColor(GREY)
                c.setFont("Helvetica", 6.5)
                c.drawString(x + 1, top - 26, str(d_.day))

        pos = {}
        for it, y, h in page:
            ym = y + h / 2
            if it[0] == "p":
                p, ts = it[1], it[1]["tasks"]
                wt = sum(max(t["duration"], 1) for t in ts)
                pp = round(sum(max(t["duration"], 1) * t["progress"] for t in ts) / wt) if wt else 0
                c.setFillColor(HexColor(p["color"]))
                c.setFillAlpha(.16)
                c.rect(M, y, pw - 2 * M, h, stroke=0, fill=1)
                c.setFillAlpha(1)
                c.rect(M, y, 4, h, stroke=0, fill=1)
                c.setFillColor(black)
                c.setFont("Helvetica-Bold", 9)
                c.drawString(M + 10, ym - 3, fit(lat(p["name"]), "Helvetica-Bold", 9, LW - 60))
                c.setFillColor(GREY)
                c.setFont("Helvetica", 7)
                c.drawRightString(X0 - 4, ym - 2.5, f"{pp} %")
            elif it[0] == "t":
                p, t = it[1], it[2]
                col, done = HexColor(p["color"]), t["done"]
                c.setStrokeColor(HexColor("#9ca3af"))  # case à cocher
                c.setLineWidth(.6)
                c.setFillColor(white)
                c.rect(M + 6, ym - 4, 8, 8, stroke=1, fill=1)
                if done:
                    c.setStrokeColor(black)
                    c.setLineWidth(1.2)
                    c.line(M + 7.5, ym, M + 9.5, ym - 2.5)
                    c.line(M + 9.5, ym - 2.5, M + 13, ym + 3)
                c.setFillColor(HexColor("#9ca3af") if done else black)
                c.setFont("Helvetica", 8)
                c.drawString(M + 20, ym - 2.8, fit(lat(t["name"]), "Helvetica", 8, LW - 95))
                c.setFillColor(GREY)
                c.setFont("Helvetica", 7)
                c.drawRightString(X0 - 4, ym - 2.5, f"{t['progress']} % - {t['duration']} j")
                x = px(t["start"])
                txt = lat(t["name"]) + (f" - {t['progress']} %" if 0 < t["progress"] < 100 else "")
                c.setFillColor(col)
                c.setFillAlpha(.55 if done else 1)
                if t["duration"] == 0:  # jalon
                    cx = x + dw / 2
                    xl, xr = cx - 6, cx + 6
                    q = c.beginPath()
                    q.moveTo(cx, ym + 6); q.lineTo(xr, ym); q.lineTo(cx, ym - 6); q.lineTo(xl, ym); q.close()
                    c.drawPath(q, stroke=0, fill=1)
                    c.setFillAlpha(1)
                    c.setFillColor(black)
                    c.setFont("Helvetica", 7)
                    c.drawString(xr + 3, ym - 2.5, txt)
                else:
                    w = px(t["end"]) - x + dw
                    xl, xr = x, x + w
                    c.roundRect(x, y + 3, w, h - 6, 2, stroke=0, fill=1)
                    c.setFillColor(black)
                    c.setFillAlpha(.25)
                    c.rect(x, y + 3, w * t["progress"] / 100, h - 6, stroke=0, fill=1)
                    c.setFillAlpha(1)
                    c.setFont("Helvetica-Bold", 7)
                    sw = stringWidth(txt, "Helvetica-Bold", 7)
                    if sw + 6 <= w:
                        c.setFillColor(white)
                        c.drawString(x + 3, ym - 2.5, txt)
                    else:
                        c.setFillColor(black)
                        if xr + 3 + sw <= pw - M:
                            c.drawString(xr + 3, ym - 2.5, txt)
                        else:
                            c.drawRightString(xl - 3, ym - 2.5, txt)
                c.setFillAlpha(1)
                pos[t["id"]] = (xr, xl, ym)
            else:
                c.setFillColor(HexColor("#4b5563"))
                c.setFont("Helvetica", 7.5)
                c.drawString(M + 10, y + 2.5, it[1])

        c.setStrokeColor(DARK)  # flèches de dépendance (si les deux blocs sont sur la page)
        c.setFillColor(DARK)
        c.setLineWidth(.6)
        for it, y, h in page:
            if it[0] != "t":
                continue
            t = it[2]
            for dep in t["deps"]:
                if dep in pos and t["id"] in pos:
                    x1, _, y1 = pos[dep]
                    _, x2, y2 = pos[t["id"]]
                    m = x1 + 4
                    ym2 = y1 + (RH / 2 if y2 > y1 else -RH / 2)
                    pts = [(x1, y1), (m, y1), (m, y2), (x2, y2)] if x2 >= m + 2 else \
                        [(x1, y1), (m, y1), (m, ym2), (x2 - 4, ym2), (x2 - 4, y2), (x2, y2)]
                    q = c.beginPath()
                    q.moveTo(*pts[0])
                    for pt in pts[1:]:
                        q.lineTo(*pt)
                    c.drawPath(q, stroke=1, fill=0)
                    a = c.beginPath()
                    a.moveTo(x2, y2); a.lineTo(x2 - 3, y2 + 2); a.lineTo(x2 - 3, y2 - 2); a.close()
                    c.drawPath(a, stroke=0, fill=1)
        c.showPage()
    c.save()
    buf.seek(0)
    return buf
