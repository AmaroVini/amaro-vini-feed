#!/usr/bin/env python3
"""Build a Google Merchant Center XML feed from the public Amaro Vini webshop."""
import json, re, sys, time, html
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from xml.etree.ElementTree import Element, SubElement, ElementTree

BASE = 'https://www.amarovini.be'
S = requests.Session()
S.headers.update({'User-Agent': 'Mozilla/5.0 (compatible; AmaroViniFeed/1.0; +https://www.amarovini.be)'})

def get(url):
    r = S.get(url, timeout=30)
    r.raise_for_status()
    return r.text

def sitemap_urls():
    """Collect category URLs from sitemap(s), following sitemap indexes."""
    found, todo = set(), [urljoin(BASE, '/sitemap.xml')]
    seen = set()
    while todo:
        u = todo.pop()
        if u in seen: continue
        seen.add(u)
        try: root = BeautifulSoup(get(u), 'xml')
        except Exception as e:
            print(f'WARN sitemap {u}: {e}', file=sys.stderr); continue
        for loc in root.find_all('loc'):
            v = loc.get_text(strip=True)
            if v.endswith('.xml') and '/webshop/' not in v:
                todo.append(v)
            elif '/webshop/categorie/' in v:
                found.add(v)
    # Known category index route is a fallback if sitemap omits categories.
    return sorted(found)

def extract_products(page_html):
    # Webhero embeds the visible page's product list as JSON in Vue's mainWebshop data.
    marker = 'products: '
    i = page_html.find(marker)
    if i < 0: return [], 1
    start = i + len(marker)
    try: products, used = json.JSONDecoder().raw_decode(page_html[start:])
    except Exception: return [], 1
    tail = page_html[start + used:start + used + 12000]
    m = re.search(r'pages_count:\s*(\d+)', tail)
    return products if isinstance(products, list) else [], int(m.group(1)) if m else 1

def collect():
    categories = sitemap_urls()
    if not categories:
        raise RuntimeError('Geen categoriepagina’s gevonden in sitemap.xml; feed bewust niet overschreven.')
    all_products = {}
    for category_url in categories:
        page_no = 1
        while page_no <= 100:
            url = category_url + ('&' if '?' in category_url else '?') + f'page={page_no}'
            try: body = get(url)
            except Exception as e:
                print(f'WARN {url}: {e}', file=sys.stderr); break
            products, pages = extract_products(body)
            if not products: break
            for p in products:
                route = p.get('route')
                if not route: continue
                key = p.get('id') or route
                item = all_products.setdefault(key, dict(p))
                item.setdefault('_categories', set()).add(BeautifulSoup(get_title(body), 'html.parser').get_text(' ', strip=True))
            if page_no >= pages or len(products) < 1: break
            page_no += 1
            time.sleep(.15)
    if not all_products:
        raise RuntimeError('Geen producten uit categoriepagina’s gelezen; feed bewust niet overschreven.')
    return list(all_products.values())

def get_title(body):
    m = re.search(r'<title[^>]*>(.*?)</title>', body, re.I|re.S)
    return html.unescape(m.group(1)).split('|')[0].strip() if m else 'Wijnen'

def clean(s):
    return BeautifulSoup(str(s or ''), 'html.parser').get_text(' ', strip=True)

def price(p):
    variants = p.get('variants') or []
    available = [v for v in variants if v.get('available')]
    chosen = available[0] if available else (variants[0] if variants else {})
    val = chosen.get('sale_price') or chosen.get('list_price') or p.get('lowest_variant_price')
    try: return f'{float(val):.2f}' if val is not None else None
    except (TypeError, ValueError): return None

def build_feed(products, output='docs/google-shopping.xml'):
    rss = Element('rss', {'version':'2.0', 'xmlns:g':'http://base.google.com/ns/1.0'})
    channel = SubElement(rss, 'channel')
    SubElement(channel, 'title').text = 'Amaro Vini'
    SubElement(channel, 'link').text = BASE
    SubElement(channel, 'description').text = 'Productfeed Amaro Vini'
    count = 0
    for p in products:
        amount = price(p)
        if not amount: continue
        link = urljoin(BASE, p.get('route',''))
        image = p.get('picture')
        if not image: continue
        variants = p.get('variants') or [{}]
        # Publish one offer per purchasable variant, with distinct IDs where possible.
        for v in variants:
            if v.get('available') is False: continue
            vprice = v.get('sale_price') or v.get('list_price') or amount
            try: vprice = f'{float(vprice):.2f} EUR'
            except (TypeError, ValueError): vprice = amount + ' EUR'
            name = clean(p.get('name'))
            option = clean(v.get('option_name'))
            if option: name += ' - ' + option
            item = SubElement(channel, 'item')
            fields = {
                'id': str(v.get('id') or p.get('id') or p.get('alias') or link),
                'title': name[:150],
                'description': (name + ' – Persoonlijk geselecteerd door Amaro Vini.')[:5000],
                'link': link,
                'image_link': image,
                'availability': 'in_stock' if p.get('available', True) and v.get('available', True) else 'out_of_stock',
                'price': vprice,
                'condition': 'new',
                'brand': 'Amaro Vini',
                'product_type': 'Wijn',
                'identifier_exists': 'no',
            }
            for k, val in fields.items(): SubElement(item, '{http://base.google.com/ns/1.0}'+k).text = str(val)
            ean = v.get('eancode')
            if ean:
                SubElement(item, '{http://base.google.com/ns/1.0}gtin').text = str(ean)
                # GTIN makes identifier_exists true; do not send brand as GTIN.
                item.find('{http://base.google.com/ns/1.0}identifier_exists').text = 'yes'
            count += 1
    import os
    os.makedirs(os.path.dirname(output), exist_ok=True)
    ElementTree(rss).write(output, encoding='utf-8', xml_declaration=True)
    print(f'Feed aangemaakt: {count} aanbiedingen uit {len(products)} producten.')
    if count < 10: raise RuntimeError('Onverwacht weinig aanbiedingen; feed niet publiceren.')

if __name__ == '__main__':
    products = collect()
    build_feed(products)
