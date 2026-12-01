#!/usr/bin/env python3
"""Gera o site estático em frontend/dist a partir de src/*.html e public/.

Uso:  python3 build.py
Cada arquivo em src/ começa com comentários <!--title:-->, <!--desc:--> e
define o conteúdo de <main>. Menu e rodapé ficam só aqui.
"""
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).parent
SRC = ROOT / "src"
PUBLIC = ROOT / "public"   # arquivos estáticos copiados como estão (css, js, logos, CV, CNAME)
DIST = ROOT / "dist"       # saída do build; não é versionada
SITE_URL = "https://gromit.com.br"
VERSION = "73"  # aumente para forçar recarregar CSS/JS no navegador

# arquivo em src/  ->  URL final
PAGES = {
    "index.html": "/",
    "quem-somos-danilo.html": "/quem-somos/daniloreis/",
    "quem-somos-priscilla.html": "/quem-somos/priscillacorrea/",
    "privacidade.html": "/privacidade/",
    "privacidade-apps.html": "/privacidade/apps/",
}

# Páginas antigas, agora seções da home: ficam como redirecionamento (noindex), para nenhum link quebrar.
REDIRECTS = {
    "/servicos/": ("Serviços", "#servicos", "Os serviços da Gromit agora ficam na página inicial, na seção Serviços."),
    "/quem-somos/": ("Quem somos", "#equipe", "A apresentação da equipe da Gromit agora fica na página inicial, na seção Equipe."),
    "/produtos/": ("Produtos", "#produtos", "Os produtos próprios da Gromit agora ficam na página inicial, na seção Produtos."),
    "/produtos/budget-bunny/": ("Budget Bunny", "#produtos", "O Budget Bunny, app de finanças pessoais, agora aparece na seção Produtos da página inicial."),
    "/produtos/ursolandia/": ("Ursolândia", "#produtos", "A Ursolândia, cadastro de ursinhos com RG, agora aparece na seção Produtos da página inicial."),
    "/contato/": ("Contato", "#contato", "Os canais de contato da Gromit agora ficam na página inicial, na seção Contato."),
}

# Endereço da demonstração de cada produto. Deixe None enquanto não estiver no ar:
# o botão aparece desativado ("Acesso em breve"). Quando existir, informe a URL
# e rode o build de novo.
PRODUCT_LINKS = {
    "budget-bunny": "https://budgetbunny-demo.gromit.com.br",
    "ursolandia": "https://ursolandia-demo.gromit.com.br",
}


import random

def _logo_svg(cls):
    svg = (PUBLIC / "brand" / "logo-horizontal-reversed.svg").read_text(encoding="utf-8")
    svg = svg.replace("<svg ", f'<svg class="{cls}" role="img" aria-label="Gromit Innovation" ', 1)
    # o primeiro traço Azure é o cursor >_ , que pisca na versão animada
    return svg.replace('fill="#38BDF8"', 'class="lg-cur" fill="#38BDF8"', 1)


def _starfield():
    """Campo de estrelas e arcos de órbita (elementos de apoio do manual da marca)."""
    rnd = random.Random(7)
    out = []
    for cx, cy, r, w, o in ((1560, -10, 400, 10, .07), (90, 860, 330, 8, .05)):
        out.append(f'<circle class="orb" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#FFFFFF" stroke-opacity="{o}" '
                   f'stroke-width="{w}" stroke-dasharray="{int(r * 4.2)} {int(r * 1.3)}" style="transform-origin:{cx}px {cy}px"/>')
    stars = []
    for i in range(58):
        x, y = rnd.uniform(0, 1440), rnd.uniform(0, 900)
        r = rnd.choice((.7, 1.0, 1.4, 1.8))
        accent = i % 17 == 0
        fill = "#38BDF8" if accent else "#FFFFFF"
        op = 1 if accent else rnd.choice((.18, .28, .4))
        stars.append(f'<circle class="st s{i % 5}" cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" fill-opacity="{op}"/>')
    out.append('<g class="stars">' + "".join(stars) + '</g>')
    return ('<svg viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg">'
            + "".join(out) + "</svg>")


