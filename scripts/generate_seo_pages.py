#!/usr/bin/env python3
"""
Gera páginas estáticas públicas de SEO (imóveis + serviços) e sitemap.xml
a partir do banco Supabase de Diego Papi Imóveis e Avaliações.
Zero dependências externas (apenas stdlib do Python 3).
"""

from __future__ import annotations

import datetime
import html
import json
import re
import shutil
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE_URL = "https://diegopapicorretor.com.br"
IMG_CDN = "https://imgs1.cdn-imobibrasil.com.br/imagens/imoveis/"
DEFAULT_OG_IMAGE = f"{SITE_URL}/assets/og_default.jpg"

CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' https: data: blob:; "
    "frame-src https://maps.google.com https://www.google.com; "
    "connect-src 'self' https://*.supabase.co; "
    "object-src 'none'; base-uri 'self'; form-action 'self';"
)


def read_supabase_config() -> tuple[str, str]:
    cfg_text = (ROOT / "supabase-config.js").read_text(encoding="utf-8")
    m_url = re.search(r'url\s*:\s*["\']([^"\']+)["\']', cfg_text)
    m_key = re.search(r'anonKey\s*:\s*["\']([^"\']+)["\']', cfg_text)
    if not m_url or not m_key:
        raise RuntimeError("Não foi possível ler url/anonKey em supabase-config.js")
    return m_url.group(1).rstrip("/"), m_key.group(1).strip()


def sb_get(base_url: str, anon_key: str, path: str) -> list[dict]:
    req = urllib.request.Request(
        f"{base_url}{path}",
        headers={"apikey": anon_key, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", str(text or ""))
    ascii_txt = norm.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_txt).strip("-")
    return slug or "imovel"


def only_digits(val: str) -> str:
    return re.sub(r"\D", "", str(val or ""))


def resolve_img(url: str) -> str:
    u = str(url or "").strip()
    if not u:
        return ""
    if u.startswith(("http://", "https://", "/")):
        return u
    return IMG_CDN + u.lstrip("/")


def esc(val: object) -> str:
    return html.escape(str(val or ""), quote=True)


def iso_date(ts: str | None, fallback: str) -> str:
    if not ts:
        return fallback
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(ts))
    return m.group(1) if m else fallback


def property_slug(p: dict) -> str:
    fin = "locacao" if p.get("finalidade") == "locacao" else "venda"
    parts = [p.get("tipo", "imovel"), fin, p.get("bairro", ""), p.get("cidade", "")]
    base = slugify("-".join(x for x in parts if x))[:70].strip("-")
    ref_s = slugify(p.get("ref") or str(p.get("id")))
    return f"{base}-ref-{ref_s}"


