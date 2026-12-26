"""Read-only public asset audit. No accounts, chat calls or sample-intent evals."""
import asyncio
import hashlib
import json
from pathlib import Path
import re
import sys
import time

import httpx


async def main():
    base = sys.argv[1].rstrip('/')
    root = Path(__file__).resolve().parents[1]
    dishes = json.loads(next(root.glob('*/*/dishes.json')).read_text(encoding='utf8'))
    recipes = {re.sub(r'\s*\([^)]*\)', '', d['name']).strip().lower() for d in dishes}
    started = time.perf_counter()
    transient_retries = 0
    async with httpx.AsyncClient(base_url=base, timeout=60) as client:
        async def get(path):
            nonlocal transient_retries
            for attempt in range(3):
                response = await client.get(path)
                if response.status_code not in (502,503,504) or attempt == 2:
                    return response
                transient_retries += 1
                await asyncio.sleep(attempt+1)

        response = await get('/food-photos.json')
        photos = response.raise_for_status().json()
        assert recipes <= photos.keys(), sorted(recipes - photos.keys())
        assert len({photos[r]['src'] for r in recipes}) == len(recipes)
        semaphore = asyncio.Semaphore(4)

        async def check(recipe, photo):
            assert re.fullmatch(r'/assets/food/[a-z0-9-]+\.(jpg|png|webp)', photo['src'])
            async with semaphore:
                result = await get(photo['src'])
            assert result.status_code == 200, recipe
            assert result.headers['content-type'].startswith('image/'), recipe
            assert hashlib.sha256(result.content).hexdigest() == photo['sha256'], recipe
            assert photo['author'] and photo['license'] and photo['license_url'], recipe
            return recipe

        checked = await asyncio.gather(*(check(name, photo) for name, photo in photos.items()))
    report = dict(base_url=base, passed=True, catalogue_listings=len(dishes),
                  catalogue_recipes=len(recipes), photo_assets=len(checked),
                  missing_recipes=[], broken_assets=[], duplicate_recipe_images=0,
                  transient_http_retries=transient_retries,
                  seconds=round(time.perf_counter()-started, 3), sample_intents_rerun=0)
    (root/'evals/public_food_photos.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    asyncio.run(main())
