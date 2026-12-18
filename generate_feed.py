
#!/usr/bin/env python3
"""Build a Google Merchant Center XML feed from the public Amaro Vini webshop."""

import json
import re
import sys
import time
import html
import os
import xml.etree.ElementTree as ET

from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from xml.etree.ElementTree import Element, SubElement, ElementTree

BASE = 'https://www.amarovini.be'
S = requests.Session()
S.headers.update({
    'User-Agent': 'Mozilla/5.0 (compatible; AmaroViniFeed/1.0; +https://www.amarovini.be)'
})


def get(url):
    r = S.get(url, timeout=30)
    r.raise_for_status()
    return r.text


def category_links_from_html(content, base_url):
    """Find category links in an HTML page."""
    soup = BeautifulSoup(content, 'html.parser')
    found = set()

    for a in soup.find_all('a', href=True):
        link = urljoin(base_url, a['href'])
        parsed = urlparse(link)

        if (
            parsed.netloc.endswith('amarovini.be')
            and '/webshop/categorie/' in parsed.path
        ):
            found.add(link.split('?')[0].rstrip('/'))

    return found


def sitemap_urls():
    """Read XML sitemaps with Python's built-in XML parser."""
    found = set()
    todo = [urljoin(BASE, '/sitemap.xml')]
    seen = set()

    while todo:
        url = todo.pop()

        if url in seen:
            continue

        seen.add(url)

        try:
            content = get(url)
        except Exception as e:
            print(f'WARN sitemap {url}: {e}', file=sys.stderr)
            continue

        # First try a proper XML sitemap.
        try:
            root = ET.fromstring(content)

            for element in root.iter():
                if element.tag.split('}')[-1] != 'loc':
                    continue

                link = (element.text or '').strip()
                if not link:
                    continue

                parsed = urlparse(link)

                if parsed.netloc and not parsed.netloc.endswith('amarovini.be'):
                    continue

                if parsed.path.lower().endswith('.xml'):
                    todo.append(link)

                elif '/webshop/categorie/' in parsed.path:
                    found.add(link.split('?')[0].rstrip('/'))

        except ET.ParseError:
            print(f'WARN: {url} is geen geldige XML-sitemap.', file=sys.stderr)

            # Some websites return an HTML sitemap instead.
            found.update(category_links_from_html(content, url))

    # Fallback: inspect the public HTML sitemap.
    if not found:
        for path in ['/sitemap', '/']:
            url = urljoin(BASE, path)

            try:
                content = get(url)
                found.update(category_links_from_html(content, url))
            except Exception as e:
                print(f'WARN HTML sitemap {url}: {e}', file=sys.stderr)

            if found:
                break

    return sorted(found)


def extract_products(page_html):
    """Extract the Vue webshop product array."""
    marker = 'products: '
    i = page_html.find(marker)

    if i < 0:
        return [], 1

    start = i + len(marker)

    try:
        products, used = json.JSONDecoder().raw_decode(page_html[start:])
    except Exception:
        return [], 1

    tail = page_html[start + used:start + used + 12000]
    match = re.search(r'pages_count:\s*(\d+)', tail)

    pages = int(match.group(1)) if match else 1

    return products if isinstance(products, list) else [], pages


def get_title(body):
    match = re.search(r'<title[^>]*>(.*?)</title>', body, re.I | re.S)
    return html.unescape(match.group(1)).split('|')[0].strip() if match else 'Wijnen'


def clean(value):
    return BeautifulSoup(str(value or ''), 'html.parser').get_text(' ', strip=True)


