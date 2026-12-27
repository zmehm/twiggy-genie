import asyncio
import pytest
from twiggy import llm

def test_retry_discards_partial_action(monkeypatch):
 attempts=[]
 async def once(prompt,usage,schemas):
  attempts.append(1)
  yield 'partial' if len(attempts)==1 else 'SAY recovered'
  if len(attempts)==1:raise RuntimeError('Model provider reported a streaming error')
 monkeypatch.setattr(llm,'_generate_once',once)
 async def run():
  usage={}
  assert [x async for x in llm.generate('',usage,{})]==['SAY recovered']
  assert usage['providerAttempts']==2
 asyncio.run(run())