def base_styles() -> str:
    return """
:root{
  --bg:#f7f4ec;--bg2:#eee8da;--card:#ffffff;--ink:#011f41;--muted:#42556b;
  --line:#dfd6c3;--brand:#011f41;--gold:#ebcd86;--acc:#997324;
}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Instrument Sans',system-ui,-apple-system,sans-serif;background:var(--bg);color:var(--ink);line-height:1.6}
a{color:inherit;text-decoration:none}
.top{background:var(--brand);color:#faf6ed;border-bottom:1px solid rgba(235,205,134,.22);position:sticky;top:0;z-index:20}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px}
.top__in{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:14px 0;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:12px}
.brand img{height:38px;width:auto}
.brand__txt{font-family:'Cinzel',serif;font-size:15px;letter-spacing:.08em;color:var(--gold)}
.nav{display:flex;gap:16px;flex-wrap:wrap;font-size:14px;align-items:center}
.nav a{opacity:.9}
.nav a:hover{color:var(--gold);opacity:1}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:11px 20px;border-radius:999px;font-weight:600;font-size:14.5px;border:1px solid transparent;cursor:pointer;transition:.18s}
.btn.gold{background:var(--gold);color:var(--brand)}
.btn.gold:hover{filter:brightness(1.06)}
.btn.brand{background:var(--brand);color:var(--gold)}
.btn.wa{background:#1f8f4c;color:#fff}
.btn.ghost{border-color:var(--line);color:var(--ink);background:var(--card)}
.crumbs{font-size:13px;color:var(--muted);padding:18px 0 6px;display:flex;gap:8px;flex-wrap:wrap}
.crumbs a:hover{text-decoration:underline}
.hero{background:linear-gradient(135deg,#011f41,#062f5f);color:#faf6ed;padding:42px 0}
.hero h1{font-family:'Cinzel',serif;font-size:clamp(26px,4vw,38px);line-height:1.2;margin-bottom:12px;color:#faf6ed}
.hero p{color:#c9d7e8;max-width:740px;font-size:16px}
.hero__cta{margin-top:22px;display:flex;gap:12px;flex-wrap:wrap}
.sec{padding:36px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;overflow:hidden;display:flex;flex-direction:column;transition:transform .18s,box-shadow .18s}
.card:hover{transform:translateY(-2px);box-shadow:0 12px 28px rgba(1,31,65,.08)}
.card__img{aspect-ratio:16/10;background:#e8e1d1;position:relative;overflow:hidden}
.card__img img{width:100%;height:100%;object-fit:cover;display:block}
.badge{position:absolute;top:10px;left:10px;background:rgba(1,31,65,.88);color:var(--gold);padding:4px 10px;border-radius:999px;font-size:12px;font-weight:600}
.ref{position:absolute;top:10px;right:10px;background:rgba(255,255,255,.92);color:var(--ink);padding:3px 9px;border-radius:999px;font-size:12px;font-weight:600}
.card__b{padding:16px;display:flex;flex-direction:column;gap:8px;flex:1}
.card__b h2{font-size:18px;line-height:1.3}
.loc{color:var(--muted);font-size:14px}
.pills{display:flex;flex-wrap:wrap;gap:6px;margin-top:4px}
.pills span{background:var(--bg2);color:var(--ink);padding:4px 10px;border-radius:999px;font-size:12.5px}
.price{margin-top:auto;padding-top:10px;border-top:1px solid var(--line);display:flex;justify-content:space-between;align-items:center}
.price b{font-size:18px;color:var(--brand)}
.price small{color:var(--acc);font-weight:600}
.prop-head{padding:20px 0 12px;display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}
.prop-head h1{font-family:'Cinzel',serif;font-size:clamp(24px,3.4vw,34px);line-height:1.2}
.prop-price{font-size:clamp(24px,3vw,32px);font-weight:700;color:var(--brand)}
.prop-layout{display:grid;grid-template-columns:1.45fr 1fr;gap:28px;align-items:start;padding-bottom:44px}
@media(max-width:860px){.prop-layout{grid-template-columns:1fr}}
.gal-main{width:100%;aspect-ratio:16/10;object-fit:cover;border-radius:16px;background:#062850;display:block}
.thumbs{display:flex;gap:8px;overflow-x:auto;padding:10px 0}
.thumbs button{border:2px solid transparent;border-radius:10px;padding:0;background:none;cursor:pointer;flex:0 0 auto;overflow:hidden}
.thumbs button.on{border-color:var(--acc)}
.thumbs img{width:84px;height:58px;object-fit:cover;display:block}
.box{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:22px;display:flex;flex-direction:column;gap:14px}
.desc{white-space:pre-line;color:#1f3247;font-size:15.5px}
.info-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px}
.foot{background:var(--brand);color:#c9d7e8;padding:28px 0;margin-top:40px;font-size:14px}
.foot__in{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;align-items:center}
.foot a{color:var(--gold)}
""".strip()


def header_html(wa_vendas: str) -> str:
    return f"""
<header class="top">
  <div class="wrap top__in">
    <a class="brand" href="/">
      <img src="/assets/logo_badge.png" alt="Diego Papi Imóveis">
      <span class="brand__txt">DIEGO PAPI IMÓVEIS</span>
    </a>
    <nav class="nav" aria-label="Navegação principal">
      <a href="/venda/">Venda</a>
      <a href="/locacao/">Locação</a>
      <a href="/avaliacoes/">Avaliações</a>
      <a href="/servicos/">Serviços</a>
      <a href="/anunciar/">Anunciar</a>
      <a href="/sobre/">Sobre</a>
      <a href="/contato/">Contato</a>
      <a class="btn gold" href="https://wa.me/{esc(wa_vendas)}" target="_blank" rel="noopener">WhatsApp</a>
    </nav>
  </div>
</header>""".strip()


def footer_html(settings: dict) -> str:
    creci = settings.get("creci", "CRECI MGF 60.807")
    addr1 = settings.get("address_line1", "Rua Doutor Pereira Cabral, 300 – Loja 3")
    addr2 = settings.get("address_line2", "Edifício Itália · Centro · Itajubá/MG")
    return f"""
<footer class="foot">
  <div class="wrap foot__in">
    <div>
      <strong style="color:#faf6ed">Diego Papi Imóveis e Avaliações</strong> · {esc(creci)}<br>
      {esc(addr1)} · {esc(addr2)}
    </div>
    <div style="display:flex;gap:14px;flex-wrap:wrap">
      <a href="/">Início</a>
      <a href="/venda/">Venda</a>
      <a href="/locacao/">Locação</a>
      <a href="/avaliacoes/">Avaliações</a>
      <a href="/contato/">Contato</a>
    </div>
  </div>
</footer>""".strip()


