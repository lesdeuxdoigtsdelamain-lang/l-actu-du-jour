"""Choose a report's scope from its evidence, without a shared length quota.

These are writing aids, never acceptance minima. A single substantial newsroom
report can justify development; several copies of one short dispatch cannot.
"""
import re
import unicodedata


def normalized(text):
    text = ''.join(c for c in unicodedata.normalize('NFKD', text.casefold())
                   if not unicodedata.combining(c))
    return ' '.join(re.findall(r'\w+', text))


ANGLES = {
    'contexte et chronologie': r'\b(?:depuis|auparavant|precedent|historique|since|previous|earlier|background|منذ|سابق)\b',
    'causes et fonctionnement': r'\b(?:parce|raison|explique|mecanisme|because|reason|caused|causes|process|بسبب|نتيجة)\b',
    'effets concrets et personnes concernees': r'\b(?:impact|consequence|couts?|prix|affect|patients?|familles?|emplois?|costs?|prices?|workers?|households?|civilians?|تاثير|اسعار)\b',
    'positions et limites': r'\b(?:selon|declare|estime|affirme|conteste|critique|incertain|said|says|told|warned|denied|uncertain|قال|اكد)\b',
    'suites et calendrier': r'\b(?:prochain|prevu|prevoit|echeance|calendrier|vote|trial|deadline|expected|next|scheduled|مقرر|المقبل)\b',
}


def bounded_facts(facts):
    """Keep a useful, bounded source packet in its original source order."""
    kept = list(facts[:18])
    while sum(len(f.get('text', '').encode('utf-8')) for f in kept) > 8500 and len(kept) > 3:
        kept.pop()
    return kept


def writing_plan(facts, sources, *, mode='article', topics=()):
    unique = []
    seen = set()
    for fact in facts:
        key = normalized(fact.get('text', ''))
        if key and key not in seen:
            seen.add(key)
            unique.append(fact)
    material = sum(len(f['text'].split()) for f in unique)
    angles = {}
    for label, pattern in ANGLES.items():
        refs = [f['id'] for f in unique if re.search(pattern, normalized(f['text']))]
        if refs:
            angles[label] = refs[:4]

    if mode == 'tour_france':
        paragraphs = len(topics) if len(topics) in (3, 4) else 4
        return {'format': 'tour_france', 'evidence_words': material,
                'evidence_blocks': len(unique), 'angles': angles,
                'suggested_words': min(380, max(160, round(material * .45 / 10) * 10)),
                'paragraph_min': paragraphs, 'paragraph_max': paragraphs,
                'output_token_budget': 2600,
                'guidance': 'Un paragraphe autonome par sujet fourni, avec les faits et le contexte utile de chacun.'}

    if material < 350 or len(unique) < 3:
        shape, ceiling, tokens = 'bref', 4, 1800
        guidance = 'Information ponctuelle : expose les faits disponibles et leur portee, sans fabriquer un contexte.'
    elif material >= 800 and len(unique) >= 6:
        shape, ceiling, tokens = 'analyse', 9, 3800
        guidance = ('Dossier documente : explique le deroulement, le contexte, les enjeux et les suites qui figurent '
                    'dans les preuves. Un seul journal peut fournir cette matiere. Ne le reduis pas a trois faits.')
    else:
        shape, ceiling, tokens = 'synthese', 7, 2800
        guidance = ('Sujet a plusieurs elements : explique ce qui change, pour qui, les faits precis et les '
                    'positions utiles documentees. Developpe les elements necessaires a la comprehension.')
    # Varies continuously with the available material; no minimum is enforced
    # against the output. Duplicate excerpts do not inflate this suggestion.
    suggestion = min(620, max(100, round((60 + .37 * material + 12 * len(angles)) / 10) * 10))
    return {'format': shape, 'evidence_words': material,
            'evidence_blocks': len(unique), 'angles': angles,
            'suggested_words': suggestion, 'paragraph_min': 2,
            'paragraph_max': ceiling, 'output_token_budget': tokens,
            'guidance': guidance}
