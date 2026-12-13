"""Build questions.js for the dermatovenerology quiz.

Sources:
  *.txt  - '#' question, '+' correct, '-' (or en/em dash) wrong.
  .docx  - 'N.' question, 'А)'/'А.' option, '*' marks a correct option.
Each source becomes one set; the site can also mix all sets together.
"""
import json
import re
import sys
from pathlib import Path

import docx

WRONG_MARKS = '-–—'
LETTER_RE = re.compile(r'^([А-ЯЁЎҚҒҲA-Z])(?:\s*[).]|\s+(?=\S))\s*(.*)$')
GLUED_RE = re.compile(r'^[А-ЯЁЎҚҒҲ][а-яёўқғҳ]')
QNUM_RE = re.compile(r'^(\d{1,3})\s*[.)]?\s+(?=\S)|^(\d{1,3})\s*[.)]\s*(?=\S)')


def tidy(text):
    return re.sub(r'[ \t ]+', ' ', text).strip()


def join_lines(lines):
    """Join wrapped lines: a line starting in lowercase continues the previous sentence."""
    out = ''
    for line in lines:
        if not out:
            out = line
        elif line[:1].islower() and not re.match(r'^\d', line):
            out += ' ' + line
        else:
            out += '\n' + line
    return out


def clean_answer(text):
    text = tidy(text).replace('*', '').strip()
    text = re.sub(r'^[.\s]+', '', text)
    text = re.sub(r'[\s.;,:]+$', '', text)
    return text[:1].upper() + text[1:] if text else text


def clean_question(text):
    text = re.sub(r'^#\s*', '', text.strip())
    text = re.sub(r'^\.?\s*\d{0,3}\s*\.\s*', '', text)  # "#. 82." / "#.Text"
    return text.strip()


def finalize(questions):
    """Drop broken items, duplicate options and wrong options equal to a correct one."""
    out = []
    for q in questions:
        seen, answers, correct = set(), [], []
        for idx, a in enumerate(q['a']):
            key = a.lower()
            if not a or key in seen:
                continue
            seen.add(key)
            if idx in q['c']:
                correct.append(len(answers))
            answers.append(a)
        # an option identical to a correct one but marked wrong was already skipped above
        # a '*' left in the question text would reveal the answer: such items are malformed
        if correct and len(answers) >= 2 and len(correct) < len(answers) and '*' not in q['q']:
            text = q['q'].strip()
            item = {'q': text[:1].upper() + text[1:], 'a': answers, 'c': correct}
            if q.get('imgs'):
                item['imgs'] = q['imgs']
            out.append(item)
    return out


def parse_txt(path):
    questions, cur = [], None
    for raw in Path(path).read_text(encoding='utf8').splitlines():
        line = tidy(raw)
        if not line:
            continue
        if line.startswith('#'):
            cur = {'q': clean_question(line), 'a': [], 'c': []}
            questions.append(cur)
        elif cur is None:
            continue
        elif line[0] == '+' or line[0] in WRONG_MARKS:
            if line[0] == '+':
                cur['c'].append(len(cur['a']))
            cur['a'].append(clean_answer(line[1:]))
        elif not cur['a']:
            cur['q'] = join_lines([cur['q'], line])
        else:
            cur['a'].append(clean_answer(line))
    return finalize(questions)


def parse_docx(path):
    questions, cur, preamble, pending_imgs = [], None, [], []
    document = docx.Document(path)
    for para in document.paragraphs:
        for rid in para._p.xpath('.//*[local-name()="imagedata"]/@*[local-name()="id"]'):
            blob = document.part.related_parts[rid].blob
            if cur is not None and not cur['a']:
                cur.setdefault('imgs', []).append(blob)
            else:
                pending_imgs.append(blob)
        for line in para.text.split('\n'):
            line = tidy(line)
            if not line:
                continue
            letter = LETTER_RE.match(line)
            qnum = QNUM_RE.match(line)
            num = int(qnum.group(1) or qnum.group(2)) if qnum else None
            # a new question starts after the previous one got options, or with the next number in sequence
            starts_new = qnum and (cur is None or cur['a'] or num == cur.get('n', -1) + 1)
            if letter and cur is not None and not starts_new:
                if '*' in line:
                    cur['c'].append(len(cur['a']))
                cur['a'].append(clean_answer(letter.group(2)))
            elif starts_new:
                text = line[qnum.end():]
                cur = {'q': join_lines(preamble + [text]), 'a': [], 'c': [], 'n': num}
                if pending_imgs:
                    cur['imgs'] = pending_imgs
                preamble, pending_imgs = [], []
                questions.append(cur)
            elif cur is not None and '*' in line and GLUED_RE.match(line):
                # option letter glued to the text, e.g. "Ажуфт папула ... *"
                cur['c'].append(len(cur['a']))
                cur['a'].append(clean_answer(line[1:]))
            elif cur is not None and not cur['a']:
                cur['q'] = join_lines([cur['q'], line])
            else:
                preamble.append(line)  # case description before the next number, or a section title
                preamble = [p for p in preamble if not re.search(r'тест|жавобли|\d+\s*та\b', p, re.I)]
    return finalize(questions)


def save_image(blob):
    """Store an image once (by content hash) under img/ and return its site path."""
    import hashlib
    ext = '.png' if blob[:4] == b'\x89PNG' else '.jpg'
    name = 'img/' + hashlib.sha1(blob).hexdigest()[:12] + ext
    Path(name).parent.mkdir(exist_ok=True)
    Path(name).write_bytes(blob)
    return name


def main(src_dir, dst, sets_spec):
    sets, total = [], 0
    for name, file in sets_spec:
        path = Path(src_dir) / file
        qs = parse_docx(path) if path.suffix == '.docx' else parse_txt(path)
        for q in qs:
            if 'imgs' in q:
                q['imgs'] = [save_image(blob) for blob in q['imgs']]
        sets.append({'name': name, 'questions': qs})
        total += len(qs)
        print(f'{name}: {len(qs)} questions')
    Path(dst).write_text('window.SETS=' + json.dumps(sets, ensure_ascii=False, separators=(',', ':')) + ';\n', encoding='utf8')
    print('total', total)


SETS = [
    ('1 talik', '1talik_tozalangan.txt'),
    ('2 talik', '2talik_testlar.txt'),
    ('3 talik', '3talik_testlar.txt'),
    ('4 talik', '4talik_testlar.txt'),
    ('5 talik', '5talik_testlar.txt'),
    ('Word fayl', 'derm_doc.docx'),
]

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], SETS)