def page_shell(
    *,
    title: str,
    description: str,
    canonical: str,
    og_image: str,
    json_ld: dict | list,
    body_html: str,
    settings: dict,
    extra_script: str = "",
) -> str:
    wa_v = only_digits(settings.get("whatsapp_vendas", "5535998615398"))
    ld_txt = json.dumps(json_ld, ensure_ascii=False, indent=2)
    return f"""<!doctype html>
<html lang="pt-br">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta http-equiv="Content-Security-Policy" content="{esc(CSP)}">
<meta name="theme-color" content="#011f41">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:locale" content="pt_BR">
<meta property="og:site_name" content="Diego Papi Imóveis e Avaliações">
<meta property="og:image" content="{esc(og_image or DEFAULT_OG_IMAGE)}">
<meta property="og:image:alt" content="{esc(title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(og_image or DEFAULT_OG_IMAGE)}">
<link rel="shortcut icon" href="/favicon.ico">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="48x48" href="/favicon-48x48.png">
<link rel="icon" type="image/png" sizes="96x96" href="/favicon-96x96.png">
<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@500;600&family=Instrument+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
<script type="application/ld+json">
{ld_txt}
</script>
<style>
{base_styles()}
</style>
</head>
<body>
{header_html(wa_v)}
{body_html}
{footer_html(settings)}
{extra_script}
</body>
</html>
"""


def spec_pills(p: dict) -> list[str]:
    out: list[str] = []
    if p.get("dormitorios"):
        n = int(p["dormitorios"])
        out.append(f"{n} dormitório" + ("s" if n > 1 else ""))
    if p.get("suites"):
        n = int(p["suites"])
        out.append(f"{n} suíte" + ("s" if n > 1 else ""))
    if p.get("banheiros"):
        n = int(p["banheiros"])
        out.append(f"{n} banheiro" + ("s" if n > 1 else ""))
    if p.get("vagas"):
        n = int(p["vagas"])
        out.append(f"{n} vaga" + ("s" if n > 1 else ""))
    if p.get("area"):
        out.append(str(p["area"]).strip())
    return out


def property_card_html(p: dict, photos: list[str], slug: str) -> str:
    is_loc = p.get("finalidade") == "locacao"
    fin_lbl = "Locação" if is_loc else "Venda"
    img = photos[0] if photos else DEFAULT_OG_IMAGE
    pills = "".join(f"<span>{esc(x)}</span>" for x in spec_pills(p)[:4])
    return f"""
<a class="card" href="/imoveis/{esc(slug)}/">
  <div class="card__img">
    <img loading="lazy" decoding="async" src="{esc(img)}" alt="{esc(p.get('tipo','Imóvel'))} em {esc(p.get('bairro',''))}, {esc(p.get('cidade','Itajubá'))}">
    <span class="badge">{fin_lbl}</span>
    <span class="ref">#{esc(p.get('ref',''))}</span>
  </div>
  <div class="card__b">
    <h2>{esc(p.get('tipo','Imóvel'))} em {esc(p.get('bairro',''))}</h2>
    <p class="loc">{esc(p.get('bairro',''))}, {esc(p.get('cidade','Itajubá'))}</p>
    <div class="pills">{pills}</div>
    <div class="price"><b>{esc(p.get('valor','Consulte'))}</b><small>ver detalhes →</small></div>
  </div>
</a>""".strip()


