"""Generate native artwork and diagnostic panels for unresolved review pairs."""
from pathlib import Path


def focused_comparison(left, right):
    """Return a display-only panel; never infer authenticity from differences."""
    from PIL import Image, ImageChops, ImageDraw
    def composite(image):
        canvas = Image.new('RGBA', image.size, '#eeeeee')
        canvas.alpha_composite(image.convert('RGBA'))
        return canvas.convert('RGB')

    a, b = composite(left), composite(right)
    images = [('Genuine', a), ('Counterfeit', b)]
    if a.size == b.size:
        diff = ImageChops.difference(a, b)
        # Point mapping preserves geometry and makes tiny differences easier to find.
        images.append(('Difference x5 (diagnostic only)', diff.point(lambda x: min(255, x*5))))
    views = []
    for label, image in images:
        # Keep pixels intact at integer zoom when possible; bound large panels.
        scale = min(4, max(1, 720//max(image.size)))
        view = image.resize((image.width*scale, image.height*scale), Image.Resampling.NEAREST)
        view.thumbnail((720,720), Image.Resampling.LANCZOS)
        views.append((label, view))
    page = Image.new('RGB', (sum(max(240, v.width)+16 for _,v in views),
                            max(v.height for _,v in views)+64), '#eeeeee')
    draw = ImageDraw.Draw(page)
    x = 8
    for label, view in views:
        draw.text((x,8), label, fill='black')
        page.paste(view, (x,30))
        x += max(240, view.width)+16
    draw.text((8,page.height-24), f'Native dimensions: {a.width}x{a.height} / {b.width}x{b.height}; differences do not prove authenticity.', fill='black')
    return page


def write_focused_pair(output, prefix, left, right):
    """Save the unscaled decoded assets plus a bounded diagnostic panel."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    left.save(output / f'{prefix}-genuine.png')
    right.save(output / f'{prefix}-counterfeit.png')
    focused_comparison(left,right).save(output / f'{prefix}-comparison.png')