# Dados estruturados (schema.org) só na home: ajudam o Google a entender a empresa e os sócios.
JSONLD = """
  <script type="application/ld+json">
  {"@context": "https://schema.org", "@type": "Organization",
   "name": "Gromit Innovation", "url": "https://gromit.com.br/",
   "logo": "https://gromit.com.br/icon-512.png", "email": "contato@gromit.com.br",
   "description": "Consultoria em duas frentes: DevOps, infraestrutura e SRE, e desenvolvimento web, mobile e produto.",
   "areaServed": "BR", "knowsLanguage": "pt-BR",
   "founder": [
     {"@type": "Person", "name": "Danilo Reis", "jobTitle": "Fundador · DevOps, infraestrutura e SRE",
      "url": "https://gromit.com.br/quem-somos/daniloreis/", "sameAs": ["https://www.linkedin.com/in/danilofreitasdosreis/", "https://github.com/danilofreytas"]},
     {"@type": "Person", "name": "Priscilla Correa", "jobTitle": "Cofundadora · Desenvolvimento e produto",
      "url": "https://gromit.com.br/quem-somos/priscillacorrea/", "sameAs": ["https://www.linkedin.com/in/priscilla-correa", "https://github.com/prissycorrea"]}
   ],
   "sameAs": ["https://www.linkedin.com/company/gromit-innovation"]}
  </script>"""

# Página de cada sócio: ProfilePage com a pessoa como entidade principal.
PROFILES = {
    "/quem-somos/daniloreis/": ("Danilo Reis", "Fundador · DevOps, infraestrutura e SRE",
        ["https://www.linkedin.com/in/danilofreitasdosreis/", "https://github.com/danilofreytas"]),
    "/quem-somos/priscillacorrea/": ("Priscilla Correa", "Cofundadora · Desenvolvimento e produto",
        ["https://www.linkedin.com/in/priscilla-correa", "https://github.com/prissycorrea", "https://priscillacorrea.com/"]),
}


def _profile_jsonld(url):
    import json
    name, role, same = PROFILES[url]
    data = {"@context": "https://schema.org", "@type": "ProfilePage", "url": SITE_URL + url,
            "mainEntity": {"@type": "Person", "name": name, "jobTitle": role, "url": SITE_URL + url, "sameAs": same,
                           "worksFor": {"@type": "Organization", "name": "Gromit Innovation", "url": SITE_URL + "/"}}}
    return '\n  <script type="application/ld+json">' + json.dumps(data, ensure_ascii=False) + '</script>'


NAV = [("/#solucoes", "O que fazemos"), ("/#frentes", "Frentes"), ("/#servicos", "Serviços"), ("/#produtos", "Produtos"), ("/#equipe", "Equipe")]

LAYOUT = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
  <meta name="description" content="{desc}">
  <link rel="canonical" href="{canonical}">
  <meta name="theme-color" content="#060C1C">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="pt_BR">
  <meta property="og:site_name" content="Gromit Innovation">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{desc}">
  <meta property="og:url" content="{canonical}">
  <meta property="og:image" content="{site}/og-image.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="Gromit Innovation: DevOps e desenvolvimento web e mobile">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:image" content="{site}/og-image.png">{jsonld}
  <link rel="icon" href="/favicon.ico?v={v}" sizes="48x48">
  <link rel="icon" href="/favicon.svg?v={v}" type="image/svg+xml">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png?v={v}">
  <link rel="manifest" href="/site.webmanifest">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@600;700;800&family=DM+Sans:wght@400;500;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="/styles.css?v={v}">
</head>
<body>

<div class="bg" aria-hidden="true">{starfield}</div>

<header class="nav">
  <div class="pill">
    <a class="logo" href="/" aria-label="Gromit Innovation, página inicial">{logo}</a>
    <ul>
{nav}
    </ul>
    <a class="cta" href="/#contato">Contato</a>
  </div>
</header>

<main id="top">
{content}
</main>

<footer>
  <div class="wrap">
    <span class="fbrand">{flogo}<small>© <span id="y">2026</span> Gromit Innovation</small></span>
    <span class="flinks"><a href="/#solucoes">O que fazemos</a><a href="/#frentes">Frentes</a><a href="/#servicos">Serviços</a><a href="/#produtos">Produtos</a><a href="/#equipe">Equipe</a><a href="/#contato">Contato</a><a href="mailto:contato@gromit.com.br">E-mail</a><a href="https://www.linkedin.com/company/gromit-innovation" target="_blank" rel="noopener">LinkedIn</a><a href="/privacidade/">Privacidade</a><button type="button" class="linklike" data-consent-open>Preferências de cookies</button></span>
    <span class="founders">Fundada por Danilo Reis e Priscilla Correa.</span>
    <span class="tm">Logotipos e marcas citados pertencem aos respectivos proprietários e são usados apenas para identificar experiências e certificações.</span>
  </div>
</footer>

