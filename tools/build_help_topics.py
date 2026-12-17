#!/usr/bin/env python3
"""Build text-only pilot topics from the maintained guide (development: lxml)."""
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


def build():
    # Normalize checkout line endings so Windows produces the same content hash.
    source = SOURCE.read_text(encoding='utf-8').encode('utf-8')
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    tree = html.fromstring(source)
    ids = {t['source_anchor']: t['id'] for t in manifest['topics']}
    topics = []
    for entry in manifest['topics']:
        found = tree.xpath('//*[@id=$anchor]', anchor=entry['source_anchor'])
        if len(found) != 1:
            raise ValueError('Missing or duplicate source anchor: ' + entry['source_anchor'])
        heading = found[0]
        rank = int(heading.tag[1])
        container = html.Element('div')
        for sibling in heading.itersiblings():
            if sibling.tag in ('h1', 'h2', 'h3', 'h4') and int(sibling.tag[1]) <= rank:
                break
            container.append(deepcopy(sibling))
        for node in list(container.iterdescendants()):
            if not isinstance(node.tag, str) or node.tag in ('figure', 'img', 'figcaption', 'script', 'style'):
                parent = node.getparent()
                if parent is not None:
                    parent.remove(node)
        for node in list(container.iterdescendants()):
            if not isinstance(node.tag, str):
                continue
            if node.tag not in ALLOWED:
                node.drop_tag()
                continue
            link = node.get('href') if node.tag == 'a' else None
            node.attrib.clear()
            if link:
                if link.startswith('#') and link[1:] in ids:
                    node.set('href', 'help:' + ids[link[1:]])
                elif link.startswith(('https://', 'http://')):
                    node.set('href', link)
                else:
                    # Outside pilot coverage: readable reference, never dead routing.
                    node.text = ''.join(node.itertext()) + ' (full manual)'
                    for child in list(node):
                        node.remove(child)
                    node.drop_tag()
        content = ''.join(html.tostring(child, encoding='unicode') for child in container).strip()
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
