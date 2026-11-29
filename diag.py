import re, requests
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
S = requests.Session(); S.headers.update({"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"})
for asin in ["B0F1DJCTFY", "B09QRCRYJF"]:
    print("=== ASIN", asin)
    try:
        r = S.get(f"https://www.amazon.com.br/dp/{asin}", timeout=20)
        imgs = re.findall(r'"hiRes":"(https://[^"]+)"', r.text)
        t = re.search(r'id="productTitle"[^>]*>(.*?)</span>', r.text, re.S)
        print("pagina", r.status_code, len(r.text), "captcha" in r.text.lower(), len(imgs), (t.group(1).strip()[:60] if t else None))
    except Exception as e: print("pagina erro", e)
    for nome, url in [
        ("widget", f"https://ws-na.amazon-adsystem.com/widgets/q?_encoding=UTF8&ASIN={asin}&Format=_SL500_&ID=AsinImage&MarketPlace=BR&ServiceVersion=20070822&WS=1"),
        ("P01", f"https://images-na.ssl-images-amazon.com/images/P/{asin}.01.LZZZZZZZ.jpg"),
        ("P01m", f"https://m.media-amazon.com/images/P/{asin}.01._SCLZZZZZZZ_.jpg"),
        ("P02", f"https://m.media-amazon.com/images/P/{asin}.02._SCLZZZZZZZ_.jpg"),
    ]:
        try:
            r = S.get(url, timeout=20)
            print(nome, r.status_code, r.headers.get("content-type"), len(r.content), r.url[:90])
        except Exception as e: print(nome, "erro", e)