def generate_property_page(p: dict, photos: list[str], slug: str, settings: dict) -> str:
    is_loc = p.get("finalidade") == "locacao"
    fin_lbl = "para Locação" if is_loc else "à Venda"
    fin_path = "/locacao/" if is_loc else "/venda/"
    fin_name = "Locação" if is_loc else "Venda"
    tipo = p.get("tipo", "Imóvel")
    bairro = p.get("bairro", "Centro")
    cidade = p.get("cidade", "Itajubá")
    ref = p.get("ref", str(p.get("id", "")))
    valor = p.get("valor", "Consulte")
    desc_raw = str(p.get("descricao") or "").strip()

    title = f"{tipo} {fin_lbl} em {bairro}, {cidade} (Ref #{ref}) — Diego Papi Imóveis"
    specs = spec_pills(p)
    spec_str = " · ".join(specs)
    meta_desc = f"{tipo} {fin_lbl.lower()} em {bairro}, {cidade}. Valor: {valor}."
    if spec_str:
        meta_desc += f" {spec_str}."
    if desc_raw:
        meta_desc += " " + re.sub(r"\s+", " ", desc_raw)[:140]
    meta_desc = meta_desc[:160].strip()

    canonical = f"{SITE_URL}/imoveis/{slug}/"
    og_img = photos[0] if photos else DEFAULT_OG_IMAGE
    wa_num = only_digits(
        settings.get("whatsapp_aluguel" if is_loc else "whatsapp_vendas", "5535998615398")
    )
    wa_msg = urllib.parse.quote(
        f"Olá! Vi no site o imóvel {tipo} (Ref: #{ref}) em {bairro}, {cidade} ({valor}) e gostaria de mais informações."
    )

    thumbs_html = ""
    if len(photos) > 1:
        btns = "".join(
            f'<button type="button" class="{"on" if idx == 0 else ""}" data-src="{esc(u)}">'
            f'<img loading="lazy" src="{esc(u)}" alt="{esc(tipo)} foto {idx + 1}"></button>'
            for idx, u in enumerate(photos)
        )
        thumbs_html = f'<div class="thumbs" id="thumbs">{btns}</div>'

    carac = p.get("caracteristicas") or []
    carac_html = (
        '<div class="pills">' + "".join(f"<span>✓ {esc(c)}</span>" for c in carac) + "</div>"
        if carac
        else ""
    )

    body = f"""
<main class="wrap">
  <nav class="crumbs" aria-label="Breadcrumb">
    <a href="/">Início</a> <span>›</span>
    <a href="{fin_path}">{fin_name}</a> <span>›</span>
    <span>{esc(tipo)} em {esc(bairro)} (#{esc(ref)})</span>
  </nav>

  <div class="prop-head">
    <div>
      <p style="color:var(--acc);font-weight:600;font-size:13.5px;text-transform:uppercase;letter-spacing:.08em">{esc(fin_name)} · Ref #{esc(ref)}</p>
      <h1>{esc(tipo)} {esc(fin_lbl)} em {esc(bairro)}, {esc(cidade)}</h1>
    </div>
    <div class="prop-price">{esc(valor)}{' <small style="font-size:14px;font-weight:500;color:var(--muted)">/ mês</small>' if is_loc else ''}</div>
  </div>

  <div class="prop-layout">
    <div>
      <img id="mainImg" class="gal-main" src="{esc(og_img)}" alt="{esc(tipo)} em {esc(bairro)}, {esc(cidade)}">
      {thumbs_html}
      <div class="box" style="margin-top:16px">
        <h2 style="font-size:20px">Descrição do imóvel</h2>
        <div class="pills">{"".join(f"<span>{esc(x)}</span>" for x in specs)}</div>
        <p class="desc">{esc(desc_raw or f"{tipo} {fin_lbl.lower()} localizado em {bairro}, {cidade}. Entre em contato com Diego Papi Imóveis para mais detalhes e agendamento de visita.")}</p>
        {carac_html}
      </div>
    </div>

    <aside class="box">
      <h2 style="font-size:20px">Interessado neste imóvel?</h2>
      <p style="color:var(--muted);font-size:14.5px">Atendimento direto com a equipe Diego Papi Imóveis e Avaliações ({esc(settings.get('creci','CRECI MGF 60.807'))}).</p>
      <a class="btn wa" href="https://wa.me/{esc(wa_num)}?text={wa_msg}" target="_blank" rel="noopener">Falar no WhatsApp sobre Ref #{esc(ref)}</a>
      <a class="btn brand" href="/#busca">Explorar catálogo completo</a>
      <a class="btn ghost" href="{fin_path}">Ver mais imóveis para {fin_name.lower()}</a>
      <hr style="border:none;border-top:1px solid var(--line);margin:4px 0">
      <p style="font-size:13.5px;color:var(--muted)">
        <b>Endereço do escritório:</b><br>
        {esc(settings.get('address_line1','Rua Doutor Pereira Cabral, 300 – Loja 3'))}<br>
        {esc(settings.get('address_line2','Edifício Itália · Centro · Itajubá/MG'))}<br>
        <b>Horário:</b> {esc(settings.get('hours','Segunda a Sexta, das 8:30 às 17:30'))}
      </p>
    </aside>
  </div>
</main>"""

    offer: dict = {
        "@type": "Offer",
        "url": canonical,
        "priceCurrency": "BRL",
        "availability": "https://schema.org/InStock",
    }
    if p.get("valor_num") and int(p["valor_num"]) > 0:
        offer["price"] = int(p["valor_num"])

    json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "RealEstateListing",
            "name": f"{tipo} {fin_lbl} em {bairro}, {cidade}",
            "description": meta_desc,
            "url": canonical,
            "image": photos[:5] if photos else [DEFAULT_OG_IMAGE],
            "offers": offer,
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Início", "item": f"{SITE_URL}/"},
                {"@type": "ListItem", "position": 2, "name": fin_name, "item": f"{SITE_URL}{fin_path}"},
                {"@type": "ListItem", "position": 3, "name": f"{tipo} em {bairro} (#{ref})", "item": canonical},
            ],
        },
    ]

    extra_script = ""
    if len(photos) > 1:
        extra_script = """<script>
const m=document.getElementById('mainImg'),t=document.getElementById('thumbs');
if(m&&t){t.querySelectorAll('button').forEach(b=>b.onclick=()=>{m.src=b.dataset.src;t.querySelectorAll('button').forEach(x=>x.classList.remove('on'));b.classList.add('on')})}
</script>"""

    return page_shell(
        title=title,
        description=meta_desc,
        canonical=canonical,
        og_image=og_img,
        json_ld=json_ld,
        body_html=body,
        settings=settings,
        extra_script=extra_script,
    )


