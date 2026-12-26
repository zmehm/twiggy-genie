import hashlib
import json
import re
from pathlib import Path


def test_all_catalogue_recipes_have_credited_unique_photos():
    root = Path(__file__).resolve().parents[1]
    photos = json.loads((root/'twiggy/food_photos.json').read_text(encoding='utf8'))
    dishes = json.loads(next(root.glob('*/*/dishes.json')).read_text(encoding='utf8'))
    recipes = {re.sub(r'\s*\([^)]*\)', '', d['name']).strip().lower() for d in dishes}
    assert len(recipes) == 46
    assert recipes <= photos.keys()
    fingerprints = set()
    for recipe in recipes:
        photo = photos[recipe]
        path = root/'twiggy/static'/photo['src'].removeprefix('/assets/')
        assert path.is_file() and path.stat().st_size > 1000
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest == photo['sha256'] and digest not in fingerprints
        fingerprints.add(digest)
        assert photo['author'] and photo['source'].startswith('https://')
        assert photo['license'] and photo['license_url'].startswith('https://')
        assert 'NC' not in photo['license'] and 'ND' not in photo['license']


def test_photo_gallery_manifest_and_assets_are_public(client):
    manifest = client.get('/food-photos.json')
    assert manifest.status_code == 200
    photos = manifest.json()
    gallery = client.get('/food-photos')
    assert gallery.status_code == 200 and 'allergy safety' in gallery.text
    for recipe, photo in photos.items():
        image = client.get(photo['src'])
        assert image.status_code == 200, recipe
        assert image.headers['content-type'].startswith('image/'), recipe
        assert hashlib.sha256(image.content).hexdigest() == photo['sha256'], recipe
