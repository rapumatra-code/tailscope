"""Render dashboard screenshots (PNG) from the recorded fixture via PIL.
Used because no headless browser is available in the build environment;
the same data renders as dashboard.html in any browser."""
from PIL import Image, ImageDraw, ImageFont
from tailscope.cli import demo_report
r = demo_report(); m = r["metrics"]
BG, CARD, FG, MUT, GRN, RED = (11,18,32),(17,28,48),(226,232,240),(148,163,184),(34,197,94),(248,113,113)
def font(sz, bold=False):
    for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        try: return ImageFont.truetype(p, sz)
        except OSError: pass
    return ImageFont.load_default()
def canvas(title, sub):
    img = Image.new("RGB",(1280,800),BG); d = ImageDraw.Draw(img)
    d.text((48,36), title, font=font(38,True), fill=FG)
    d.text((48,88), sub, font=font(20), fill=MUT)
    return img,d
def card(d,x,y,w,h): d.rounded_rectangle([x,y,x+w,y+h],16,fill=CARD,outline=(30,41,59))
sub = f"Demo fixture captured {r['captured_at'][:10]} · Data by CoinGecko"
# 1 dashboard + chart
img,d = canvas(f"TailScope — {m['name']} ({m['symbol']})", sub)
card(d,48,140,1184,600)
d.text((80,168), f"{r['score']}/100", font=font(72,True), fill=GRN)
d.text((440,200), f"price ${m['price_usd']} · mcap ${m['market_cap_usd']/1e6:.0f}M · 24h {m['change_24h_pct']:+.1f}% · vs ATH {m['ath_change_pct']:.0f}%", font=font(24), fill=FG)
pts=[p for _,p in r["chart_prices"] if p]; lo,hi=min(pts),max(pts)
step=max(1,len(pts)//300); s=pts[::step]
coords=[(80+i/(len(s)-1)*1120, 690-(p-lo)/(hi-lo)*360) for i,p in enumerate(s)]
d.line(coords, fill=GRN, width=3)
d.text((80,706), "30d price (CoinGecko market_chart) · Data by CoinGecko", font=font(18), fill=MUT)
img.save("screenshots/1-dashboard.png")
# 2 factor decomposition
img,d = canvas("Score decomposition — every factor shows its inputs", sub)
y=150
for f in r["factors"]:
    card(d,48,y,1184,74)
    d.text((72,y+10), f"{f['name']} (w{f['weight']})", font=font(21,True), fill=FG)
    d.text((72,y+40), f["detail"][:105], font=font(17), fill=MUT)
    sc=f["score"] or 0
    d.rounded_rectangle([880,y+24,1150,y+48],8,fill=(30,41,59))
    if sc: d.rounded_rectangle([880,y+24,880+270*sc/100,y+48],8,fill=GRN)
    d.text((1162,y+22), str(f["score"] if f["score"] is not None else "—"), font=font(20,True), fill=FG)
    y+=88
img.save("screenshots/2-score-factors.png")
# 3 why moved + peers + flags
img,d = canvas("Why it moved · red flags · category peers", sub)
card(d,48,140,1184,220); y=162
for w in r["why_moved"]: d.text((72,y), "• "+w[:118], font=font(20), fill=FG); y+=34
for f in r["red_flags"]: d.text((72,y), "! "+f[:118], font=font(20), fill=RED); y+=34
card(d,48,384,1184,356); y=404
d.text((72,y), f"Peers: {m['peer_category']} (CoinGecko /coins/markets, stablecoins excluded)", font=font(21,True), fill=FG); y+=40
for p in r["peers"][:8]:
    d.text((72,y), f"{p['symbol']:8s} mcap ${p['market_cap']/1e6:,.0f}M   24h vol ${p['total_volume']/1e6:,.1f}M   24h {p['change_24h_pct']:+.1f}%", font=font(20), fill=FG); y+=34
img.save("screenshots/3-why-moved-peers.png")
print("screenshots done")