def generate_service_pages(
    props: list[dict], photos_by_prop: dict[int, list[str]], slugs_by_id: dict[int, str], settings: dict
) -> list[tuple[str, str]]:
    wa_v = only_digits(settings.get("whatsapp_vendas", "5535998615398"))
    wa_a = only_digits(settings.get("whatsapp_aluguel", "5535999700470"))
    phone_v = settings.get("phone_vendas", "(35) 99861-5398")
    phone_a = settings.get("phone_aluguel", "(35) 99970-0470")
    email = settings.get("email", "integra.imoveisitajuba@gmail.com")
    creci = settings.get("creci", "CRECI MGF 60.807")

    vendas = [p for p in props if p.get("finalidade") != "locacao"]
    locacoes = [p for p in props if p.get("finalidade") == "locacao"]

    def make_listing_body(h1: str, intro: str, items: list[dict], fin_crumb: str) -> str:
        cards = "\n".join(
            property_card_html(p, photos_by_prop.get(p["id"], []), slugs_by_id[p["id"]])
            for p in items
        )
        return f"""
<section class="hero">
  <div class="wrap">
    <h1>{esc(h1)}</h1>
    <p>{esc(intro)}</p>
    <div class="hero__cta">
      <a class="btn gold" href="/#busca">Abrir busca avançada com filtros</a>
      <a class="btn wa" href="https://wa.me/{esc(wa_a if fin_crumb == 'Locação' else wa_v)}" target="_blank" rel="noopener">Falar no WhatsApp</a>
    </div>
  </div>
</section>
<main class="wrap sec">
  <p style="color:var(--muted);margin-bottom:18px">Mostrando <b>{len(items)}</b> imóveis disponíveis em Itajubá e região.</p>
  <div class="grid">{cards}</div>
</main>"""

    agent_ld = {
        "@context": "https://schema.org",
        "@type": "RealEstateAgent",
        "name": "Diego Papi Imóveis e Avaliações",
        "url": f"{SITE_URL}/",
        "logo": {
            "@type": "ImageObject",
            "url": f"{SITE_URL}/assets/logo_schema.png",
            "width": 512,
            "height": 512,
        },
        "image": DEFAULT_OG_IMAGE,
        "telephone": "+55-35-99861-5398",
        "email": email,
        "areaServed": "Itajubá e região, MG",
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "Rua Doutor Pereira Cabral, 300 - Loja 3, Edifício Itália, Centro",
            "addressLocality": "Itajubá",
            "addressRegion": "MG",
            "postalCode": "37500-013",
            "addressCountry": "BR",
        },
    }

    pages: list[tuple[str, str]] = [
        (
            "venda",
            page_shell(
                title="Imóveis à Venda em Itajubá e Região — Diego Papi Imóveis",
                description="Casas, apartamentos, coberturas, terrenos, sítios e imóveis comerciais à venda em Itajubá/MG e região com atendimento transparente.",
                canonical=f"{SITE_URL}/venda/",
                og_image=DEFAULT_OG_IMAGE,
                json_ld=agent_ld,
                body_html=make_listing_body(
                    "Imóveis à Venda em Itajubá e Região",
                    "Casas, apartamentos, coberturas, terrenos, lotes e imóveis comerciais selecionados em Itajubá e Sul de Minas.",
                    vendas,
                    "Venda",
                ),
                settings=settings,
            ),
        ),
        (
            "locacao",
            page_shell(
                title="Imóveis para Alugar em Itajubá e Região — Diego Papi Imóveis",
                description="Casas, apartamentos e pontos comerciais para locação em Itajubá/MG (Centro, BPS, Morro Chic, Boa Vista e mais).",
                canonical=f"{SITE_URL}/locacao/",
                og_image=DEFAULT_OG_IMAGE,
                json_ld=agent_ld,
                body_html=make_listing_body(
                    "Imóveis para Locação em Itajubá e Região",
                    "Apartamentos próximos à UNIFEI, casas residenciais e salas comerciais para alugar com acompanhamento completo.",
                    locacoes,
                    "Locação",
                ),
                settings=settings,
            ),
        ),
        (
            "avaliacoes",
            page_shell(
                title="Avaliação de Imóveis em Itajubá/MG — Diego Papi Imóveis e Avaliações",
                description=f"Avaliação imobiliária técnica e parecer mercadológico em Itajubá e região ({creci}). Venda, inventário, partilha e locação.",
                canonical=f"{SITE_URL}/avaliacoes/",
                og_image=DEFAULT_OG_IMAGE,
                json_ld={
                    "@context": "https://schema.org",
                    "@type": "Service",
                    "name": "Avaliação de Imóveis em Itajubá e Região",
                    "provider": agent_ld,
                    "areaServed": "Itajubá e região, MG",
                },
                body_html=f"""
<section class="hero">
  <div class="wrap">
    <h1>Avaliações Imobiliárias em Itajubá e Região</h1>
    <p>Análise técnica de valor de mercado com conhecimento profundo de cada bairro de Itajubá ({esc(creci)}).</p>
    <div class="hero__cta">
      <a class="btn wa" href="https://wa.me/{esc(wa_v)}?text={urllib.parse.quote('Olá! Gostaria de solicitar uma avaliação de imóvel em Itajubá.')}" target="_blank" rel="noopener">Solicitar avaliação no WhatsApp</a>
      <a class="btn gold" href="/#servicos">Ver todos os serviços</a>
    </div>
  </div>
</section>
<main class="wrap sec">
  <div class="info-grid">
    <div class="box"><h2>Avaliação para Venda e Locação</h2><p>Precificação realista baseada em imóveis comparáveis da região para vender ou alugar com agilidade e segurança.</p></div>
    <div class="box"><h2>Parecer Mercadológico</h2><p>Levantamento detalhado de localização, padrão construtivo, estado de conservação e liquidez do bairro.</p></div>
    <div class="box"><h2>Atendimento Personalizado</h2><p>Visita técnica presencial em Itajubá e cidades vizinhas com transparência em todas as etapas.</p></div>
  </div>
</main>""",
                settings=settings,
            ),
        ),
        (
            "servicos",
            page_shell(
                title="Serviços Imobiliários e Financiamento em Itajubá — Diego Papi Imóveis",
                description="Venda, locação, administração de aluguéis, avaliações imobiliárias e orientação em financiamento habitacional em Itajubá/MG.",
                canonical=f"{SITE_URL}/servicos/",
                og_image=DEFAULT_OG_IMAGE,
                json_ld=agent_ld,
                body_html=f"""
<section class="hero">
  <div class="wrap">
    <h1>Serviços Imobiliários Completos em Itajubá</h1>
    <p>Da busca pelo imóvel ideal até a escritura ou administração de aluguéis, com atendimento próximo e transparente.</p>
    <div class="hero__cta">
      <a class="btn wa" href="https://wa.me/{esc(wa_v)}" target="_blank" rel="noopener">Falar com um corretor</a>
      <a class="btn gold" href="/venda/">Ver imóveis à venda</a>
    </div>
  </div>
</section>
<main class="wrap sec">
  <div class="info-grid">
    <div class="box"><h2>Compra e Venda</h2><p>Assessoria completa em negociação, documentação, certidões e acompanhamento até o registro em cartório.</p><a class="btn ghost" href="/venda/">Ver imóveis à venda</a></div>
    <div class="box"><h2>Locação e Administração</h2><p>Gestão de contratos, vistorias detalhadas, repasses pontuais e suporte a proprietários e inquilinos.</p><a class="btn ghost" href="/locacao/">Ver imóveis para locação</a></div>
    <div class="box"><h2>Avaliações Imobiliárias</h2><p>Estudo técnico de mercado para precificação justa em Itajubá e região.</p><a class="btn ghost" href="/avaliacoes/">Saiba mais</a></div>
    <div class="box"><h2>Orientação de Financiamento</h2><p>Apoio na simulação e documentação junto à Caixa Econômica Federal, Banco do Brasil e bancos privados.</p><a class="btn ghost" href="/contato/">Tirar dúvidas</a></div>
  </div>
</main>""",
                settings=settings,
            ),
        ),
        (
            "anunciar",
            page_shell(
                title="Anuncie seu Imóvel em Itajubá — Diego Papi Imóveis",
                description="Quer vender ou alugar seu imóvel em Itajubá/MG? Cadastre com Diego Papi Imóveis e tenha divulgação profissional e atendimento dedicado.",
                canonical=f"{SITE_URL}/anunciar/",
                og_image=DEFAULT_OG_IMAGE,
                json_ld=agent_ld,
                body_html=f"""
<section class="hero">
  <div class="wrap">
    <h1>Anuncie seu Imóvel em Itajubá</h1>
    <p>Divulgação qualificada, avaliação de mercado e acompanhamento completo para vender ou alugar com segurança.</p>
    <div class="hero__cta">
      <a class="btn gold" href="/#anunciar">Preencher formulário de cadastro</a>
      <a class="btn wa" href="https://wa.me/{esc(wa_v)}?text={urllib.parse.quote('Olá! Gostaria de anunciar meu imóvel com a Diego Papi Imóveis.')}" target="_blank" rel="noopener">Enviar pelo WhatsApp</a>
    </div>
  </div>
</section>
<main class="wrap sec">
  <div class="info-grid">
    <div class="box"><h2>Fotos e Apresentação</h2><p>Seu imóvel divulgado com destaque no site e nos canais digitais da imobiliária.</p></div>
    <div class="box"><h2>Triagem de Interessados</h2><p>Visitas acompanhadas e negociação transparente para proteger seu patrimônio.</p></div>
    <div class="box"><h2>Administração Completa</h2><p>Para locação, cuidamos da vistoria, contrato e gestão mensal do aluguel.</p></div>
  </div>
</main>""",
                settings=settings,
            ),
        ),
        (
            "sobre",
            page_shell(
                title="Sobre Diego Papi Imóveis e Avaliações — Itajubá/MG",
                description=f"Conheça Diego Papi Imóveis e Avaliações ({creci}): imobiliária em Itajubá/MG focada em atendimento próximo, ético e transparente.",
                canonical=f"{SITE_URL}/sobre/",
                og_image=DEFAULT_OG_IMAGE,
                json_ld=agent_ld,
                body_html=f"""
<section class="hero">
  <div class="wrap">
    <h1>Sobre Diego Papi Imóveis e Avaliações</h1>
    <p>Atendimento próximo, ético e transparente em venda, locação, administração de aluguéis e avaliações em Itajubá e região ({esc(creci)}).</p>
    <div class="hero__cta">
      <a class="btn gold" href="/#sobre">Conhecer nossa história</a>
      <a class="btn wa" href="https://wa.me/{esc(wa_v)}" target="_blank" rel="noopener">Falar no WhatsApp</a>
    </div>
  </div>
</section>
<main class="wrap sec">
  <div class="prop-layout">
    <div class="box">
      <h2>Compromisso com quem compra, vende e aluga</h2>
      <p>Com escritório no Centro de Itajubá, a Diego Papi Imóveis e Avaliações une conhecimento profundo do mercado local a um atendimento humano e ágil. Acompanhamos cada cliente da primeira visita até a entrega das chaves.</p>
      <p><b>Registro profissional:</b> {esc(settings.get('creci_full','CRECI/MG 60.807-F'))}</p>
    </div>
    <div>
      <img src="/assets/diego_papi_sobre.webp" alt="Diego Papi, corretor de imóveis em Itajubá" style="width:100%;border-radius:16px;display:block">
    </div>
  </div>
</main>""",
                settings=settings,
            ),
        ),
        (
            "contato",
            page_shell(
                title="Contato e Localização — Diego Papi Imóveis em Itajubá/MG",
                description="Fale com Diego Papi Imóveis em Itajubá/MG: WhatsApp de vendas e locação, e-mail, horário de atendimento e endereço no Centro.",
                canonical=f"{SITE_URL}/contato/",
                og_image=DEFAULT_OG_IMAGE,
                json_ld=agent_ld,
                body_html=f"""
<section class="hero">
  <div class="wrap">
    <h1>Contato — Diego Papi Imóveis</h1>
    <p>Fale diretamente com nossa equipe em Itajubá pelo WhatsApp, e-mail ou venha tomar um café no nosso escritório no Centro.</p>
    <div class="hero__cta">
      <a class="btn wa" href="https://wa.me/{esc(wa_v)}" target="_blank" rel="noopener">WhatsApp Vendas · {esc(phone_v)}</a>
      <a class="btn gold" href="https://wa.me/{esc(wa_a)}" target="_blank" rel="noopener">WhatsApp Locação · {esc(phone_a)}</a>
    </div>
  </div>
</section>
<main class="wrap sec">
  <div class="info-grid">
    <div class="box"><h2>Endereço</h2><p>{esc(settings.get('address_line1','Rua Doutor Pereira Cabral, 300 – Loja 3'))}<br>{esc(settings.get('address_line2','Edifício Itália · Centro · Itajubá/MG · CEP 37500-013'))}</p></div>
    <div class="box"><h2>Horário</h2><p>{esc(settings.get('hours','Segunda a Sexta, das 8:30 às 17:30'))}</p></div>
    <div class="box"><h2>E-mail</h2><p><a href="mailto:{esc(email)}" style="color:var(--acc);font-weight:600">{esc(email)}</a></p></div>
  </div>
</main>""",
                settings=settings,
            ),
        ),
    ]
    return pages