def collect():
    categories = sitemap_urls()

    if not categories:
        raise RuntimeError(
            'Geen categoriepagina’s gevonden. '
            'Controleer de sitemap en de openbare categoriepagina’s.'
        )

    print(f'{len(categories)} categoriepagina(s) gevonden.')

    all_products = {}

    for category_url in categories:
        print(f'Inlezen: {category_url}')

        page_no = 1

        while page_no <= 100:
            url = (
                category_url
                + ('&' if '?' in category_url else '?')
                + f'page={page_no}'
            )

            try:
                body = get(url)
            except Exception as e:
                print(f'WARN {url}: {e}', file=sys.stderr)
                break

            products, pages = extract_products(body)

            if not products:
                break

            category_name = get_title(body)

            for product in products:
                route = product.get('route')

                if not route:
                    continue

                key = product.get('id') or route

                item = all_products.setdefault(key, dict(product))
                item.setdefault('_categories', set()).add(category_name)

            if page_no >= pages:
                break

            page_no += 1
            time.sleep(0.15)

    if not all_products:
        raise RuntimeError(
            'Geen producten uit de categoriepagina’s gelezen. '
            'De feed wordt niet overschreven.'
        )

    print(f'{len(all_products)} unieke producten ingelezen.')

    return list(all_products.values())


def price(product):
    variants = product.get('variants') or []
    available = [v for v in variants if v.get('available')]

    chosen = available[0] if available else (
        variants[0] if variants else {}
    )

    value = (
        chosen.get('sale_price')
        or chosen.get('list_price')
        or product.get('lowest_variant_price')
    )

    try:
        return f'{float(value):.2f}' if value is not None else None
    except (TypeError, ValueError):
        return None


def build_feed(products, output='docs/google-shopping.xml'):
    rss = Element('rss', {
        'version': '2.0',
        'xmlns:g': 'http://base.google.com/ns/1.0'
    })

    channel = SubElement(rss, 'channel')
    SubElement(channel, 'title').text = 'Amaro Vini'
    SubElement(channel, 'link').text = BASE
    SubElement(channel, 'description').text = 'Productfeed Amaro Vini'

    count = 0

    for product in products:
        amount = price(product)

        if not amount:
            continue

        link = urljoin(BASE, product.get('route', ''))
        picture = product.get('picture')

        if not picture:
            continue

        variants = product.get('variants') or [{}]

        for variant in variants:
            if variant.get('available') is False:
                continue

            variant_price = (
                variant.get('sale_price')
                or variant.get('list_price')
                or amount
            )

            try:
                variant_price = f'{float(variant_price):.2f} EUR'
            except (TypeError, ValueError):
                variant_price = amount + ' EUR'

            name = clean(product.get('name'))
            option = clean(variant.get('option_name'))

            if option:
                name += ' - ' + option

            item = SubElement(channel, 'item')

            fields = {
                'id': str(
                    variant.get('id')
                    or product.get('id')
                    or product.get('alias')
                    or link
                ),
                'title': name[:150],
                'description': (
                    name + ' – Persoonlijk geselecteerd door Amaro Vini.'
                )[:5000],
                'link': link,
                'image_link': picture,
                'availability': (
                    'in_stock'
                    if product.get('available', True)
                    and variant.get('available', True)
                    else 'out_of_stock'
                ),
                'price': variant_price,
                'condition': 'new',
                'brand': 'Amaro Vini',
                'product_type': 'Wijn',
                'identifier_exists': 'no',
            }

            for key, value in fields.items():
                SubElement(
                    item,
                    '{http://base.google.com/ns/1.0}' + key
                ).text = str(value)

            ean = variant.get('eancode')

            if ean:
                SubElement(
                    item,
                    '{http://base.google.com/ns/1.0}gtin'
                ).text = str(ean)

                item.find(
                    '{http://base.google.com/ns/1.0}identifier_exists'
                ).text = 'yes'

            count += 1

    os.makedirs(os.path.dirname(output), exist_ok=True)

    ElementTree(rss).write(
        output,
        encoding='utf-8',
        xml_declaration=True
    )

    print(
        f'Feed aangemaakt: {count} aanbiedingen '
        f'uit {len(products)} producten.'
    )

    if count < 10:
        raise RuntimeError(
            'Onverwacht weinig aanbiedingen; feed niet publiceren.'
        )


if __name__ == '__main__':
    products = collect()
    build_feed(products)
