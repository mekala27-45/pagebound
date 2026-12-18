"""Author four synthetic inputs. Does not run OCR or inspect model output."""
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT_SHA = '57f73e11f51999432bf7ab22ce55b6f945d5eca1bf824404cfa9ec2e3718c84e'


def render(font_path, output):
    font_path, output = Path(font_path), Path(output)
    if hashlib.sha256(font_path.read_bytes()).hexdigest() != FONT_SHA:
        raise ValueError('Use the pinned DejaVu Sans font')
    output.mkdir(parents=True, exist_ok=False)
    font = ImageFont.truetype(str(font_path), 24)
    specs = [
        ('heading-pressure', [(20,20,'Pump B pressure -14 kPa')], False),
        ('heading-temperature', [(20,20,'Cold room temperature -8 C')], False),
        ('table-pressure', [(20,20,'Unit'),(250,20,'Pressure kPa'),
                            (20,80,'PUMP-B'),(250,80,'-14'),
                            (20,140,'PUMP-C'),(250,140,'23')], True),
        ('table-temperature', [(20,20,'Room'),(250,20,'Temperature C'),
                               (20,80,'COLD-A'),(250,80,'-8'),
                               (20,140,'WARM-B'),(250,140,'19')], True),
    ]
    cases = []
    for name, labels, table in specs:
        image = Image.new('RGB', (520,200 if table else 80), 'white')
        draw = ImageDraw.Draw(image)
        if table:
            for y in (8,68,128,188): draw.line((8,y,512,y), fill='black', width=2)
            for x in (8,238,512): draw.line((x,8,x,188), fill='black', width=2)
        for x,y,text in labels: draw.text((x,y), text, font=font, fill='black')
        path = output / (name + '.png')
        image.save(path)
        cases.append({'id': name, 'image_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                      'reference': ' '.join(text for _,_,text in labels)})
    return cases


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--font', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(render(args.font,args.output),indent=2))