def write_sitemap(entries: list[tuple[str, str, str, str]]) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod, changefreq, priority in entries:
        lines.append("  <url>")
        lines.append(f"    <loc>{esc(loc)}</loc>")
        lines.append(f"    <lastmod>{lastmod}</lastmod>")
        lines.append(f"    <changefreq>{changefreq}</changefreq>")
        lines.append(f"    <priority>{priority}</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    base_url, anon_key = read_supabase_config()
    today = datetime.date.today().isoformat()

    props = sb_get(base_url, anon_key, "/rest/v1/properties?select=*&order=id.asc")
    photos_rows = sb_get(
        base_url,
        anon_key,
        "/rest/v1/property_photos?select=property_id,public_url,sort_order&order=sort_order.asc,id.asc",
    )
    settings_rows = sb_get(base_url, anon_key, "/rest/v1/site_settings?select=key,value")
    settings = {r["key"]: r["value"] for r in settings_rows}

    photos_by_prop: dict[int, list[str]] = {}
    for row in photos_rows:
        u = resolve_img(row.get("public_url", ""))
        if u:
            photos_by_prop.setdefault(row["property_id"], []).append(u)

    # Limpa páginas antigas de /imoveis/ para não deixar imóveis removidos no ar
    imoveis_dir = ROOT / "imoveis"
    if imoveis_dir.exists():
        shutil.rmtree(imoveis_dir)
    imoveis_dir.mkdir(parents=True, exist_ok=True)

    slugs_by_id: dict[int, str] = {}
    used_slugs: set[str] = set()
    sitemap_entries: list[tuple[str, str, str, str]] = [
        (f"{SITE_URL}/", today, "daily", "1.0"),
    ]

    # Gera páginas dos imóveis
    prop_entries: list[tuple[str, str, str, str]] = []
    for p in props:
        slug = property_slug(p)
        if slug in used_slugs:
            slug = f"{slug}-{p['id']}"
        used_slugs.add(slug)
        slugs_by_id[p["id"]] = slug

        page_dir = imoveis_dir / slug
        page_dir.mkdir(parents=True, exist_ok=True)
        html_out = generate_property_page(p, photos_by_prop.get(p["id"], []), slug, settings)
        (page_dir / "index.html").write_text(html_out, encoding="utf-8")
        prop_entries.append(
            (f"{SITE_URL}/imoveis/{slug}/", iso_date(p.get("updated_at"), today), "weekly", "0.8")
        )

    # Gera páginas principais de serviços
    service_pages = generate_service_pages(props, photos_by_prop, slugs_by_id, settings)
    for folder, html_out in service_pages:
        sdir = ROOT / folder
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "index.html").write_text(html_out, encoding="utf-8")
        prio = "0.9" if folder in ("venda", "locacao", "avaliacoes") else "0.8"
        sitemap_entries.append((f"{SITE_URL}/{folder}/", today, "weekly", prio))

    sitemap_entries.extend(prop_entries)
    write_sitemap(sitemap_entries)

    print(
        f"SEO gerado com sucesso: {len(service_pages)} páginas de serviços, "
        f"{len(prop_entries)} páginas de imóveis, {len(sitemap_entries)} URLs no sitemap.xml."
    )


if __name__ == "__main__":
    main()
