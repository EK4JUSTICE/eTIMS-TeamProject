import re


def extract_text(image_path):
    try:
        from PIL import Image
        import pytesseract
    except ImportError:
        return ''

    image = Image.open(image_path)
    return pytesseract.image_to_string(image)


def parse_lines(text):
    lines = []
    for raw in text.splitlines():
        cleaned = raw.strip()
        if not cleaned:
            continue
        match = re.search(r'(?P<name>[A-Za-z0-9 /-]+)\s+(?P<qty>\d+(?:\.\d+)?)', cleaned)
        if match:
            name = match.group('name').strip()
            qty = match.group('qty')
            lines.append({'item_name': name, 'quantity': qty, 'unit_cost': 0})
    return lines
