#!/usr/bin/env python3
"""Build text-only application topics from the maintained guide (development: lxml)."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from lxml import html, etree

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'docs/user-manual/manual.html'
MANIFEST = ROOT / 'docs/help/topic_manifest.json'
OUTPUT = ROOT / 'docs/help/topics.json'
ALLOWED = {'p', 'div', 'span', 'h1', 'h2', 'h3', 'h4', 'ul', 'ol', 'li', 'table', 'tr', 'th', 'td', 'b', 'strong', 'i', 'em', 'code', 'pre', 'br', 'a'}


def plain_text(node):
    return ' '.join(''.join(node.itertext()).split())


def source_heading(tree, entry):
    if entry.get('source_heading'):
        found = [node for node in tree.xpath('//h1|//h2|//h3|//h4')
                 if plain_text(node) == entry['source_heading']]
    else:
        found = tree.xpath('//*[@id=$anchor]', anchor=entry['source_anchor'])
    if len(found) != 1 or found[0].tag not in ('h1', 'h2', 'h3', 'h4'):
        raise ValueError('Missing or duplicate source heading: ' + entry['source_anchor'])
    return found[0]


def table_row_blocks(tree, entry):
    # A topic explained in one table row, for example a part of the main window.
    found = tree.xpath('//tr[@id=$anchor]', anchor=entry['source_anchor'])
    if len(found) != 1:
        raise ValueError('Missing or duplicate source table row: ' + entry['source_anchor'])
    block = deepcopy(found[0].findall('td')[-1])
    block.tag = 'div'
    block.tail = None
    return [block]


def supplemental_blocks(tree, anchors):
    """Copy shared manual prose outside a topic's normal heading boundaries."""
    blocks = []
    for anchor in anchors:
        found = tree.xpath('//*[@id=$anchor]', anchor=anchor)
        if len(found) != 1:
            raise ValueError('Missing or duplicate supplemental source: ' + anchor)
        block = deepcopy(found[0])
        block.tail = None
        if block.tag == 'span':
            block.tag = 'p'
        blocks.append(block)
    return blocks


def build():
    # Normalize checkout line endings so Windows produces the same content hash.
    source = SOURCE.read_text(encoding='utf-8').encode('utf-8')
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    tree = html.fromstring(source)
    # Print-layout wrappers must not hide a section boundary from extraction.
    for node in list(tree.xpath('//div[h1 or h2 or h3 or h4]')):
        node.drop_tag()
    ids = {}
    for entry in manifest['topics']:
        if entry.get('source_table_row'):
            ids.setdefault(entry['source_anchor'], entry['id'])
            continue
        heading = source_heading(tree, entry)
        ids.setdefault(entry['source_anchor'], entry['id'])
        if heading.get('id'):
            ids.setdefault(heading.get('id'), entry['id'])
    topics = []
    for entry in manifest['topics']:
        if entry.get('source_table_row'):
            siblings, rank = table_row_blocks(tree, entry), 0
        else:
            heading = source_heading(tree, entry)
            siblings, rank = heading.itersiblings(), int(heading.tag[1])
        container = html.Element('div')
        container.extend(supplemental_blocks(tree, entry.get('source_prepend_anchors', [])))
        started = not entry.get('source_start_text')
        ended = not entry.get('source_end_text')
        for sibling in siblings:
            if entry.get('source_end_text') and entry['source_end_text'] in plain_text(sibling):
                ended = True
                break
            if entry.get('source_intro_only') and sibling.tag in ('h1', 'h2', 'h3', 'h4'):
                break
            if sibling.tag in ('h1', 'h2', 'h3', 'h4') and int(sibling.tag[1]) <= rank:
                break
            if not started:
                started = entry['source_start_text'] in plain_text(sibling)
            if not started:
                continue
            # Print provenance is not an instruction for the screenshot-free app.
            if sibling.tag == 'p' and plain_text(sibling).startswith('This manual describes CommStat'):
                continue
            container.append(deepcopy(sibling))
        if not started:
            raise ValueError('Missing source start text: ' + entry['id'])
        if not ended:
            raise ValueError('Missing source end text: ' + entry['id'])
        container.extend(supplemental_blocks(tree, entry.get('source_append_anchors', [])))
        for node in list(container.iterdescendants()):
            if not isinstance(node.tag, str) or node.tag in ('figure', 'img', 'figcaption', 'script', 'style'):
                parent = node.getparent()
                if parent is not None:
                    parent.remove(node)
        # Preserve source callout labels as semantic headings so both the
        # viewer and PDF keep "Note"/"Feature availability" with their text.
        for node in list(container.xpath('.//div[contains(concat(" ", normalize-space(@class), " "), " note ")]')):
            children = list(node)
            if len(children) >= 2 and children[0].tag in ('b', 'strong') and children[1].tag == 'br':
                label, line_break = children[:2]
                heading = html.Element('h4')
                heading.text = plain_text(label)
                body = html.Element('p')
                body.text = line_break.tail or ''
                for child in children[2:]:
                    body.append(child)
                node.remove(label)
                node.remove(line_break)
                node.append(heading)
                node.append(body)
        for node in list(container.iterdescendants()):
            if not isinstance(node.tag, str):
                continue
            if node.tag not in ALLOWED:
                node.drop_tag()
                continue
            link = node.get('href') if node.tag == 'a' else None
            node.attrib.clear()
            if link:
                target = manifest.get('link_targets', {}).get(plain_text(node))
                if link.startswith('#') and (target or link[1:] in ids):
                    node.set('href', 'help:' + (target or ids[link[1:]]))
                elif link.startswith(('https://', 'http://')):
                    node.set('href', link)
                else:
                    # Unbundled references remain readable, never dead routing.
                    node.text = ''.join(node.itertext()) + ' (full manual)'
                    for child in list(node):
                        node.remove(child)
                    node.drop_tag()
        for node in reversed(list(container.iterdescendants('div'))):
            if not plain_text(node) and not len(node):
                node.drop_tree()
        content = ''.join(html.tostring(child, encoding='unicode') for child in container).strip()
        if entry.get('source_intro_only'):
            links = html.Element('ul')
            titles = {item['id']: item['title'] for item in manifest['topics']}
            for target in entry['related']:
                li = etree.SubElement(links, 'li')
                a = etree.SubElement(li, 'a', href='help:' + target)
                a.text = titles[target]
            content += html.tostring(links, encoding='unicode')
        if not content:
            raise ValueError('Empty topic: ' + entry['id'])
        topic = {k: entry[k] for k in ('id', 'title', 'keywords', 'prerequisites', 'related')}
        topic['html'] = content
        topics.append(topic)
    known = {t['id'] for t in topics}
    if len(known) != len(topics):
        raise ValueError('Duplicate topic id')
    for topic in topics:
        for target in topic['prerequisites'] + topic['related']:
            if target not in known:
                raise ValueError('Missing target: ' + target)
    result = {k: manifest[k] for k in ('schema_version', 'app_version', 'help_revision', 'attribution')}
    result['source_sha256'] = hashlib.sha256(source).hexdigest()
    result['topics'] = topics
    return json.dumps(result, ensure_ascii=False, indent=2) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='fail if committed bundle differs from source')
    args = parser.parse_args()
    data = build()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding='utf-8') != data:
            parser.error('Help bundle is stale; run tools/build_help_topics.py')
        print('Help bundle matches maintained manual and manifest')
    else:
        OUTPUT.write_text(data, encoding='utf-8', newline='\n')
        print('Built', len(json.loads(data)['topics']), 'text-only Help topics')


if __name__ == '__main__':
    main()