<script src="/script.js?v={v}"></script>
<script src="/consent.js?v={v}"></script>
</body>
</html>
"""


def meta(text, key):
    m = re.search(rf"<!--\s*{key}:\s*(.*?)\s*-->", text)
    return m.group(1) if m else ""


def _lastmod(fname):
    """Data do último commit que mexeu no arquivo (YYYY-MM-DD); sem git, a data de hoje."""
    import datetime, subprocess
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(SRC / fname)],
                             capture_output=True, text=True, cwd=ROOT, timeout=10).stdout.strip()
        if out:
            return out
    except Exception:
        pass
    return datetime.date.today().isoformat()


def write_seo_files():
    urls = "\n".join(f"  <url><loc>{SITE_URL}{u}</loc><lastmod>{_lastmod(f)}</lastmod></url>" for f, u in PAGES.items())
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "\n</urlset>\n",
        encoding="utf-8")
    (DIST / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    print("ok sitemap.xml, robots.txt")


def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    shutil.copytree(PUBLIC, DIST)
    for fname, url in PAGES.items():
        text = (SRC / fname).read_text(encoding="utf-8")
        title = meta(text, "title")
        full_title = title if url == "/" else f"{title} | Gromit Innovation"
        content = re.sub(r"<!--\s*(title|desc):.*?-->\s*", "", text)
        for key, link in PRODUCT_LINKS.items():
            btn = (
                f'<a class="btn" href="{link}" target="_blank" rel="noopener">Ver demonstração ↗</a>'
                if link else
                '<span class="btn disabled" aria-disabled="true">Acesso em breve</span>'
            )
            content = content.replace(f"<!--product-link-{key}-->", btn)
        nav = "\n".join(
            f'      <li><a href="{h}"{" class=\"on\"" if (h == "/#equipe" and url.startswith("/quem-somos/")) else ""}>{t}</a></li>'
            for h, t in NAV
        )
        html = LAYOUT.format(
            title=full_title, desc=meta(text, "desc"), canonical=SITE_URL + url,
            site=SITE_URL, jsonld=JSONLD if url == "/" else (_profile_jsonld(url) if url in PROFILES else ""),
            nav=nav, content=content.strip(), v=VERSION,
            logo=_logo_svg("lg"), flogo=_logo_svg("lg lg-foot"), starfield=_starfield(),
        )
        out = DIST / url.strip("/") / "index.html" if url != "/" else DIST / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        print("ok", url)
    write_redirects()
    write_404()
    write_seo_files()


def write_404():
    """404.html na raiz: o GitHub Pages serve esta página para qualquer endereço que não existe."""
    content = (
        '<div class="wrap phead nf">\n'
        '    <p class="crumb"><a href="/">Início</a> / Página não encontrada</p>\n'
        '    <h1>Esta página <span class="grad">não existe</span>.</h1>\n'
        '    <p class="lead">O endereço pode ter mudado ou sido digitado errado. Veja por onde seguir:</p>\n'
        '    <div class="btns">\n'
        '      <a class="btn primary" href="/">Ir para o início →</a>\n'
        '      <a class="btn" href="/#servicos">Ver serviços</a>\n'
        '      <a class="btn" href="/#contato">Falar com a Gromit</a>\n'
        '    </div>\n'
        '  </div>'
    )
    nav = "\n".join(f'      <li><a href="{h}">{t}</a></li>' for h, t in NAV)
    html = LAYOUT.format(
        title="Página não encontrada | Gromit Innovation",
        desc="A página procurada não existe no site da Gromit Innovation.",
        canonical=SITE_URL + "/404.html", site=SITE_URL, jsonld="",
        nav=nav, content=content, v=VERSION,
        logo=_logo_svg("lg"), flogo=_logo_svg("lg lg-foot"), starfield=_starfield(),
    ).replace('<link rel="canonical"', '<meta name="robots" content="noindex">\n  <link rel="canonical"', 1)
    (DIST / "404.html").write_text(html, encoding="utf-8")
    print("ok /404.html")


def write_redirects():
    for url, (title, anchor, desc) in REDIRECTS.items():
        target = "/" + anchor
        html = (
            '<!DOCTYPE html>\n<html lang="pt-BR">\n<head>\n  <meta charset="UTF-8">\n'
            '  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
            f'  <title>{title} | Gromit Innovation</title>\n  <meta name="description" content="{desc}">\n'
            f'  <meta name="robots" content="noindex">\n  <link rel="canonical" href="{SITE_URL}/">\n'
            f'  <meta http-equiv="refresh" content="0; url={target}">\n  <link rel="icon" href="/favicon.svg" type="image/svg+xml">\n'
            '  <meta name="theme-color" content="#060C1C">\n</head>\n'
            '<body style="background:#060C1C;color:#EEF1F6;font-family:system-ui,sans-serif;padding:40px">\n'
            f'  <p>Esta página foi incorporada à página inicial. <a href="{target}" style="color:#38BDF8">Ir para {title}</a>.</p>\n'
            f'  <script>location.replace("{target}")</script>\n</body>\n</html>\n'
        )
        out = DIST / url.strip("/") / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        print("ok", url, "->", target)


if __name__ == "__main__":
    main()
